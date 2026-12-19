#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/../../../.."
source tools/env.sh
source src/sim/kargo_sim/env.sh
export KARGO_SIM_SMOKE=1 ROS_DOMAIN_ID=90 GZ_PARTITION="kargo_smoke_$$"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
exec timeout -s INT -k 5 110 launch_test src/sim/kargo_sim/test/test_smoke.py
