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

# Idempotent installer and inspector for KARGO udev rules (T-015).
#
# Usage:
#   sudo tools/udev/install.sh            install 99-kargo.rules and reload/trigger udev
#   tools/udev/install.sh --check         check installed rules and /dev/kargo/* links (no root)
#   tools/udev/install.sh --inspect       list USB serial and RealSense IDs/paths (no root)
#
# Exit codes: 0 ok / nothing pending, 1 error, 2 pending changes (--check only).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_DIR
readonly SRC_RULES="${SCRIPT_DIR}/99-kargo.rules"
readonly DST_RULES='/etc/udev/rules.d/99-kargo.rules'
readonly REALSENSE_RULES='/etc/udev/rules.d/99-realsense-libusb.rules'
readonly KARGO_DEV_DIR='/dev/kargo'

MODE='apply'
PENDING=0

log_info() { printf '[info]    %s\n' "$*"; }
log_ok() { printf '[ok]      %s\n' "$*"; }
log_warn() { printf '[warn]    %s\n' "$*" >&2; }
die() {
  printf '[error]   %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: tools/udev/install.sh [--check | --inspect | --help]

  (default)   Install tools/udev/99-kargo.rules to /etc/udev/rules.d/ and reload udev (needs root).
  --check     Report whether 99-kargo.rules and RealSense udev rules are installed, and list /dev/kargo/*.
  --inspect   Print ID_VENDOR_ID, ID_MODEL_ID, ID_SERIAL_SHORT and ID_PATH for connected serial/camera devices.
EOF
}

parse_args() {
  while (($# > 0)); do
    case "$1" in
      --check) MODE='check' ;;
      --inspect) MODE='inspect' ;;
      -h | --help)
        usage
        exit 0
        ;;
      *) die "unknown option: $1 (try --help)" ;;
    esac
    shift
  done
}

prop() {
  local dev="$1"
  local key="$2"
  udevadm info -q property -n "${dev}" 2>/dev/null \
    | awk -F= -v k="${key}" '$1 == k { print $2; exit }'
}

do_inspect() {
  local found_serial=0
  local dev vid pid serial path links
  log_info "Serial devices (/dev/ttyUSB*, /dev/ttyACM*):"
  shopt -s nullglob
  for dev in /dev/ttyUSB* /dev/ttyACM*; do
    found_serial=1
    vid="$(prop "${dev}" ID_VENDOR_ID)"
    pid="$(prop "${dev}" ID_MODEL_ID)"
    serial="$(prop "${dev}" ID_SERIAL_SHORT)"
    path="$(prop "${dev}" ID_PATH)"
    links="$(prop "${dev}" DEVLINKS)"
    printf '  %-14s vid=%-4s pid=%-4s serial=%-16s id_path=%s\n' \
      "${dev}" "${vid:-?}" "${pid:-?}" "${serial:-none}" "${path:-?}"
    if [[ -n "${links}" ]]; then
      printf '                 links: %s\n' "${links}"
    fi
  done
  if ((found_serial == 0)); then
    log_info "  (none connected)"
  fi

  log_info "Intel RealSense cameras (video4linux, VID 8086):"
  local found_cam=0
  local seen_serials=' '
  for dev in /dev/video*; do
    vid="$(prop "${dev}" ID_VENDOR_ID)"
    [[ "${vid}" == '8086' ]] || continue
    serial="$(prop "${dev}" ID_SERIAL_SHORT)"
    [[ "${seen_serials}" == *" ${serial} "* ]] && continue
    seen_serials+="${serial} "
    found_cam=1
    pid="$(prop "${dev}" ID_MODEL_ID)"
    path="$(prop "${dev}" ID_PATH)"
    printf '  %-14s vid=%-4s pid=%-4s serial=%-16s id_path=%s\n' \
      "${dev}" "${vid}" "${pid:-?}" "${serial:-none}" "${path:-?}"
  done
  shopt -u nullglob
  if ((found_cam == 0)); then
    log_info "  (none connected)"
  fi
}

do_check() {
  [[ -r "${SRC_RULES}" ]] || die "missing source rules: ${SRC_RULES}"

  if [[ -r "${DST_RULES}" ]] && cmp -s "${SRC_RULES}" "${DST_RULES}"; then
    log_ok "${DST_RULES} is up to date"
  elif [[ -e "${DST_RULES}" ]]; then
    log_warn "${DST_RULES} differs from ${SRC_RULES}"
    PENDING=$((PENDING + 1))
  else
    log_warn "${DST_RULES} is not installed"
    PENDING=$((PENDING + 1))
  fi

  if [[ -r "${REALSENSE_RULES}" ]]; then
    log_ok "RealSense udev rules present (${REALSENSE_RULES})"
  else
    log_warn "RealSense udev rules missing (${REALSENSE_RULES}); IMU HID/IIO may fail"
    PENDING=$((PENDING + 1))
  fi

  if [[ -d "${KARGO_DEV_DIR}" ]]; then
    local link
    shopt -s nullglob
    local links=("${KARGO_DEV_DIR}"/*)
    shopt -u nullglob
    if ((${#links[@]} == 0)); then
      log_info "${KARGO_DEV_DIR} exists but no KARGO serial devices are currently linked"
    else
      for link in "${links[@]}"; do
        log_ok "${link} -> $(readlink -f "${link}")"
      done
    fi
  else
    log_info "${KARGO_DEV_DIR} does not exist yet (no KARGO serial devices currently linked)"
  fi

  log_info "Summary: ${PENDING} pending change(s)"
  if ((PENDING > 0)); then
    exit 2
  fi
}

do_apply() {
  [[ "${EUID}" -eq 0 ]] || die "installing udev rules requires root: sudo $0"
  [[ -r "${SRC_RULES}" ]] || die "missing source rules: ${SRC_RULES}"

  local changed=0
  if [[ -r "${DST_RULES}" ]] && cmp -s "${SRC_RULES}" "${DST_RULES}"; then
    log_ok "${DST_RULES} already up to date"
  else
    install -m 0644 -o root -g root "${SRC_RULES}" "${DST_RULES}"
    log_ok "installed ${DST_RULES}"
    changed=1
  fi

  udevadm control --reload-rules
  udevadm trigger --subsystem-match=tty --action=change
  udevadm settle --timeout=5
  log_ok "reloaded and triggered tty udev rules"

  if [[ ! -r "${REALSENSE_RULES}" ]]; then
    log_warn "${REALSENSE_RULES} not found; reinstall ros-jazzy-librealsense2 or copy its rules"
  fi

  if [[ -d "${KARGO_DEV_DIR}" ]]; then
    local link
    shopt -s nullglob
    for link in "${KARGO_DEV_DIR}"/*; do
      log_ok "${link} -> $(readlink -f "${link}")"
    done
    shopt -u nullglob
  fi

  log_info "Summary: ${changed} change(s)"
}

main() {
  parse_args "$@"
  case "${MODE}" in
    inspect) do_inspect ;;
    check) do_check ;;
    apply) do_apply ;;
  esac
}

main "$@"
