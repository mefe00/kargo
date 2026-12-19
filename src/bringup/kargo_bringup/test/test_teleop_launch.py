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

"""Drive the real converter and arbiter on isolated topics, without hardware."""

from pathlib import Path
import runpy
import time
import unittest

from geometry_msgs.msg import TwistStamped
from kargo_common_py.qos import command, state_latched
from kargo_config import load_validated
from kargo_config.params import motion_arbiter_params
from kargo_interfaces.msg import SafetyState, SystemState
from launch import LaunchDescription
from launch_ros.actions import Node, PushRosNamespace, SetRemap
from launch_testing.actions import ReadyToTest
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
import rclpy
from sensor_msgs.msg import Joy

LIMITS = motion_arbiter_params(load_validated('sim', 'teleop').profile.data)
LIMITS['use_sim_time'] = False


def generate_test_description():
    path = Path(__file__).parents[1] / 'launch/teleop.launch.py'
    gate, converter, _ = runpy.run_path(str(path))['_nodes'](LIMITS, '')
    return LaunchDescription(
        [
            PushRosNamespace('test_t013'),
            SetRemap(src='/safety/heartbeat', dst='/test_t013/heartbeat'),
            SetRemap(src='/platform/cmd_vel', dst='/test_t013/output'),
            SetRemap(src='/cmd_vel/teleop', dst='/test_t013/input'),
            SetRemap(src='/system/state', dst='/test_t013/system'),
            SetRemap(src='/safety/state', dst='/test_t013/safety'),
            gate,
            converter,
            Node(
                package='kargo_safety',
                executable='motion_arbiter_node',
                name='test_t013_arbiter',
                parameters=[LIMITS],
            ),
            ReadyToTest(),
        ]
    )


class TestDeadman(unittest.TestCase):
    def test_release(self):
        rclpy.init()
        self.addCleanup(rclpy.try_shutdown)
        node = rclpy.create_node('test_t013')
        self.addCleanup(node.destroy_node)
        client = node.create_client(ChangeState, '/test_t013/test_t013_arbiter/change_state')
        self.assertTrue(client.wait_for_service(timeout_sec=10))
        for step in (Transition.TRANSITION_CONFIGURE, Transition.TRANSITION_ACTIVATE):
            request = ChangeState.Request()
            request.transition.id = step
            future = client.call_async(request)
            rclpy.spin_until_future_complete(node, future, timeout_sec=5)
            self.assertTrue(future.result().success)
        joy = node.create_publisher(Joy, '/test_t013/teleop_gate/raw', command())
        system = node.create_publisher(SystemState, '/test_t013/system', state_latched())
        safety = node.create_publisher(SafetyState, '/test_t013/safety', state_latched())
        inputs, outputs = [], []
        source = node.create_subscription(
            TwistStamped, '/test_t013/input', inputs.append, command()
        )
        arrivals = []

        def output(msg):
            outputs.append(msg)
            arrivals.append((time.monotonic(), msg.twist.linear.x))

        result = node.create_subscription(TwistStamped, '/test_t013/output', output, command())

        # ReadyToTest starts the test before DDS discovery is necessarily complete.
        # The gate must see a release before it can accept the first press.
        checks = {
            'raw joystick': joy.get_subscription_count,
            'system state': system.get_subscription_count,
            'safety state': safety.get_subscription_count,
            'teleop input': source.get_publisher_count,
            'arbiter output': result.get_publisher_count,
            'converter input': lambda: node.count_subscribers('/test_t013/teleop_gate/filtered'),
            'converter output': lambda: node.count_publishers('/test_t013/teleop_gate/scaled'),
        }
        deadline = time.monotonic() + 10.0
        while missing := [name for name, count in checks.items() if not count()]:
            if time.monotonic() >= deadline:
                self.fail(f'DDS discovery timed out waiting for {", ".join(missing)}')
            rclpy.spin_once(node, timeout_sec=0.05)

        def drive(pressed, seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                stamp = node.get_clock().now().to_msg()
                manual = SystemState(mode=SystemState.MODE_MANUAL)
                ok = SafetyState(level=SafetyState.LEVEL_OK, speed_limit=float('inf'))
                msg = Joy(axes=[0.0, 1.0], buttons=[0, 0, 0, 0, int(pressed)])
                manual.header.stamp = ok.header.stamp = msg.header.stamp = stamp
                system.publish(manual)
                safety.publish(ok)
                joy.publish(msg)
                until = time.monotonic() + 0.05
                while time.monotonic() < until:
                    rclpy.spin_once(node, timeout_sec=0.005)

        drive(False, 2)
        self.assertFalse(inputs)
        drive(True, 1.5)
        self.assertGreater(len(inputs), 5)
        self.assertTrue(all(m.header.frame_id == 'base_link' for m in inputs))
        cap = LIMITS['teleop_max_linear_mps']
        self.assertTrue(all(abs(m.twist.linear.x - cap) < 1e-6 for m in inputs))
        self.assertTrue(outputs, 'No arbiter output during the press')
        self.assertGreater(outputs[-1].twist.linear.x, 0)
        held = outputs[-1].twist.linear.x
        inputs.clear()
        released = time.monotonic()
        drive(False, 0.1)
        # One explicit zero, so braking does not wait for the arbiter command timeout.
        self.assertEqual(len(inputs), 1)
        self.assertEqual(inputs[0].twist.linear.x, 0.0)
        self.assertEqual(inputs[0].header.frame_id, 'base_link')
        braking = [t for t, v in arrivals if t >= released and v < held]
        self.assertTrue(braking, 'Arbiter output did not decrease after release')
        self.assertLess(braking[0] - released, LIMITS['cmd_timeout_s'])
        inputs.clear()
        outputs.clear()
        drive(False, LIMITS['cmd_timeout_s'] + cap / LIMITS['max_linear_decel_mps2'] + 0.2)
        self.assertFalse(inputs)
        self.assertGreater(len(outputs), 5)
        self.assertEqual(outputs[-1].twist.linear.x, 0.0)
