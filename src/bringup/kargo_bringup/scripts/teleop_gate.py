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

"""Validate local input and stamped teleop_twist_joy replies before forwarding."""

import math
import signal

from geometry_msgs.msg import TwistStamped
from kargo_common_py.qos import command
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from rclpy.time import Time
from sensor_msgs.msg import Joy


def keyboard_axes(keys: set[str]) -> tuple[bool, float, float]:
    """Read held keys, independent of terminal repeat and release events."""
    return (
        'KEY_SPACE' in keys,
        float(('KEY_W' in keys) - ('KEY_S' in keys)),
        float(('KEY_A' in keys) - ('KEY_D' in keys)),
    )


class Gate:
    """
    Require a released switch on startup and after corrupt or interrupted input.

    When input stops allowing motion, request one explicit zero so the arbiter starts
    braking at once instead of after its command timeout.
    """

    def __init__(self, mapping: dict, limits: dict) -> None:
        self.button = mapping['enable_button']
        self.x = mapping['linear_axis']
        self.z = mapping['angular_axis']
        self.linear = limits['teleop_max_linear_mps']
        self.angular = limits['max_angular_rps']
        self.timeout = int(limits['cmd_timeout_s'] * 1e9)
        self.last = 0
        self.armed = False
        self.pending: tuple[float, float] | None = None
        self.active = False
        self.stop_due = False

    def accept(self, msg: Joy, now: int) -> bool:
        moving = self._accept(msg, now)
        if self.active and not moving:
            self.stop_due = True
        self.active = moving
        return moving

    def take_stop(self) -> bool:
        """Return True once after motion was allowed and then withdrawn."""
        due, self.stop_due = self.stop_due, False
        return due

    def _accept(self, msg: Joy, now: int) -> bool:
        self.pending = None
        stamp = Time.from_msg(msg.header.stamp).nanoseconds
        if (
            stamp <= self.last
            or not 0 <= now - stamp < self.timeout
            or len(msg.axes) <= max(self.x, self.z)
            or len(msg.buttons) <= self.button
            or msg.buttons[self.button] not in (0, 1)
            or not all(-1 <= v <= 1 for v in msg.axes)
        ):
            self.armed = False
            return False
        if stamp - self.last >= self.timeout:
            self.armed = False
        self.last = stamp
        if not msg.buttons[self.button]:
            self.armed = True
            return False
        if not self.armed:
            return False
        self.pending = (self.linear * msg.axes[self.x], self.angular * msg.axes[self.z])
        return True

    def check(self, msg: TwistStamped, now: int) -> bool:
        pending, self.pending = self.pending, None
        t = msg.twist
        return (
            pending is not None
            and self.last <= Time.from_msg(msg.header.stamp).nanoseconds <= now
            and 0 <= now - self.last < self.timeout
            and abs(t.linear.x) <= self.linear
            and abs(t.angular.z) <= self.angular
            and math.isclose(t.linear.x, pending[0], rel_tol=1e-6)
            and math.isclose(t.angular.z, pending[1], rel_tol=1e-6)
            and t.linear.y == t.linear.z == t.angular.x == t.angular.y == 0
        )


def main() -> None:
    # Keep the context alive on SIGINT/SIGTERM so the final zero can still be sent.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    node = Node('teleop_gate', automatically_declare_parameters_from_overrides=True)
    params = {
        name: node.get_parameter(name).value
        for name in (
            'enable_button',
            'linear_axis',
            'angular_axis',
            'teleop_max_linear_mps',
            'max_angular_rps',
            'cmd_timeout_s',
            'rate_hz',
            'keyboard_device',
        )
    }
    gate = Gate(params, params)
    output = node.create_publisher(TwistStamped, '/cmd_vel/teleop', command())
    filtered = node.create_publisher(Joy, '~/filtered', command())

    def stop(stamp: int | None = None) -> None:
        # Prefer the triggering input stamp: with sim time the arbiter clock may lag ours.
        now = node.get_clock().now().nanoseconds
        if stamp is None or not 0 <= now - stamp < gate.timeout:
            stamp = now
        zero = TwistStamped()
        zero.header.stamp = Time(nanoseconds=stamp).to_msg()
        zero.header.frame_id = 'base_link'
        output.publish(zero)

    def receive(msg: Joy) -> None:
        if gate.accept(msg, node.get_clock().now().nanoseconds):
            filtered.publish(msg)
        elif gate.take_stop():
            stop(Time.from_msg(msg.header.stamp).nanoseconds)

    def forward(msg: TwistStamped) -> None:
        if gate.check(msg, node.get_clock().now().nanoseconds):
            msg.header.stamp = Time(nanoseconds=gate.last).to_msg()
            msg.header.frame_id = 'base_link'
            output.publish(msg)

    node.create_subscription(TwistStamped, '~/scaled', forward, command())
    if params['keyboard_device']:
        from evdev import ecodes, InputDevice

        device = InputDevice(params['keyboard_device'])
        device.grab()  # Dedicated keyboard only. Exit on EBUSY.

        def poll() -> None:
            # EVIOCGKEY reads actual key state. Unplug/error terminates the source.
            enabled, x, z = keyboard_axes({ecodes.KEY.get(k) for k in device.active_keys()})
            axes = [0.0] * (max(gate.x, gate.z) + 1)
            axes[gate.x], axes[gate.z] = x, z
            msg = Joy(axes=axes, buttons=[0] * gate.button + [int(enabled)])
            msg.header.stamp = node.get_clock().now().to_msg()
            receive(msg)

        node.create_timer(1.0 / params['rate_hz'], poll)
    else:
        node.create_subscription(Joy, '~/raw', receive, qos_profile_sensor_data)
    try:
        # Short waits return to Python, so a signal is handled within about 50 ms.
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.05)
    except KeyboardInterrupt:
        pass
    finally:
        if (gate.active or gate.stop_due) and rclpy.ok():
            stop()  # Best effort. The arbiter timeout still stops a dead source.
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
