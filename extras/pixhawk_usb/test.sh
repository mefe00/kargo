#!/usr/bin/env bash
set -e
here=$(cd -- "$(dirname -- "$0")" && pwd)
cd "$here/../.."
source tools/env.sh
export ROS_DOMAIN_ID=96
export PYTHONPATH="$HOME/.local/share/kargo/pixhawk-2.4.50:${PYTHONPATH:-}"
cd "$here"
exec python3 -m pytest -q test
