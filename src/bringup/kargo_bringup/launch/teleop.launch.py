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

"""Select one local deadman source. Never launch motors or request MANUAL."""

import atexit
import fcntl
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from kargo_config import load_validated
from kargo_config.loader import read_yaml
from kargo_config.params import motion_arbiter_params
from launch import LaunchContext, LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction, Shutdown
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def _reserve(directory: Path) -> None:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = (directory / 'teleop.lock').open('a')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise
    atexit.register(handle.close)


def _setup(context: LaunchContext) -> list[Node]:
    profile = LaunchConfiguration('profile').perform(context)
    keyboard = LaunchConfiguration('keyboard_device').perform(context)
    cfg = load_validated(profile, 'teleop')
    limits = motion_arbiter_params(cfg.profile.data)
    _reserve(Path.home() / '.ros' / 'kargo')
    return _nodes(limits, keyboard)


def _nodes(limits: dict, keyboard: str) -> list[Node]:
    root = Path(get_package_share_directory('kargo_bringup'))
    mapping = read_yaml(root / 'config/teleop.yaml')
    button, x, z = (mapping[k] for k in ('enable_button', 'linear_axis', 'angular_axis'))
    if any(type(i) is not int or not 0 <= i < 128 for i in (button, x, z)) or x == z:
        raise ValueError('Invalid teleop button or axes')
    if mapping['rate_hz'] != 20.0:
        raise ValueError('Expected 20 Hz per /cmd_vel/teleop contract')
    common = {'use_sim_time': limits['use_sim_time']}
    gate = {**mapping, **common, 'keyboard_device': ParameterValue(keyboard, value_type=str)}
    for key in ('teleop_max_linear_mps', 'max_angular_rps', 'cmd_timeout_s'):
        gate[key] = limits[key]
    converter = {
        **common,
        'publish_stamped_twist': True,
        'require_enable_button': True,
        'enable_button': button,
        'enable_turbo_button': -1,
        'axis_linear.x': x,
        'axis_angular.yaw': z,
        'scale_linear.x': limits['teleop_max_linear_mps'],
        'scale_angular.yaw': limits['max_angular_rps'],
    }
    nodes = [
        Node(
            package='kargo_bringup',
            executable='teleop_gate.py',
            parameters=[gate],
            on_exit=Shutdown(),
        ),
        Node(
            package='teleop_twist_joy',
            executable='teleop_node',
            parameters=[converter],
            remappings=[('joy', 'teleop_gate/filtered'), ('cmd_vel', 'teleop_gate/scaled')],
            on_exit=Shutdown(),
        ),
    ]
    if not keyboard:
        nodes.append(
            Node(
                package='joy',
                executable='joy_node',
                parameters=[{**common, 'autorepeat_rate': mapping['rate_hz']}],
                remappings=[('joy', 'teleop_gate/raw')],
                on_exit=Shutdown(),
            )
        )
    return nodes


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription(
        [
            DeclareLaunchArgument('profile'),
            DeclareLaunchArgument('keyboard_device', default_value=''),
            OpaqueFunction(function=_setup),
        ]
    )
