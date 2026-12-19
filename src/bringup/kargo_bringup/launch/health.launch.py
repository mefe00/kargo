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


"""Standalone profile-driven T-018 monitor. No vehicle or actuator launch."""

from kargo_config import load_validated
from kargo_config.params import health_monitor_params
from launch import LaunchContext, LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _monitor(context: LaunchContext) -> list[Node]:
    profile = LaunchConfiguration('profile').perform(context)
    cfg = load_validated(profile, 'teleop')
    params = health_monitor_params(cfg.profile.data)
    return [Node(package='kargo_safety', executable='health_monitor_node', parameters=[params])]


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription(
        [
            DeclareLaunchArgument('profile'),
            OpaqueFunction(function=_monitor),
        ]
    )
