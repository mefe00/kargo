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

"""T-018: inject only isolated messages, never use robot control topics."""

import math
import tempfile
import time
import unittest

from geometry_msgs.msg import TwistStamped
from kargo_common_py.qos import (
    command,
    default_qos,
    sensor_image,
    sensor_imu,
    sensor_scan,
    state_latched,
)
from kargo_config.loader import load_profile
from kargo_config.params import health_monitor_params
from kargo_interfaces.msg import MotorState, MotorStateArray, SafetyState, SystemState
from kargo_interfaces.srv import SetSystemMode
from launch import LaunchDescription
from launch_ros.actions import Node
import launch_testing
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
from nav_msgs.msg import Odometry
import rclpy
from rclpy.duration import Duration
from sensor_msgs.msg import Image, Imu, LaserScan
from std_msgs.msg import Bool

PARAMS = health_monitor_params(load_profile('sim').data)
PARAMS['use_sim_time'] = False
THERMAL = tempfile.NamedTemporaryFile()
THERMAL.write(b'30000')
THERMAL.flush()
PARAMS['thermal_path'] = THERMAL.name
TOPICS = [
    '/sensors/lidar/scan',
    '/sensors/depth/image',
    '/sensors/imu/data',
    '/platform/odom/wheel',
    '/platform/motor_states',
    '/safety/estop_hw',
    '/platform/cmd_vel',
    '/safety/state',
    '/diagnostics',
]


def generate_test_description():
    return LaunchDescription(
        [
            Node(
                package='kargo_safety',
                executable='health_monitor_node',
                parameters=[PARAMS],
                remappings=[(t, '/test_t018' + t) for t in TOPICS],
            ),
            Node(
                package='kargo_safety',
                executable='system_state_node',
                name='test_t018_fsm',
                remappings=[
                    (t, '/test_t018' + t)
                    for t in (
                        '/system/set_mode',
                        '/system/state',
                        '/safety/events',
                        '/safety/estop_hw',
                        '/safety/state',
                    )
                ],
            ),
            launch_testing.actions.ReadyToTest(),
        ]
    )


