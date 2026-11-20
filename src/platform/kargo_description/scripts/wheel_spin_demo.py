#!/usr/bin/env python3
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
Turn the wheel joints slowly forward so the URDF can be checked without motors or a GUI (T-006).

Publishes sensor_msgs/JointState on /joint_states; robot_state_publisher turns that into the
base_link -> wheel_*_link TF. Every wheel turns at `rate_rad_s` (positive = rolling forward), so
in a viewer each wheel's yellow spoke swings its top toward +x (the orange front stripe).

Display only (display.launch.py): on the vehicle joint_state_broadcaster is the single
/joint_states publisher (contracts/topics.yaml), so the demo exits as soon as it sees a second
publisher there. No motors are commanded.
"""

from __future__ import annotations

import math

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState

TOPIC = '/joint_states'


def wheel_angle(elapsed_s: float, rate_rad_s: float) -> float:
    """Return the wheel angle after `elapsed_s` at constant `rate_rad_s`, wrapped to [-pi, pi]."""
    return math.remainder(rate_rad_s * elapsed_s, math.tau)


class WheelSpinDemo(Node):
    def __init__(self) -> None:
        super().__init__('wheel_spin_demo')
        joints = list(self.declare_parameter('joints', ['']).value)
        self._rate = float(self.declare_parameter('rate_rad_s', 0.5).value)
        publish_hz = float(self.declare_parameter('publish_hz', 50.0).value)
        if not joints or not all(joints):
            raise ValueError('parameter joints must list the wheel joint names')
        if not math.isfinite(self._rate) or not (math.isfinite(publish_hz) and publish_hz > 0):
            raise ValueError('rate_rad_s must be finite and publish_hz finite and > 0')
        self._message = JointState(name=joints)
        self._velocity = [self._rate] * len(joints)
        # contracts/topics.yaml: default_qos (reliable, volatile, depth 10).
        self._publisher = self.create_publisher(JointState, TOPIC, 10)
        self._start = self.get_clock().now()
        self.create_timer(1.0 / publish_hz, self._publish)
        self.create_timer(1.0, self._check_single_publisher)
        self.get_logger().info(
            f'spinning {len(joints)} wheel joints at {self._rate} rad/s (display only)'
        )

    def _check_single_publisher(self) -> None:
        others = self.count_publishers(TOPIC) - 1
        if others > 0:
            self.get_logger().error(
                f'{others} other {TOPIC} publisher(s) found (vehicle running?); '
                'stopping the demo so the wheel TF has one source'
            )
            raise SystemExit(1)

    def _publish(self) -> None:
        now = self.get_clock().now()
        angle = wheel_angle((now - self._start).nanoseconds * 1e-9, self._rate)
        self._message.header.stamp = now.to_msg()
        self._message.position = [angle] * len(self._velocity)
        self._message.velocity = self._velocity
        self._publisher.publish(self._message)


def main() -> None:
    rclpy.init()
    try:
        rclpy.spin(WheelSpinDemo())
    except KeyboardInterrupt:
        pass
    finally:
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
