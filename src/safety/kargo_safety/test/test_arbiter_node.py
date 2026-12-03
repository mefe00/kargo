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

"""Launch integration test for kargo_safety nodes (T-014)."""

import time
import unittest

from geometry_msgs.msg import TwistStamped
from kargo_common_py.qos import command as qos_command
from kargo_common_py.qos import state_latched as qos_state_latched
from kargo_interfaces.msg import SystemState
from kargo_interfaces.srv import SetSystemMode
from launch import LaunchDescription
from launch_ros.actions import Node
import launch_testing
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
import rclpy
from std_msgs.msg import Bool, UInt32

ARBITER_PARAMS = {
    'use_sim_time': False,
    'cmd_timeout_s': 0.25,
    'state_timeout_s': 1.5,
    'speed_limit_floor_mps': 0.15,
    'heartbeat_hz': 50.0,
    'max_linear_mps': 0.6,
    'max_angular_rps': 1.0,
    'max_linear_accel_mps2': 0.5,
    'max_linear_decel_mps2': 1.0,
    'max_angular_accel_rps2': 1.5,
    'teleop_max_linear_mps': 0.4,
    'degraded_max_linear_mps': 0.3,
    'site_max_linear_mps': 0.5,
}


def generate_test_description():
    return (
        LaunchDescription(
            [
                Node(
                    package='kargo_safety',
                    executable='health_monitor_v0_node',
                    name='health_monitor',
                    output='screen',
                ),
                Node(
                    package='kargo_safety',
                    executable='system_state_node',
                    name='system_state',
                    parameters=[{'state_timeout_s': 0.6}],
                    output='screen',
                ),
                Node(
                    package='kargo_safety',
                    executable='motion_arbiter_node',
                    name='motion_arbiter',
                    parameters=[ARBITER_PARAMS],
                    output='screen',
                ),
                Node(
                    package='kargo_safety',
                    executable='motion_arbiter_node',
                    name='motion_arbiter_missing_param',
                    parameters=[{'use_sim_time': False}],
                    output='screen',
                ),
                launch_testing.actions.ReadyToTest(),
            ]
        ),
        {},
    )


