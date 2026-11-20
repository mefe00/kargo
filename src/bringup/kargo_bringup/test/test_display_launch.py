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
display.launch.py profile:=sim: the model reaches /robot_description and TF, the wheels turn.

The same checks a person does in Foxglove's 3D panel (kargo_description/README.md), automated.
"""

import math
from pathlib import Path
import time
import unittest

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
import launch_testing
import launch_testing.actions
import launch_testing.asserts
import pytest
import rclpy
from rclpy.duration import Duration
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from rclpy.time import Time
from std_msgs.msg import String
from tf2_ros import Buffer, TransformListener

LAUNCH_FILE = Path(get_package_share_directory('kargo_bringup')) / 'launch' / 'display.launch.py'
TIMEOUT_S = 20.0


@pytest.mark.launch_test
def generate_test_description():
    display = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(str(LAUNCH_FILE)),
        launch_arguments={'profile': 'sim', 'joints': 'spin', 'spin_rate': '2.0'}.items(),
    )
    return LaunchDescription([display, launch_testing.actions.ReadyToTest()])


class TestDisplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rclpy.init()
        cls.node = rclpy.create_node('display_launch_test')
        cls.buffer = Buffer()
        cls.listener = TransformListener(cls.buffer, cls.node)

    @classmethod
    def tearDownClass(cls):
        cls.node.destroy_node()
        rclpy.shutdown()

    def _spin_until(self, done, timeout_s=TIMEOUT_S):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=0.1)
            if done():
                return True
        return False

    def _transform(self, child):
        def ready():
            return self.buffer.can_transform('base_footprint', child, Time())

        self.assertTrue(self._spin_until(ready), f'no TF base_footprint -> {child}')
        return self.buffer.lookup_transform(
            'base_footprint', child, Time(), timeout=Duration(seconds=1.0)
        ).transform

    def test_robot_description_is_latched(self):
        received = []
        qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,  # contracts: state_latched
        )
        self.node.create_subscription(String, '/robot_description', received.append, qos)
        self.assertTrue(self._spin_until(lambda: bool(received)), 'no /robot_description')
        self.assertIn('<robot name="kargo"', received[0].data)

    def test_static_frames_reach_tf(self):
        lidar = self._transform('lidar_link').translation
        # sim profile: lidar mount z 0.30 above base_link, base_link 0.0825 above the floor.
        self.assertAlmostEqual(lidar.x, 0.20, places=6)
        self.assertAlmostEqual(lidar.z, 0.3825, places=6)
        for frame in ('camera_depth_optical_frame', 'imu_link', 'compartment_link'):
            self._transform(frame)

    def test_wheels_turn_forward(self):
        def pitch(rotation):
            # Wheel joints turn about +y only, so the rotation is a pure pitch.
            return 2.0 * math.atan2(rotation.y, rotation.w)

        first = pitch(self._transform('wheel_front_left_link').rotation)
        moved = []

        def turned():
            rotation = self.buffer.lookup_transform(
                'base_footprint', 'wheel_front_left_link', Time()
            ).transform.rotation
            delta = math.remainder(pitch(rotation) - first, math.tau)
            moved.append(delta)
            return delta > 0.2

        self.assertTrue(self._spin_until(turned, 5.0), f'wheel did not turn forward: {moved[-3:]}')


@launch_testing.post_shutdown_test()
class TestShutdown(unittest.TestCase):
    def test_processes_exit_cleanly(self, proc_info):
        launch_testing.asserts.assertExitCodes(proc_info, allowable_exit_codes=[0, -2, -15])
