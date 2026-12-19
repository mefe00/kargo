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

"""Resolve a validated station to one cancellable Nav2 action. No velocity publisher."""

import math

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from kargo_config import load_site, validate_site
from kargo_interfaces.action import GoToStation
from nav2_msgs.action import NavigateToPose
import rclpy
from rclpy.action import ActionClient, ActionServer, CancelResponse, GoalResponse
from rclpy.action.server import ServerGoalHandle
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.node import Node


def stations(site_id: str, config_dir: str) -> dict:
    site = load_site(site_id, config_dir or None)
    report = validate_site(site, 'mission')
    if not report.ok:
        raise ValueError(f'Invalid site for station navigation: {report.issues}')
    if len(site.data['zones']) != 1:
        raise ValueError('Cross-zone navigation requires a zone manager')
    if site.data.get('keepout', {}).get('mask') or site.data.get('speed', {}).get('zones'):
        raise ValueError('Refusing filtered site until Nav2 costmap filters are active')
    return {entry['id']: entry['pose'] for entry in site.data['stations']}


class Navigator(Node):
    def __init__(self) -> None:
        super().__init__('station_navigator')
        self.targets = stations(
            self.declare_parameter('site', '').value,
            self.declare_parameter('config_dir', '').value,
        )
        self.busy = False
        self.child = None
        self.cancel_pending = False
        group = ReentrantCallbackGroup()
        self.nav = ActionClient(self, NavigateToPose, '/navigate_to_pose', callback_group=group)
        self.server = ActionServer(
            self,
            GoToStation,
            '/navigation/go_to_station',
            self.execute,
            goal_callback=self.accept,
            cancel_callback=self.cancel,
            callback_group=group,
        )

    def accept(self, goal: GoToStation.Goal) -> GoalResponse:
        if self.busy or goal.station_id not in self.targets or not self.nav.server_is_ready():
            return GoalResponse.REJECT
        self.busy = True
        self.cancel_pending = False
        return GoalResponse.ACCEPT

    def cancel(self, goal: ServerGoalHandle) -> CancelResponse:
        if not goal.is_active:
            return CancelResponse.REJECT
        self.cancel_pending = True
        if self.child is not None:
            self.child.cancel_goal_async()
        return CancelResponse.ACCEPT

    async def execute(self, goal: ServerGoalHandle) -> GoToStation.Result:
        result = GoToStation.Result
        try:
            if self.cancel_pending:
                goal.canceled()
                return result(outcome=result.OUTCOME_CANCELED, message='Canceled before dispatch')
            x, y, yaw = self.targets[goal.request.station_id]
            pose = PoseStamped()
            pose.header.frame_id = 'map'
            pose.header.stamp = self.get_clock().now().to_msg()
            pose.pose.position.x = float(x)
            pose.pose.position.y = float(y)
            pose.pose.orientation.z = math.sin(yaw / 2)
            pose.pose.orientation.w = math.cos(yaw / 2)

            def feedback(update: object) -> None:
                if not goal.is_active or goal.is_cancel_requested:
                    return
                msg = update.feedback
                eta = msg.estimated_time_remaining
                goal.publish_feedback(
                    GoToStation.Feedback(
                        phase=GoToStation.Feedback.PHASE_NAVIGATING,
                        distance_remaining=msg.distance_remaining,
                        time_remaining=eta.sec + eta.nanosec / 1e9,
                    )
                )

            self.child = await self.nav.send_goal_async(
                NavigateToPose.Goal(pose=pose), feedback_callback=feedback
            )
            if not self.child.accepted:
                if goal.is_cancel_requested:
                    goal.canceled()
                    return result(outcome=result.OUTCOME_CANCELED, message='Canceled')
                goal.abort()
                return result(
                    outcome=result.OUTCOME_NAVIGATION_FAILED, message='Nav2 rejected goal'
                )
            if self.cancel_pending:
                self.child.cancel_goal_async()
            response = await self.child.get_result_async()
            if response.status == GoalStatus.STATUS_CANCELED and goal.is_cancel_requested:
                goal.canceled()
                return result(outcome=result.OUTCOME_CANCELED, message='Nav2 canceled')
            if response.status == GoalStatus.STATUS_SUCCEEDED and response.result.error_code == 0:
                goal.succeed()
                return result(outcome=result.OUTCOME_ARRIVED, message='Nav2 reached station')
            goal.abort()
            return result(outcome=result.OUTCOME_NAVIGATION_FAILED, message='Nav2 did not arrive')
        finally:
            self.child = None
            self.busy = False


def main() -> None:
    rclpy.init()
    node = Navigator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.server.destroy()
        node.nav.destroy()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