class TestArbiterNode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rclpy.init()
        cls.node = rclpy.create_node('arbiter_launch_test')

    @classmethod
    def tearDownClass(cls):
        cls.node.destroy_node()
        rclpy.shutdown()

    def _call(self, client, req, timeout_s=5.0):
        self.assertTrue(client.wait_for_service(timeout_sec=timeout_s), client.srv_name)
        future = client.call_async(req)
        deadline = time.monotonic() + timeout_s
        while rclpy.ok() and not future.done() and time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=0.05)
        self.assertTrue(future.done(), f'service {client.srv_name} timed out')
        return future.result()

    def _transition(self, node_name, transition_id):
        client = self.node.create_client(ChangeState, f'/{node_name}/change_state')
        req = ChangeState.Request()
        req.transition.id = transition_id
        res = self._call(client, req)
        self.node.destroy_client(client)
        return res.success

    def _activate_lifecycle(self, node_name):
        self.assertTrue(self._transition(node_name, Transition.TRANSITION_CONFIGURE), node_name)
        self.assertTrue(self._transition(node_name, Transition.TRANSITION_ACTIVATE), node_name)

    def _spin_for(self, seconds):
        t_end = time.monotonic() + seconds
        while time.monotonic() < t_end:
            rclpy.spin_once(self.node, timeout_sec=0.02)

    def test_missing_parameters_fail_configure(self):
        # T-004 K6 / docs/05 §3: missing required parameter must reject configure.
        self.assertFalse(
            self._transition('motion_arbiter_missing_param', Transition.TRANSITION_CONFIGURE)
        )

    def test_zero_in_idle_teleop_estop_and_lifecycle_safety(self):
        for name in ('health_monitor', 'system_state', 'motion_arbiter'):
            self._activate_lifecycle(name)

        cmds = []
        heartbeats = []
        states = []
        sub_cmd = self.node.create_subscription(
            TwistStamped, '/platform/cmd_vel', cmds.append, qos_command()
        )
        sub_hb = self.node.create_subscription(
            UInt32, '/safety/heartbeat', heartbeats.append, qos_command()
        )
        sub_sys = self.node.create_subscription(
            SystemState, '/system/state', states.append, qos_state_latched()
        )
        pub_teleop = self.node.create_publisher(TwistStamped, '/cmd_vel/teleop', qos_command())
        pub_estop = self.node.create_publisher(Bool, '/safety/estop_hw', qos_state_latched())
        set_mode = self.node.create_client(SetSystemMode, '/system/set_mode')

        try:
            # 1. In IDLE with no inputs: 50 Hz zero /platform/cmd_vel and rising heartbeat (F-04).
            self._spin_for(0.6)
            self.assertGreater(len(cmds), 15)
            self.assertGreater(len(heartbeats), 15)
            self.assertTrue(
                all(m.twist.linear.x == 0.0 and m.twist.angular.z == 0.0 for m in cmds)
            )
            self.assertTrue(all(m.header.frame_id == 'base_link' for m in cmds))
            self.assertGreater(heartbeats[-1].data, heartbeats[0].data)

            # 2. Switch to MANUAL, drive via /cmd_vel/teleop (clamped to 0.4 m/s), verify stamp.
            req = SetSystemMode.Request(
                request=SetSystemMode.Request.REQUEST_MANUAL, requester='cli'
            )
            res = self._call(set_mode, req)
            self.assertTrue(res.accepted)
            self.assertEqual(res.mode, SystemState.MODE_MANUAL)

            cmds.clear()
            t_end = time.monotonic() + 1.2
            last_src_ns = 0
            while time.monotonic() < t_end:
                now_ns = self.node.get_clock().now().nanoseconds
                # Stamp slightly in the past (50 ms) to verify arbiter emits its OWN now().
                src_ns = now_ns - 50_000_000
                last_src_ns = src_ns
                msg = TwistStamped()
                msg.header.stamp.sec = src_ns // 1_000_000_000
                msg.header.stamp.nanosec = src_ns % 1_000_000_000
                msg.header.frame_id = 'base_link'
                msg.twist.linear.x = 0.6  # above teleop cap 0.4
                pub_teleop.publish(msg)
                rclpy.spin_once(self.node, timeout_sec=0.02)
            self.assertGreater(len(cmds), 20)
            self.assertGreater(cmds[-1].twist.linear.x, 0.30)
            self.assertLessEqual(cmds[-1].twist.linear.x, 0.4001)
            out_ns = cmds[-1].header.stamp.sec * 1_000_000_000 + cmds[-1].header.stamp.nanosec
            self.assertGreater(out_ns, last_src_ns)

            # 3. KRITIK-2 regression: deactivate while moving -> zero; reactivate with no cmd -> 0.
            cmds.clear()
            self.assertTrue(self._transition('motion_arbiter', Transition.TRANSITION_DEACTIVATE))
            self._spin_for(0.15)
            self.assertTrue(len(cmds) >= 1 and cmds[-1].twist.linear.x == 0.0)
            cmds.clear()
            self.assertTrue(self._transition('motion_arbiter', Transition.TRANSITION_ACTIVATE))
            self._spin_for(0.25)
            self.assertGreater(len(cmds), 5)
            self.assertTrue(all(m.twist.linear.x == 0.0 for m in cmds))

            # 4. ONEMLI-2 regression: system_state deactivate -> IDLE; inactive rejects set_mode;
            #    reactivate stays IDLE (never auto-resumes MANUAL).
            self.assertTrue(self._transition('system_state', Transition.TRANSITION_DEACTIVATE))
            self._spin_for(0.15)
            self.assertEqual(states[-1].mode, SystemState.MODE_IDLE)
            res_inact = self._call(set_mode, req)
            self.assertFalse(res_inact.accepted)
            self.assertTrue(self._transition('system_state', Transition.TRANSITION_ACTIVATE))
            self._spin_for(0.15)
            self.assertEqual(states[-1].mode, SystemState.MODE_IDLE)

            # 5. Re-enter MANUAL and trigger hardware ESTOP -> immediate zero & latched ESTOP.
            self.assertTrue(self._call(set_mode, req).accepted)
            pub_estop.publish(Bool(data=True))
            t_end = time.monotonic() + 0.4
            while time.monotonic() < t_end:
                msg = TwistStamped()
                msg.header.stamp = self.node.get_clock().now().to_msg()
                msg.twist.linear.x = 0.4
                pub_teleop.publish(msg)
                rclpy.spin_once(self.node, timeout_sec=0.02)
            self.assertEqual(cmds[-1].twist.linear.x, 0.0)
            self.assertEqual(states[-1].mode, SystemState.MODE_ESTOP)

            # Reset rejected while pressed and rejected for kargo_mission.
            res_reset = self._call(
                set_mode,
                SetSystemMode.Request(
                    request=SetSystemMode.Request.REQUEST_RESET, requester='cli'
                ),
            )
            self.assertFalse(res_reset.accepted)

            pub_estop.publish(Bool(data=False))
            self._spin_for(0.2)
            res_mission = self._call(
                set_mode,
                SetSystemMode.Request(
                    request=SetSystemMode.Request.REQUEST_RESET, requester='kargo_mission'
                ),
            )
            self.assertFalse(res_mission.accepted)

            res_ok = self._call(
                set_mode,
                SetSystemMode.Request(
                    request=SetSystemMode.Request.REQUEST_RESET, requester='foxglove'
                ),
            )
            self.assertTrue(res_ok.accepted)
            self.assertEqual(res_ok.mode, SystemState.MODE_IDLE)

            # 6. ONEMLI-3 regression: health_monitor deactivated -> stale/STOP rejects AUTONOMOUS.
            self.assertTrue(self._transition('health_monitor', Transition.TRANSITION_DEACTIVATE))
            self._spin_for(0.8)  # > system_state state_timeout_s (0.6 s)
            res_auto = self._call(
                set_mode,
                SetSystemMode.Request(
                    request=SetSystemMode.Request.REQUEST_AUTONOMOUS, requester='cli'
                ),
            )
            self.assertFalse(res_auto.accepted)
        finally:
            self.node.destroy_subscription(sub_cmd)
            self.node.destroy_subscription(sub_hb)
            self.node.destroy_subscription(sub_sys)
            self.node.destroy_publisher(pub_teleop)
            self.node.destroy_publisher(pub_estop)
            self.node.destroy_client(set_mode)
