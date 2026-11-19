#!/usr/bin/env bash
# Copyright 2026 Mehmet Efe Öten
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Idempotent KARGO setup for a Jetson running JetPack 7.2.x (Ubuntu 24.04):
# ROS 2 Jazzy apt source, apt packages (tools/ros-packages.txt), rosdep, workspace system
# dependencies and user groups. Every step checks first and changes only what is missing, so a
# second run reports "0 change(s)".
#
# It never touches the power mode (nvpmodel / jetson_clocks), never runs `apt upgrade` and never
# edits shell rc files. Power mode and L4T release are printed for the record only.
#
# Usage:
#   sudo tools/setup_jetson.sh             apply missing steps
#   tools/setup_jetson.sh --check          report pending steps only (no root, no changes)
#   sudo tools/setup_jetson.sh --refresh   also refresh the rosdep cache
#
# Exit codes: 0 ok / nothing pending, 1 error, 2 steps pending (--check only).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
readonly SCRIPT_DIR REPO_ROOT
readonly ROS_DISTRO_NAME='jazzy'
readonly PACKAGE_LIST="${SCRIPT_DIR}/ros-packages.txt"
readonly REQUIRED_GROUPS=(dialout gpio video plugdev)
readonly EXPECTED_UBUNTU='24.04'
readonly EXPECTED_L4T_MAJOR='39'
readonly ROSDEP_DEFAULT_LIST='/etc/ros/rosdep/sources.list.d/20-default.list'
readonly ROS_APT_SOURCE_REPO='ros-infrastructure/ros-apt-source'

MODE='apply'
REFRESH_ROSDEP=0
CHANGES=0
PENDING=0
NEED_APT_UPDATE=0
GROUPS_CHANGED=0
TARGET_USER=''
TARGET_HOME=''

log_info() { printf '[info]    %s\n' "$*"; }
log_ok() { printf '[ok]      %s\n' "$*"; }
log_warn() { printf '[warn]    %s\n' "$*" >&2; }
die() {
  printf '[error]   %s\n' "$*" >&2
  exit 1
}

# Report one step whose check failed: count it as pending (--check) or apply it (apply mode).
# Usage: step_needed "<description>" <apply_function>
step_needed() {
  local description="$1"
  local apply_fn="$2"
  if [[ "${MODE}" == 'check' ]]; then
    printf '[pending] %s\n' "${description}"
    PENDING=$((PENDING + 1))
    return 0
  fi
  "${apply_fn}"
  printf '[changed] %s\n' "${description}"
  CHANGES=$((CHANGES + 1))
}

usage() {
  sed -n '/^# Usage:/,/^# Exit codes:/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

parse_args() {
  while (($# > 0)); do
    case "$1" in
      --check) MODE='check' ;;
      --refresh) REFRESH_ROSDEP=1 ;;
      -h | --help)
        usage
        exit 0
        ;;
      *) die "unknown argument: $1 (see --help)" ;;
    esac
    shift
  done
}

resolve_target_user() {
  if [[ "${MODE}" == 'apply' ]]; then
    ((EUID == 0)) || die "apply mode needs root: run 'sudo $0' (or '$0 --check' without root)"
    [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != 'root' ]] ||
      die 'run through sudo from your normal user account so groups and rosdep target that user'
    TARGET_USER="${SUDO_USER}"
  else
    TARGET_USER="${SUDO_USER:-$(id -un)}"
  fi
  TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"
  [[ -n "${TARGET_HOME}" ]] || die "cannot resolve home directory of user '${TARGET_USER}'"
}

# Run a command as the target user (rosdep cache and checks must not belong to root).
as_target_user() {
  if ((EUID == 0)); then
    sudo -u "${TARGET_USER}" -H -- "$@"
  else
    "$@"
  fi
}

# rosdep warns on every call when ROS_PYTHON_VERSION is unset (no ROS env sourced yet).
readonly ROSDEP=(env ROS_PYTHON_VERSION=3 rosdep)

is_pkg_installed() {
  local status
  status="$(dpkg-query -W -f='${Status}' "$1" 2>/dev/null || true)"
  [[ "${status}" == 'install ok installed' ]]
}

apt_update_if_needed() {
  if ((NEED_APT_UPDATE == 1)); then
    apt-get update
    NEED_APT_UPDATE=0
  fi
}

# ---------------------------------------------------------------- preflight (read-only)

