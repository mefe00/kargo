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
Launch the KARGO real-hardware sensors from a vehicle profile (T-016, ADR-0011).

    ros2 launch kargo_bringup sensors.launch.py profile:=dev_proto_v0

Reads all ports, profiles, frames and QoS presets from the vehicle profile via kargo_config
(no hardcoded paths or magic numbers) and remaps driver outputs onto the contracts/topics.yaml
interface:
  - sensors_container (rclcpp_components, intra-process zero-copy):
      * realsense2_camera::RealSenseNodeFactory (publish_tf=false) ->
          /sensors/depth/{image,camera_info}, /sensors/color/{image,camera_info},
          /realsense2_camera/imu (node-private optical IMU)
      * kargo_drivers::ImuOpticalToRep103 -> /sensors/imu/data (imu_link, REP-103)
  - rplidar_node (isolated process for fault isolation — ADR-0011):
      * rplidar_ros/rplidar_composition -> /sensors/lidar/scan

For simulated profiles (e.g. `sim`), sensor data comes from Gazebo and no hardware nodes are
started. Draft profiles are refused.
"""

from __future__ import annotations

from pathlib import Path

from kargo_config import (
    ConfigError,
    depth_camera_params,
    imu_adapter_params,
    lidar_params,
    load_profile,
)
from launch import Action, LaunchContext, LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import ComposableNodeContainer, Node
from launch_ros.descriptions import ComposableNode

LIDAR_EXECUTABLES = {
    'rplidar_ros': ('rplidar_ros', 'rplidar_composition'),
}

CAMERA_NODE_NAME = 'realsense2_camera'
RAW_IMU_TOPIC = f'/{CAMERA_NODE_NAME}/imu'

CAMERA_REMAPPINGS: tuple[tuple[str, str], ...] = (
    ('~/depth/image_rect_raw', '/sensors/depth/image'),
    ('~/depth/camera_info', '/sensors/depth/camera_info'),
    ('~/color/image_raw', '/sensors/color/image'),
    ('~/color/camera_info', '/sensors/color/camera_info'),
)

LIDAR_REMAPPINGS: tuple[tuple[str, str], ...] = (('scan', '/sensors/lidar/scan'),)

IMU_ADAPTER_REMAPPINGS: tuple[tuple[str, str], ...] = (
    ('~/input', RAW_IMU_TOPIC),
    ('~/output', '/sensors/imu/data'),
)


def sensor_actions(
    profile_id: str,
    *,
    enable_lidar: bool = True,
    enable_depth_camera: bool = True,
    config_dir: Path | str | None = None,
) -> list[Action]:
    """Build the sensor launch actions required by `profile_id` (pure, hardware-free)."""
    profile = load_profile(profile_id, config_dir)
    if profile.status == 'draft':
        raise ConfigError(f"profile '{profile.id}' is draft and cannot be launched")

    data = profile.data
    actions: list[Action] = []
    camera_components: list[ComposableNode] = []
    intra = [{'use_intra_process_comms': True}]

    if enable_depth_camera:
        c_params = depth_camera_params(data)
        if c_params is not None:
            if c_params.get('publish_tf') is not False:
                raise ConfigError(
                    'sensors.depth_camera.publish_tf must be false (URDF owns TF, tf_tree.yaml)'
                )
            remaps = [
                pair
                for pair in CAMERA_REMAPPINGS
                if c_params['enable_color'] or not pair[0].startswith('~/color/')
            ]
            camera_components.append(
                ComposableNode(
                    package='realsense2_camera',
                    plugin='realsense2_camera::RealSenseNodeFactory',
                    name=CAMERA_NODE_NAME,
                    namespace='',
                    parameters=[c_params],
                    remappings=remaps,
                    extra_arguments=intra,
                )
            )
            imu_p = imu_adapter_params(data)
            if imu_p is not None:
                camera_components.append(
                    ComposableNode(
                        package='kargo_drivers',
                        plugin='kargo_drivers::ImuOpticalToRep103',
                        name='imu_optical_to_rep103',
                        namespace='',
                        parameters=[imu_p],
                        remappings=list(IMU_ADAPTER_REMAPPINGS),
                        extra_arguments=intra,
                    )
                )

    if camera_components:
        actions.append(
            ComposableNodeContainer(
                name='sensors_container',
                namespace='',
                package='rclcpp_components',
                executable='component_container_mt',
                composable_node_descriptions=camera_components,
                output='screen',
            )
        )

    if enable_lidar:
        l_params = lidar_params(data)
        if l_params is not None:
            driver = str(data['sensors']['lidar']['driver'])
            if driver not in LIDAR_EXECUTABLES:
                raise ConfigError(
                    f'sensors.launch.py has no executable mapping for lidar driver {driver!r}'
                )
            pkg, exe = LIDAR_EXECUTABLES[driver]
            actions.append(
                Node(
                    package=pkg,
                    executable=exe,
                    name='rplidar_node',
                    namespace='',
                    parameters=[l_params],
                    remappings=list(LIDAR_REMAPPINGS),
                    output='screen',
                )
            )

    return actions


def _launch_setup(context: LaunchContext) -> list[Action]:
    profile_id = LaunchConfiguration('profile').perform(context)
    enable_lidar = LaunchConfiguration('lidar').perform(context).lower() in ('true', '1')
    enable_cam = LaunchConfiguration('depth_camera').perform(context).lower() in ('true', '1')
    return sensor_actions(profile_id, enable_lidar=enable_lidar, enable_depth_camera=enable_cam)


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription(
        [
            DeclareLaunchArgument(
                'profile',
                description='Vehicle profile id (kargo_config/profiles), e.g. dev_proto_v0',
            ),
            DeclareLaunchArgument(
                'lidar',
                default_value='true',
                choices=['true', 'false'],
                description='Start the profile lidar driver when enabled in the profile',
            ),
            DeclareLaunchArgument(
                'depth_camera',
                default_value='true',
                choices=['true', 'false'],
                description='Start the profile depth camera + IMU adapter when enabled',
            ),
            OpaqueFunction(function=_launch_setup),
        ]
    )
