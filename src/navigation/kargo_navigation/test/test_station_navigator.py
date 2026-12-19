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

"""Exercise the ROS action boundary with a private, cancelable Nav2 double."""

import math
from pathlib import Path
import shutil
import tempfile
import time
import unittest

from action_msgs.msg import GoalStatus
from kargo_config import load_site
from kargo_interfaces.action import GoToStation
from launch import LaunchDescription
from launch_ros.actions import Node
import launch_testing
from nav2_msgs.action import NavigateToPose
import rclpy
from rclpy.action import ActionClient, ActionServer, CancelResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.task import Future

ROOT = tempfile.TemporaryDirectory()
SITE = Path(ROOT.name) / 'sites/sim_campus'
shutil.copytree(load_site('sim_campus').directory, SITE)
(SITE / 'maps').mkdir(exist_ok=True)
(SITE / 'maps/main.yaml').write_text('image: test.pgm\n')
TARGET = '/test_t043/station'
NAV = '/test_t043/nav'


def generate_test_description():
    return LaunchDescription(
        [
            Node(
                package='kargo_navigation',
                executable='station_navigator.py',
                parameters=[{'site': 'sim_campus', 'config_dir': ROOT.name}],
                remappings=[('/navigation/go_to_station', TARGET), ('/navigate_to_pose', NAV)],
            ),
            launch_testing.actions.ReadyToTest(),
        ]
    )


class TestStation(unittest.TestCase):
    def test_action(self):
        rclpy.init()
        self.addCleanup(rclpy.try_shutdown)
        n = rclpy.create_node('station_probe')
        self.addCleanup(n.destroy_node)
        poses = []
        canceled = []
        gate = Future()

        async def execute(goal):
            poses.append(goal.request.pose)
            if len(poses) == 1:
                goal.publish_feedback(NavigateToPose.Feedback(distance_remaining=2.0))
                goal.succeed()
            else:
                await gate
                goal.canceled()
                canceled.append(True)
            return NavigateToPose.Result()

        def cancel(goal):
            gate.set_result(True)
            return CancelResponse.ACCEPT

        server = ActionServer(
            n,
            NavigateToPose,
            NAV,
            execute,
            cancel_callback=cancel,
            callback_group=ReentrantCallbackGroup(),
        )
        self.addCleanup(server.destroy)
        client = ActionClient(n, GoToStation, TARGET)
        self.addCleanup(client.destroy)
        self.assertTrue(client.wait_for_server(timeout_sec=10))

        def wait(future):
            rclpy.spin_until_future_complete(n, future, timeout_sec=5)
            self.assertTrue(future.done())
            return future.result()

        def send(name):
            return wait(client.send_goal_async(GoToStation.Goal(station_id=name)))

        self.assertFalse(send('missing').accepted)
        end = time.monotonic() + 5
        first = send('dropoff_a')
        while not first.accepted and time.monotonic() < end:
            rclpy.spin_once(n, timeout_sec=0.05)
            first = send('dropoff_a')
        self.assertTrue(first.accepted)
        result = wait(first.get_result_async())
        self.assertEqual(result.result.outcome, GoToStation.Result.OUTCOME_ARRIVED)
        self.assertEqual(len(poses), 1)
        pose = poses[0]
        self.assertEqual(pose.header.frame_id, 'map')
        self.assertEqual((pose.pose.position.x, pose.pose.position.y), (12.0, 4.0))
        self.assertAlmostEqual(pose.pose.orientation.z, math.sin(1.57 / 2))
        second = send('dropoff_b')
        self.assertTrue(second.accepted)
        end = time.monotonic() + 4
        while len(poses) < 2 and time.monotonic() < end:
            rclpy.spin_once(n, timeout_sec=0.05)
        self.assertEqual(len(poses), 2)
        self.assertFalse(send('base').accepted)
        self.assertTrue(wait(second.cancel_goal_async()).goals_canceling)
        response = wait(second.get_result_async())
        self.assertTrue(canceled)
        self.assertEqual(response.status, GoalStatus.STATUS_CANCELED)
        self.assertEqual(response.result.outcome, GoToStation.Result.OUTCOME_CANCELED)