preflight() {
  local arch os_id os_version l4t_line l4t_major l4t_revision
  arch="$(uname -m)"
  [[ "${arch}" == 'aarch64' ]] || die "expected aarch64 (Jetson), found ${arch}"

  # shellcheck source=/dev/null
  os_id="$(. /etc/os-release && echo "${ID}")"
  # shellcheck source=/dev/null
  os_version="$(. /etc/os-release && echo "${VERSION_ID}")"
  [[ "${os_id}" == 'ubuntu' && "${os_version}" == "${EXPECTED_UBUNTU}" ]] ||
    die "expected Ubuntu ${EXPECTED_UBUNTU}, found ${os_id} ${os_version}"

  if [[ -r /etc/nv_tegra_release ]]; then
    l4t_line="$(head -n 1 /etc/nv_tegra_release)"
    l4t_major="$(sed -n 's/^# R\([0-9]*\) .*/\1/p' <<<"${l4t_line}")"
    l4t_revision="$(sed -n 's/.*REVISION: \([0-9.]*\),.*/\1/p' <<<"${l4t_line}")"
    log_info "L4T R${l4t_major}.${l4t_revision} (Ubuntu ${os_version}, $(uname -r))"
    [[ "${l4t_major}" == "${EXPECTED_L4T_MAJOR}" ]] ||
      log_warn "expected L4T R${EXPECTED_L4T_MAJOR} (JetPack 7.2.x); continuing anyway"
  else
    log_warn '/etc/nv_tegra_release missing: not a JetPack system?'
  fi

  if command -v nvpmodel >/dev/null 2>&1; then
    local pm_query pm_name pm_id
    pm_query="$(nvpmodel -q 2>/dev/null || true)"
    pm_name="$(sed -n 's/^NV Power Mode: //p' <<<"${pm_query}")"
    pm_id="$(sed -n '2p' <<<"${pm_query}")"
    log_info "power mode: ${pm_name:-unknown} (id ${pm_id:-?}); not changed by this script"
  fi
  if [[ -r /etc/nvpmodel.conf ]]; then
    log_info "available power modes: $(sed -n 's/^< POWER_MODEL ID=\([0-9]*\) NAME=\([^ ]*\) >$/\2(\1)/p' \
      /etc/nvpmodel.conf | paste -sd ' ' -)"
  fi

  if [[ "$(locale 2>/dev/null | sed -n 's/^LANG=//p')" != *UTF-8* ]]; then
    log_warn 'LANG is not a UTF-8 locale; ROS 2 expects UTF-8 (see docs.ros.org Jazzy install)'
  fi

  command -v curl >/dev/null 2>&1 || die 'curl is required (apt-get install curl)'
  [[ -r "${PACKAGE_LIST}" ]] || die "package list not found: ${PACKAGE_LIST}"
}

# ---------------------------------------------------------------- step 1: universe component

has_universe() {
  local policy
  policy="$(apt-cache policy 2>/dev/null)"
  [[ "${policy}" == *' noble/universe '* ]]
}

apply_universe() {
  if ! is_pkg_installed software-properties-common; then
    apt-get update
    apt-get install -y software-properties-common
  fi
  add-apt-repository -y universe
  NEED_APT_UPDATE=1
}

step_universe() {
  if has_universe; then
    log_ok 'apt component universe enabled'
  else
    step_needed 'enable apt component universe' apply_universe
  fi
}

# ---------------------------------------------------------------- step 2: ROS 2 apt source

apply_ros_apt_source() {
  local version codename tmp_dir deb
  version="${ROS_APT_SOURCE_VERSION:-}"
  if [[ -z "${version}" ]]; then
    version="$(curl -fsSL "https://api.github.com/repos/${ROS_APT_SOURCE_REPO}/releases/latest" |
      sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')"
  fi
  [[ -n "${version}" ]] || die 'could not determine the ros2-apt-source release version'
  # shellcheck source=/dev/null
  codename="$(. /etc/os-release && echo "${UBUNTU_CODENAME:-${VERSION_CODENAME}}")"
  tmp_dir="$(mktemp -d)"
  deb="${tmp_dir}/ros2-apt-source.deb"
  curl -fsSL -o "${deb}" \
    "https://github.com/${ROS_APT_SOURCE_REPO}/releases/download/${version}/ros2-apt-source_${version}.${codename}_all.deb"
  dpkg -i "${deb}"
  rm -rf "${tmp_dir}"
  NEED_APT_UPDATE=1
}

step_ros_apt_source() {
  if [[ -e /etc/apt/sources.list.d/ros2.list ]]; then
    log_warn 'legacy /etc/apt/sources.list.d/ros2.list found; it may conflict with ros2-apt-source'
  fi
  if is_pkg_installed ros2-apt-source; then
    log_ok "ROS 2 apt source installed (ros2-apt-source $(dpkg-query -W -f='${Version}' ros2-apt-source))"
  else
    step_needed 'install ROS 2 apt source (ros2-apt-source package)' apply_ros_apt_source
  fi
}

# ---------------------------------------------------------------- step 3: apt packages

MISSING_PACKAGES=()

collect_missing_packages() {
  local line pkg
  MISSING_PACKAGES=()
  while IFS= read -r line || [[ -n "${line}" ]]; do
    pkg="${line%%#*}"
    pkg="${pkg//[[:space:]]/}"
    [[ -z "${pkg}" ]] && continue
    is_pkg_installed "${pkg}" || MISSING_PACKAGES+=("${pkg}")
  done <"${PACKAGE_LIST}"
}

