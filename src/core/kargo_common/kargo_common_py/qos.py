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

"""
QoS presets from contracts/qos_profiles.yaml (Python twin of kargo_common/qos.hpp).

test/test_qos_py.py compares every preset with the YAML, so the contract and the code cannot drift.
"""

from collections.abc import Callable

from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy


def _profile(
    reliability: ReliabilityPolicy, durability: DurabilityPolicy, depth: int
) -> QoSProfile:
    return QoSProfile(
        reliability=reliability,
        durability=durability,
        history=HistoryPolicy.KEEP_LAST,
        depth=depth,
    )


def sensor_image() -> QoSProfile:
    """Camera, depth image, point cloud: newest frame only."""
    return _profile(ReliabilityPolicy.BEST_EFFORT, DurabilityPolicy.VOLATILE, 1)


def sensor_scan() -> QoSProfile:
    """Lidar scans, detections: survive short bursts without piling up."""
    return _profile(ReliabilityPolicy.BEST_EFFORT, DurabilityPolicy.VOLATILE, 5)


def sensor_imu() -> QoSProfile:
    """IMU, GNSS, range sensors: small high-rate messages."""
    return _profile(ReliabilityPolicy.BEST_EFFORT, DurabilityPolicy.VOLATILE, 10)


def command() -> QoSProfile:
    """Velocity commands: never lost, never queued."""
    return _profile(ReliabilityPolicy.RELIABLE, DurabilityPolicy.VOLATILE, 1)


def state_latched() -> QoSProfile:
    """States, maps, static info: a late subscriber gets the last value."""
    return _profile(ReliabilityPolicy.RELIABLE, DurabilityPolicy.TRANSIENT_LOCAL, 1)


def events() -> QoSProfile:
    """Key presses, credential entries, safety events: must not be lost."""
    return _profile(ReliabilityPolicy.RELIABLE, DurabilityPolicy.VOLATILE, 50)


def default_qos() -> QoSProfile:
    """ROS default when nothing special is needed."""
    return _profile(ReliabilityPolicy.RELIABLE, DurabilityPolicy.VOLATILE, 10)


# Preset name (as in contracts/qos_profiles.yaml) -> factory.
PRESETS: dict[str, Callable[[], QoSProfile]] = {
    'sensor_image': sensor_image,
    'sensor_scan': sensor_scan,
    'sensor_imu': sensor_imu,
    'command': command,
    'state_latched': state_latched,
    'events': events,
    'default_qos': default_qos,
}
