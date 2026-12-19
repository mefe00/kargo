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

"""End-to-end simulator test with isolated command topics and a real motion arbiter."""

from collections import Counter
import os
import time
import unittest

from ament_index_python.packages import get_package_share_path
from geometry_msgs.msg import TwistStamped
from kargo_common_py.qos import command, sensor_image, sensor_imu, sensor_scan, state_latched
from kargo_config import load_validated, motion_arbiter_params
from kargo_interfaces.msg import SafetyState, SystemState
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
import launch_testing
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
from nav_msgs.msg import Odometry
import rclpy
from rclpy.parameter import Parameter
from sensor_msgs.msg import CameraInfo, Image, Imu, LaserScan


def generate_test_description():
    if os.getenv('KARGO_SIM_SMOKE') != '1' or os.getenv('ROS_DOMAIN_ID') in (None, '0', '42'):
        raise RuntimeError('Use the dedicated simulation test runner')
    path = get_package_share_path('kargo_sim') / 'launch/campus.launch.py'
    params = motion_arbiter_params(load_validated('sim', 'teleop').profile.data)
    return LaunchDescription(
        [
            IncludeLaunchDescription(PythonLaunchDescriptionSource(str(path))),
            Node(
                package='kargo_safety',
                executable='motion_arbiter_node',
                name='test_t021_arbiter',
                parameters=[params],
                remappings=[
                    ('/cmd_vel/teleop', '/test_t021/input'),
                    ('/system/state', '/test_t021/system'),
                    ('/safety/state', '/test_t021/safety'),
                    ('/platform/cmd_vel', '/test_t021/drive'),
                    ('/safety/heartbeat', '/test_t021/hb'),
                ],
            ),
            launch_testing.actions.ReadyToTest(),
        ]
    )


class Smoke(unittest.TestCase):
    def test_drive(self):
        rclpy.init()
        self.addCleanup(rclpy.try_shutdown)
        n = rclpy.create_node(
            'sim_test', parameter_overrides=[Parameter('use_sim_time', value=True)]
        )
        self.addCleanup(n.destroy_node)
        odom = []
        drive = []
        frames = {}
        counts = Counter()
        n.create_subscription(Odometry, '/platform/odom/wheel', odom.append, 10)
        n.create_subscription(TwistStamped, '/test_t021/drive', drive.append, command())

        def sample(msg, key):
            frames[key] = (msg.header.frame_id, getattr(msg, 'encoding', ''))
            counts[key] += 1

        topics = {
            'imu/data': (Imu, sensor_imu),
            'lidar/scan': (LaserScan, sensor_scan),
            'depth/image': (Image, sensor_image),
            'color/image': (Image, sensor_image),
            'depth/camera_info': (CameraInfo, sensor_image),
            'color/camera_info': (CameraInfo, sensor_image),
        }
        for k, (typ, q) in topics.items():
            n.create_subscription(typ, '/sensors/' + k, lambda msg, key=k: sample(msg, key), q())
        system = n.create_publisher(SystemState, '/test_t021/system', state_latched())
        safety = n.create_publisher(SafetyState, '/test_t021/safety', state_latched())
        teleop = n.create_publisher(TwistStamped, '/test_t021/input', command())
        client = n.create_client(ChangeState, '/test_t021_arbiter/change_state')
        self.assertTrue(client.wait_for_service(timeout_sec=12))
        for step in (Transition.TRANSITION_CONFIGURE, Transition.TRANSITION_ACTIVATE):
            future = client.call_async(ChangeState.Request(transition=Transition(id=step)))
            rclpy.spin_until_future_complete(n, future, timeout_sec=6)
            self.assertTrue(future.result().success)
        end = time.monotonic() + 55
        while (len(odom) < 10 or not drive or len(frames) < 6) and time.monotonic() < end:
            rclpy.spin_once(n, timeout_sec=0.05)
        print('startup', len(odom), len(drive), frames, counts, flush=True)
        self.assertTrue(odom and drive)
        self.assertEqual(set(topics), set(frames))
        self.assertEqual(frames['depth/image'], ('camera_depth_optical_frame', '16UC1'))
        self.assertEqual(frames['color/image'], ('camera_color_optical_frame', 'rgb8'))
        self.assertEqual(frames['imu/data'][0], 'imu_link')
        self.assertEqual(frames['lidar/scan'][0], 'lidar_link')
        start_x = odom[-1].pose.pose.position.x
        start = time.monotonic()
        sim = n.get_clock().now().nanoseconds
        counts.clear()
        elapsed = 0
        while elapsed < 3 and time.monotonic() - start < 40:
            now = n.get_clock().now()
            elapsed = (now.nanoseconds - sim) / 1e9
            s = SystemState(mode=SystemState.MODE_MANUAL)
            ok = SafetyState(level=SafetyState.LEVEL_OK, speed_limit=float('inf'))
            cmd = TwistStamped()
            s.header.stamp = ok.header.stamp = cmd.header.stamp = now.to_msg()
            cmd.header.frame_id = 'base_link'
            cmd.twist.linear.x = 0.2
            system.publish(s)
            safety.publish(ok)
            if elapsed < 1.8:
                teleop.publish(cmd)
            until = time.monotonic() + 0.02
            while time.monotonic() < until:
                rclpy.spin_once(n, timeout_sec=0.004)
        delta = odom[-1].pose.pose.position.x - start_x
        print(
            'RTF', elapsed / (time.monotonic() - start), 'dx', delta, 'samples', counts, flush=True
        )
        self.assertGreaterEqual(elapsed, 3)
        self.assertTrue(any(m.twist.linear.x > 0 for m in drive))
        self.assertGreater(delta, 0.05)
        self.assertEqual(drive[-1].twist.linear.x, 0.0)
        self.assertLess(abs(odom[-1].twist.twist.linear.x), 0.02)
