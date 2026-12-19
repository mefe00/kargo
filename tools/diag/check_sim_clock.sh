#!/usr/bin/env bash
# Local-only transport probe. No robot launch, external assets or ROS daemon.
set -eo pipefail
cd "$(dirname "$0")/../.."
export KARGO_ROS_DOMAIN_ID=87 KARGO_DISCOVERY_RANGE=LOCALHOST
source tools/env.sh
set -u
export GZ_PARTITION="kargo_probe_${BASHPID}" GZ_IP=127.0.0.1
world="$PWD/tools/diag/clock_probe.sdf"
gz sim --versions
gz sdf --check "$world"
bridge="$(ros2 pkg prefix ros_gz_bridge)/lib/ros_gz_bridge/parameter_bridge"
test -x "$bridge"

python3 - <<'PY'
import socket
for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM):
    try:
        with socket.socket(socket.AF_INET, kind) as sock:
            sock.bind(('127.0.0.1', 0))
    except OSError as exc:
        raise SystemExit(f'Loopback {kind.name} unavailable before DDS initialization: {exc}')
print('Loopback UDP and TCP bind OK')
PY

children=()
cleanup() {
    for pid in "${children[@]}"; do
        kill -TERM -- "-$pid" 2>/dev/null || true
    done
    wait || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM
setsid timeout -k 3s 45s gz sim -s -r "$world" &
children+=("$!")
topic="/kargo_probe_${BASHPID}/clock"
setsid timeout -k 3s 45s "$bridge" '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock' \
    --ros-args -r "/clock:=$topic" &
children+=("$!")
timeout -k 3s 35s python3 - "$topic" <<'PY'
import sys
import time
import rclpy
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock

rclpy.init(args=[])
node = rclpy.create_node('kargo_clock_probe')
samples = []
def receive(msg):
    samples.append(msg.clock.sec * 1_000_000_000 + msg.clock.nanosec)

node.create_subscription(Clock, sys.argv[1], receive, qos_profile_sensor_data)
try:
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.25)
        if len(samples) >= 2 and samples[-1] > samples[0]:
            print(f'Gazebo -> ros_gz_bridge -> DDS OK: {samples[0]} -> {samples[-1]} ns')
            break
    else:
        raise SystemExit(f'No advancing Gazebo clock in 25s ({len(samples)} samples)')
finally:
    node.destroy_node()
    rclpy.shutdown()
PY
