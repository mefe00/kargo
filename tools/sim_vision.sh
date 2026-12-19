#!/usr/bin/env bash
# Run a complete station mission, then verify actual Nav2 controller responses.
set -eo pipefail
cd "$(dirname "$0")/.."
export KARGO_SIM_VISION=1
export KARGO_SIM_DEEP="${KARGO_SIM_DEEP:-1}"
if [[ "$KARGO_SIM_DEEP" == 1 ]]; then
  test -s "$HOME/.local/share/kargo/models/paint1/pair.ts" || { echo "Missing pair.ts. See kargo_sim README." >&2; exit 1; }
fi
log=$(mktemp)
trap 'unlink "$log"' EXIT
bash tools/sim_autonomy.sh "$@" | tee "$log"
python3 - "$log" <<'PY'
import os
from pathlib import Path
import sys

log = Path(sys.argv[1]).read_text()
if "Traceback (most recent call last)" in log:
    raise SystemExit("Python node exception")
events = ['VISION controller before']
if os.getenv('KARGO_SIM_DEEP') == '1' and 'VISION backend YOLOv8n + SegFormer' not in log:
    raise SystemExit('Missing deep backend')
if os.getenv('KARGO_SIM_SHIFT') == 'clear':
    if 'VISION zone True' in log:
        raise SystemExit('False positive on clear path')
else:
    events.extend(['VISION zone True', 'VISION controller slow',
                   'VISION zone False', 'VISION controller after'])
for event in events + ['ARRIVED','GRAPH 0']:
    _, found, log = log.partition(event)
    if not found:
        raise SystemExit('Missing event: ' + event)
print('PASS: simulated camera, speed advisory, Nav2 response, arrival and map')
PY