class TestHealth(unittest.TestCase):
    def test_faults(self):
        rclpy.init()
        self.addCleanup(rclpy.try_shutdown)
        n = rclpy.create_node('test_health')
        self.addCleanup(n.destroy_node)
        modes = []
        n.create_subscription(
            SystemState, '/test_t018/system/state', modes.append, state_latched()
        )
        change = n.create_client(ChangeState, '/test_t018_fsm/change_state')
        reset = n.create_client(SetSystemMode, '/test_t018/system/set_mode')

        def call(client, req):
            self.assertTrue(client.wait_for_service(timeout_sec=6))
            future = client.call_async(req)
            rclpy.spin_until_future_complete(n, future, timeout_sec=4)
            self.assertTrue(future.done())
            return future.result()

        def clear():
            req = SetSystemMode.Request(
                request=SetSystemMode.Request.REQUEST_RESET, requester='test'
            )
            self.assertTrue(call(reset, req).accepted)

        for step in (Transition.TRANSITION_CONFIGURE, Transition.TRANSITION_ACTIVATE):
            self.assertTrue(
                call(change, ChangeState.Request(transition=Transition(id=step))).success
            )
        states = []
        n.create_subscription(
            SafetyState, '/test_t018/safety/state', states.append, state_latched()
        )
        types = [LaserScan, Image, Imu, Odometry, MotorStateArray, Bool, TwistStamped]
        profiles = [
            sensor_scan,
            sensor_image,
            sensor_imu,
            default_qos,
            default_qos,
            state_latched,
            command,
        ]
        pubs = [
            n.create_publisher(t, '/test_t018' + name, q())
            for t, name, q in zip(types, TOPICS[:7], profiles, strict=True)
        ]
        scan, depth, imu, odom, arr, button, cmd = msgs = [t() for t in types]
        scan.header.frame_id = 'lidar_link'
        scan.ranges = [2.0]
        depth.header.frame_id = 'camera_depth_optical_frame'
        depth.encoding = '16UC1'
        depth.width = depth.height = 1
        depth.step = 2
        depth.data = [1, 1]
        imu.header.frame_id = 'imu_link'
        odom.header.frame_id = 'odom'
        cmd.header.frame_id = 'base_link'
        arr.motors = [
            MotorState(name=w, feedback_valid=True, temperature=30.0) for w in PARAMS['wheels']
        ]

        def angle(degrees):
            pitch = math.radians(degrees) + PARAMS['imu_rpy'][1]
            imu.linear_acceleration.x = -9.81 * math.sin(pitch)
            imu.linear_acceleration.z = 9.81 * math.cos(pitch)

        def until(condition, timeout=4.0, omit=()):
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                # Delayed samples must not look like a backwards clock jump.
                stamp = (n.get_clock().now() - Duration(seconds=0.035)).to_msg()
                for motor in arr.motors:
                    motor.last_feedback = stamp
                for i, (pub, msg) in enumerate(zip(pubs, msgs, strict=True)):
                    if i in omit:
                        continue
                    if i != 5:
                        msg.header.stamp = stamp
                    pub.publish(msg)
                pause = time.monotonic() + 0.025
                while time.monotonic() < pause:
                    rclpy.spin_once(n, timeout_sec=0.004)
                if states and condition(states[-1]):
                    return
            self.fail(str(states[-1:]))

        angle(0)
        until(lambda s: s.level == s.LEVEL_STOP, omit=range(7))

        def healthy(s):
            return s.level == s.LEVEL_OK

        until(healthy)
        until(lambda s: s.level == s.LEVEL_STOP and 'lidar' in s.triggers, 0.5, (0,))
        start = time.monotonic()
        until(healthy)
        self.assertGreaterEqual(time.monotonic() - start, 1.95)
        scan.ranges = [float('nan')]
        until(lambda s: 'lidar' in s.triggers, 0.5)
        scan.ranges = [2.0]
        until(healthy)
        until(lambda s: s.level == s.LEVEL_SLOW and s.speed_limit <= 0.30001, 1, (1,))
        until(healthy)
        until(lambda s: 'fault:odom' in s.triggers, 1, (3,))
        until(healthy)
        until(lambda s: healthy(s) and modes and modes[-1].mode == SystemState.MODE_FAULT)
        clear()
        until(lambda s: 'estop_input' in s.triggers, 1, (5,))
        until(healthy)
        motor = arr.motors[0]
        motor.feedback_valid = False
        until(lambda s: 'fault:motor_feedback' in s.triggers)
        motor.feedback_valid = True
        until(healthy)
        until(lambda s: healthy(s) and modes[-1].mode == SystemState.MODE_FAULT)
        clear()
        motor.temperature = 55.0
        until(lambda s: s.level == s.LEVEL_SLOW)
        motor.temperature = 60.0
        until(lambda s: s.level == s.LEVEL_STOP and 'temperature' in s.triggers)
        motor.temperature = 30.0
        until(healthy)
        angle(25.0)
        until(lambda s: s.level == s.LEVEL_ESTOP and 'tilt' in s.triggers)
        angle(0)
        until(healthy)
        until(lambda s: healthy(s) and modes[-1].mode == SystemState.MODE_ESTOP)
        clear()
        # A single high-rate sample must reach the latch, even between timer ticks.
        angle(26)
        imu.header.stamp = (n.get_clock().now() - Duration(seconds=0.034)).to_msg()
        pubs[2].publish(imu)
        angle(0)
        imu.header.stamp = (n.get_clock().now() - Duration(seconds=0.033)).to_msg()
        pubs[2].publish(imu)
        until(lambda s: healthy(s) and modes[-1].mode == SystemState.MODE_ESTOP)
        clear()
        cmd.twist.linear.x = 0.2
        motor.current = 6.0
        until(lambda s: 'fault:stall' in s.triggers, 2)
        button.data = True
        until(lambda s: s.level == s.LEVEL_ESTOP)