apply_packages() {
  NEED_APT_UPDATE=1
  apt_update_if_needed
  apt-get install -y "${MISSING_PACKAGES[@]}"
}

step_packages() {
  collect_missing_packages
  if ((${#MISSING_PACKAGES[@]} == 0)); then
    log_ok "apt packages from $(basename "${PACKAGE_LIST}") installed"
  else
    step_needed "install apt packages: ${MISSING_PACKAGES[*]}" apply_packages
  fi
  apt_update_if_needed
}

# ---------------------------------------------------------------- step 4: rosdep init

apply_rosdep_init() {
  "${ROSDEP[@]}" init
}

step_rosdep_init() {
  if [[ -f "${ROSDEP_DEFAULT_LIST}" ]]; then
    log_ok 'rosdep initialised'
  else
    step_needed "rosdep init (${ROSDEP_DEFAULT_LIST})" apply_rosdep_init
  fi
}

# ---------------------------------------------------------------- step 5: rosdep cache

apply_rosdep_update() {
  as_target_user "${ROSDEP[@]}" update --rosdistro "${ROS_DISTRO_NAME}"
}

step_rosdep_update() {
  if ((REFRESH_ROSDEP == 0)) && [[ -d "${TARGET_HOME}/.ros/rosdep/sources.cache" ]]; then
    log_ok "rosdep cache present for ${TARGET_USER} (refresh with --refresh)"
  else
    step_needed "rosdep update for ${TARGET_USER}" apply_rosdep_update
  fi
}

# ---------------------------------------------------------------- step 6: workspace deps

workspace_deps_satisfied() {
  command -v rosdep >/dev/null 2>&1 || return 1
  [[ -d "${TARGET_HOME}/.ros/rosdep/sources.cache" ]] || return 1
  as_target_user "${ROSDEP[@]}" check --from-paths "${REPO_ROOT}/src" --ignore-src \
    --rosdistro "${ROS_DISTRO_NAME}" >/dev/null 2>&1
}

apply_workspace_deps() {
  # Run as root (apt needs it) but read the target user's rosdep cache.
  ROS_HOME="${TARGET_HOME}/.ros" "${ROSDEP[@]}" install --from-paths "${REPO_ROOT}/src" --ignore-src \
    --rosdistro "${ROS_DISTRO_NAME}" -y
}

step_workspace_deps() {
  if workspace_deps_satisfied; then
    log_ok 'workspace system dependencies satisfied (rosdep check)'
  else
    step_needed 'install workspace system dependencies (rosdep install --from-paths src)' \
      apply_workspace_deps
  fi
}

# ---------------------------------------------------------------- step 7: user groups

CURRENT_GROUP=''

apply_create_group() {
  groupadd --system "${CURRENT_GROUP}"
}

apply_add_to_group() {
  usermod -aG "${CURRENT_GROUP}" "${TARGET_USER}"
  GROUPS_CHANGED=1
}

step_groups() {
  local group member_of
  for group in "${REQUIRED_GROUPS[@]}"; do
    CURRENT_GROUP="${group}"
    if ! getent group "${group}" >/dev/null; then
      if [[ "${group}" == 'gpio' ]]; then
        step_needed "create group ${group}" apply_create_group
      else
        die "standard group '${group}' does not exist; fix the OS image first"
      fi
    fi
    member_of=" $(id -nG "${TARGET_USER}" 2>/dev/null || true) "
    if [[ "${member_of}" == *" ${group} "* ]]; then
      log_ok "${TARGET_USER} is in group ${group}"
    else
      step_needed "add ${TARGET_USER} to group ${group}" apply_add_to_group
    fi
  done
}

# ---------------------------------------------------------------- main

main() {
  parse_args "$@"
  resolve_target_user
  log_info "mode: ${MODE}, user: ${TARGET_USER}, repo: ${REPO_ROOT}"
  preflight
  if [[ "${MODE}" == 'apply' ]]; then
    # Unattended: no debconf prompts from apt-get or from the apt calls rosdep makes.
    export DEBIAN_FRONTEND=noninteractive
  fi

  step_universe
  step_ros_apt_source
  step_packages
  step_rosdep_init
  step_rosdep_update
  step_workspace_deps
  step_groups

  if [[ "${MODE}" == 'check' ]]; then
    printf 'Summary: %d pending change(s)\n' "${PENDING}"
    ((PENDING == 0)) || exit 2
    exit 0
  fi

  printf 'Summary: %d change(s)\n' "${CHANGES}"
  if ((GROUPS_CHANGED == 1)); then
    log_info "log out and back in so ${TARGET_USER} picks up the new groups"
  fi
  log_info "next: source ${REPO_ROOT}/tools/env.sh (add it to ~/.bashrc yourself if you want)"
}

main "$@"
