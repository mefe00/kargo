#!/usr/bin/env bash
# Dedicated single-vehicle Gazebo session. Never source a hardware launch.
set -eo pipefail
cd "$(dirname "$0")/.."
source tools/env.sh
source src/sim/kargo_sim/env.sh
export ROS_DOMAIN_ID=89 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export GZ_PARTITION="kargo_autonomy_$$" KARGO_SIM_AUTONOMY=1
unset KARGO_SIM_SMOKE
mkdir -p "$HOME/.local/share/kargo/runs"
export KARGO_RUN_DIR
KARGO_RUN_DIR=$(mktemp -d "$HOME/.local/share/kargo/runs/campus.XXXXXXXX")
echo "Simulation results: $KARGO_RUN_DIR"
exec 9>"$HOME/.local/share/kargo/runs/domain-89.lock"
flock -n 9 || exit 1
echo "$KARGO_RUN_DIR" > "$HOME/.local/share/kargo/runs/latest-path"
if [[ -n "${1:-}" ]]; then
  export KARGO_SIM_MAP="$1"
else
  unset KARGO_SIM_MAP
fi
timeout -s INT -k 12 180 ros2 launch "$PWD/src/sim/kargo_sim/autonomy/autonomy.launch.py" 2>&1 | tee "$KARGO_RUN_DIR/launch.log"
test -f "$KARGO_RUN_DIR/success"
