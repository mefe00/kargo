# shellcheck shell=bash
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

# KARGO ROS 2 shell environment. Source it, do not execute it:
#   source tools/env.sh
#
# What it does:
#   1. sources ROS 2 Jazzy (/opt/ros/jazzy) and, if built, this workspace (install/local_setup.bash)
#   2. ROS_DOMAIN_ID=42: project-wide DDS domain (docs/09 §3)
#   3. ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST: DDS discovery stays on this machine (ADR-0006)
#
# Both are always set from KARGO_* variables, never inherited: Jazzy's ros_environment package
# sets ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET whenever /opt/ros/jazzy/setup.bash is sourced with
# the variable unset, so an inherited value cannot tell a deliberate choice from that default.
# Temporary override (dev only, e.g. laptop RViz over DDS):
#   KARGO_DISCOVERY_RANGE=SUBNET source tools/env.sh
#   KARGO_ROS_DOMAIN_ID=7 source tools/env.sh
#
# RMW note: the Jazzy default RMW (rmw_fastrtps_cpp) is used on purpose and RMW_IMPLEMENTATION is
# not set here. Switching to Cyclone DDS or Zenoh needs a measurement and an ADR (docs/09 §3).
# ROS_LOCALHOST_ONLY is deprecated since Jazzy; use ROS_AUTOMATIC_DISCOVERY_RANGE instead.

if ! (return 0 2>/dev/null); then
  echo "tools/env.sh must be sourced: source ${BASH_SOURCE[0]}" >&2
  exit 1
fi

if [[ ! -r /opt/ros/jazzy/setup.bash ]]; then
  echo '[kargo] /opt/ros/jazzy/setup.bash not found: run tools/setup_jetson.sh first' >&2
  return 1
fi

_kargo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
_kargo_overlay='none'
# Values the caller's shell had before ROS setup files run (ROS itself sets a SUBNET default).
_kargo_prev_range="${ROS_AUTOMATIC_DISCOVERY_RANGE:-}"
_kargo_prev_domain="${ROS_DOMAIN_ID:-}"

# ROS/colcon setup files reference unset variables, so a caller running with `set -u` would abort
# while sourcing them. Suspend nounset around them and restore the caller's setting afterwards.
_kargo_nounset=0
if [[ $- == *u* ]]; then
  _kargo_nounset=1
  set +u
fi
# shellcheck source=/dev/null
source /opt/ros/jazzy/setup.bash
if [[ -r "${_kargo_root}/install/local_setup.bash" ]]; then
  # shellcheck source=/dev/null
  source "${_kargo_root}/install/local_setup.bash"
  _kargo_overlay="${_kargo_root}/install"
fi
if ((_kargo_nounset == 1)); then
  set -u
fi

_kargo_domain="${KARGO_ROS_DOMAIN_ID:-42}"
_kargo_range="${KARGO_DISCOVERY_RANGE:-LOCALHOST}"
if [[ -n "${_kargo_prev_range}" && "${_kargo_prev_range}" != "${_kargo_range}" ]]; then
  echo "[kargo] note: replacing inherited ROS_AUTOMATIC_DISCOVERY_RANGE=${_kargo_prev_range}" \
    "(use KARGO_DISCOVERY_RANGE to override)" >&2
fi
if [[ -n "${_kargo_prev_domain}" && "${_kargo_prev_domain}" != "${_kargo_domain}" ]]; then
  echo "[kargo] note: replacing inherited ROS_DOMAIN_ID=${_kargo_prev_domain}" \
    "(use KARGO_ROS_DOMAIN_ID to override)" >&2
fi
export ROS_DOMAIN_ID="${_kargo_domain}"
export ROS_AUTOMATIC_DISCOVERY_RANGE="${_kargo_range}"

if ! [[ "${ROS_DOMAIN_ID}" =~ ^[0-9]+$ ]] || ((ROS_DOMAIN_ID > 101)); then
  echo "[kargo] warning: ROS_DOMAIN_ID=${ROS_DOMAIN_ID} is outside the safe Linux range 0-101" >&2
fi
case "${ROS_AUTOMATIC_DISCOVERY_RANGE}" in
  OFF | LOCALHOST | SUBNET | SYSTEM_DEFAULT) ;;
  *) echo "[kargo] warning: unknown ROS_AUTOMATIC_DISCOVERY_RANGE=${ROS_AUTOMATIC_DISCOVERY_RANGE}" >&2 ;;
esac

if [[ $- == *i* && -r /usr/share/colcon_argcomplete/hook/colcon-argcomplete.bash ]]; then
  # shellcheck source=/dev/null
  source /usr/share/colcon_argcomplete/hook/colcon-argcomplete.bash
fi

echo "[kargo] ROS_DISTRO=${ROS_DISTRO} ROS_DOMAIN_ID=${ROS_DOMAIN_ID}" \
  "ROS_AUTOMATIC_DISCOVERY_RANGE=${ROS_AUTOMATIC_DISCOVERY_RANGE} overlay=${_kargo_overlay}" >&2
unset _kargo_root _kargo_overlay _kargo_nounset _kargo_domain _kargo_range _kargo_prev_range \
  _kargo_prev_domain
