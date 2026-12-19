#!/usr/bin/env bash
set -e
here=$(cd -- "$(dirname -- "$0")" && pwd)
cd "$here/../.."
source tools/env.sh
export PYTHONPATH="$HOME/.local/share/kargo/pixhawk-2.4.50:${PYTHONPATH:-}"
exec python3 "$here/receiver.py" "$@"
