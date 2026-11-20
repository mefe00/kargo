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
Show the KARGO robot model built from a vehicle profile (T-006, ADR-0010).

    ros2 launch kargo_bringup display.launch.py profile:=sim foxglove:=true

Starts robot_state_publisher with the URDF generated from the profile, plus a joint state
source chosen with `joints`:
  spin (default)  wheel_spin_demo turns every wheel slowly forward (rotation and sign check)
  zero            joint_state_publisher holds every joint at 0
  external        nothing; another node publishes /joint_states (e.g. `ros2 topic pub`)
foxglove:=true adds foxglove_bridge (read-only, 127.0.0.1:8766: kargo_config/params/
foxglove_bridge.yaml); the laptop connects through an SSH tunnel (docs/09 section 2).
rviz:=true adds RViz with kargo_description/rviz/kargo.rviz (needs a desktop; the Jetson has none).

Display only, never next to the vehicle stack (contracts/tf_tree.yaml: one publisher per
transform). Before starting anything it refuses when a controller_manager, robot_state_publisher
or /joint_states publisher is already running, or when the bridge port is taken. The URDF has no
<ros2_control> block, so it cannot load drive hardware (kargo_config.display_args). No
simulator, system clock. A profile with TBD geometry is rejected with the field list.
"""

from __future__ import annotations

from pathlib import Path
import socket
import time

from ament_index_python.packages import get_package_share_directory
from kargo_config import load_display_args
from launch import LaunchContext, LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
import rclpy
from rclpy.signals import SignalHandlerOptions
import xacro
import yaml

JOINT_SOURCES = ('spin', 'zero', 'external')
WHEEL_ARGS = ('joint_front_left', 'joint_front_right', 'joint_rear_left', 'joint_rear_right')
# Measured on the Jetson (2026-11-20, localhost discovery): a running display was seen after
# 0.23-3.03 s (the slow case waits for the 3 s DDS announcement); 5 s leaves margin. Something
# found earlier ends the wait.
DISCOVERY_WAIT_S = 5.0


def _share(package: str) -> Path:
    return Path(get_package_share_directory(package))


def robot_description(profile_id: str) -> tuple[str, dict[str, str]]:
    """Return the display URDF of the profile and the xacro arguments it was built from."""
    args = load_display_args(profile_id)  # ConfigError lists every TBD/missing field
    xacro_file = _share('kargo_description') / 'urdf' / 'kargo.urdf.xacro'
    return xacro.process_file(str(xacro_file), mappings=args).toxml(), args


def running_conflicts(wait_s: float = DISCOVERY_WAIT_S, ignore: tuple[str, ...] = ()) -> list[str]:
    """
    Return what of the vehicle stack is already on the ROS graph (empty = safe to display).

    `ignore` lists topics whose publishers are expected (joints:=external brings its own
    /joint_states); they neither count as a conflict nor end the wait early.

    A second robot_state_publisher would overwrite the vehicle's /tf_static with this profile's
    sensor poses (costmaps would see the lidar in the wrong place). Launch-time preflight only,
    never on a control path.
    """
    context = rclpy.Context()
    # args=[]: the launch command line (profile:=sim) is not a ROS remap; no signal handlers so
    # Ctrl-C stays with launch.
    rclpy.init(args=[], context=context, signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node('display_preflight', context=context, enable_rosout=False)
    try:
        deadline = time.monotonic() + wait_s
        while True:
            found = []
            names = {name for name, _ in node.get_node_names_and_namespaces()}
            if 'controller_manager' in names:
                found.append('controller_manager')
            for topic in ('/robot_description', '/joint_states'):
                if topic not in ignore and node.count_publishers(topic):
                    found.append(f'a {topic} publisher')
            if found or time.monotonic() >= deadline:
                return found
            time.sleep(0.1)  # graph discovery runs in the background
    finally:
        node.destroy_node()
        rclpy.shutdown(context=context)


def _bridge_endpoint(params_file: Path) -> tuple[str, int]:
    params = yaml.safe_load(params_file.read_text(encoding='utf-8'))['/**']['ros__parameters']
    return str(params['address']), int(params['port'])


def _port_in_use(address: str, port: int) -> bool:
    try:
        with socket.create_connection((address, port), timeout=0.3):
            return True
    except OSError:
        return False


def _nodes(context: LaunchContext) -> list[Node]:
    profile_id = LaunchConfiguration('profile').perform(context)
    joints = LaunchConfiguration('joints').perform(context)
    foxglove = LaunchConfiguration('foxglove').perform(context).lower() in ('true', '1')
    rviz = LaunchConfiguration('rviz').perform(context).lower() in ('true', '1')
    urdf, args = robot_description(profile_id)

    # joints:=external: the user brings their own /joint_states publisher.
    conflicts = running_conflicts(ignore=('/joint_states',) if joints == 'external' else ())
    if conflicts:
        raise RuntimeError(
            'display.launch.py refused: already running: '
            + ', '.join(conflicts)
            + '. Stop the vehicle stack (robot.launch.py / another display) first; display is '
            'not allowed next to it (contracts/tf_tree.yaml: one publisher per transform).'
        )
    bridge_params = _share('kargo_config') / 'params' / 'foxglove_bridge.yaml'
    if foxglove:
        address, port = _bridge_endpoint(bridge_params)
        if _port_in_use(address, port):
            raise RuntimeError(
                f'display.launch.py refused: {address}:{port} is already in use (another '
                f'foxglove_bridge? `ss -ltnp | grep {port}`). Stop it, or run with '
                'foxglove:=false and keep using the running bridge.'
            )

    clock = {'use_sim_time': False}  # no simulator here, even for the sim profile
    nodes = [
        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            parameters=[{'robot_description': ParameterValue(urdf, value_type=str), **clock}],
            output='screen',
        )
    ]
    if joints == 'spin':
        nodes.append(
            Node(
                package='kargo_description',
                executable='wheel_spin_demo',
                parameters=[
                    {
                        'joints': [args[name] for name in WHEEL_ARGS],
                        'rate_rad_s': ParameterValue(
                            LaunchConfiguration('spin_rate'), value_type=float
                        ),
                        **clock,
                    }
                ],
                output='screen',
            )
        )
    elif joints == 'zero':
        nodes.append(
            Node(
                package='joint_state_publisher',
                executable='joint_state_publisher',
                parameters=[clock],
                output='screen',
            )
        )
    if foxglove:
        nodes.append(
            Node(
                package='foxglove_bridge',
                executable='foxglove_bridge',
                parameters=[str(bridge_params), clock],
                output='screen',
            )
        )
    if rviz:
        nodes.append(
            Node(
                package='rviz2',
                executable='rviz2',
                arguments=['-d', str(_share('kargo_description') / 'rviz' / 'kargo.rviz')],
                output='screen',
            )
        )
    return nodes


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription(
        [
            DeclareLaunchArgument(
                'profile', description='Vehicle profile id (kargo_config/profiles), e.g. sim'
            ),
            DeclareLaunchArgument(
                'joints',
                default_value='spin',
                choices=list(JOINT_SOURCES),
                description='Joint state source: spin | zero | external',
            ),
            DeclareLaunchArgument(
                'spin_rate', default_value='0.5', description='wheel_spin_demo speed [rad/s]'
            ),
            DeclareLaunchArgument(
                'foxglove',
                default_value='false',
                choices=['true', 'false'],
                description='Start foxglove_bridge (read-only, localhost; ADR-0009)',
            ),
            DeclareLaunchArgument(
                'rviz',
                default_value='false',
                choices=['true', 'false'],
                description='Start RViz (needs a desktop)',
            ),
            OpaqueFunction(function=_nodes),
        ]
    )
