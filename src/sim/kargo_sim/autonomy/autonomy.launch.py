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

"""Run a campus mission only in the dedicated Gazebo test domain."""

import os
from pathlib import Path
import shutil
import sys

from ament_index_python.packages import get_package_share_path
from kargo_config import load_site, load_validated, motion_arbiter_params
from kargo_config.params import health_monitor_params
from launch import LaunchDescription
from launch.actions import ExecuteProcess, IncludeLaunchDescription, Shutdown, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
import yaml


def polygon(x: float, y: float, extension: float = 0.0) -> str:
    return str([[x + extension, y], [x + extension, -y], [-x, -y], [-x, y]])


def configure(root: Path, run: Path, data: dict) -> Path:
    nav = yaml.safe_load((root / 'config/nav2.yaml').read_text())
    size = data['mechanics']
    x = size['body_size_m'][0] / 2
    y = max(size['body_size_m'][1], size['track_width_m'] + size['wheel_width_m']) / 2
    for scope in ('local_costmap', 'global_costmap'):
        local = scope == 'local_costmap'
        params = {
            'global_frame': 'odom' if local else 'map',
            'robot_base_frame': 'base_footprint',
            'resolution': 0.05,
            'use_sim_time': True,
            'footprint': polygon(x, y),
            'update_frequency': 8.0 if local else 2.0,
            'publish_frequency': 1.0,
            'transform_tolerance': 0.5,
            'plugins': ['obstacles', 'inflation']
            if local
            else ['static', 'obstacles', 'inflation'],
            'static': {
                'plugin': 'nav2_costmap_2d::StaticLayer',
                'map_subscribe_transient_local': True,
            },
            'obstacles': {
                'plugin': 'nav2_costmap_2d::ObstacleLayer',
                'observation_sources': 'scan',
                'scan': {
                    'topic': '/sensors/lidar/scan',
                    'data_type': 'LaserScan',
                    'clearing': True,
                    'marking': True,
                    'obstacle_max_range': 5.0,
                    'raytrace_max_range': 6.0,
                    'inf_is_valid': True,
                },
            },
            'inflation': {
                'plugin': 'nav2_costmap_2d::InflationLayer',
                'inflation_radius': 0.65,
                'cost_scaling_factor': 3.0,
            },
        }
        if local:
            params.update(rolling_window=True, width=5, height=5)
            params['plugins'].insert(1, 'depth')
            params['depth'] = {
                'plugin': 'nav2_costmap_2d::VoxelLayer',
                'observation_sources': 'cloud',
                'origin_z': 0.0,
                'z_resolution': 0.1,
                'z_voxels': 16,
                'mark_threshold': 0,
                'cloud': {
                    'topic': '/sensors/depth/points',
                    'data_type': 'PointCloud2',
                    'min_obstacle_height': 0.10,
                    'max_obstacle_height': 1.5,
                    'marking': True,
                    'clearing': True,
                    'obstacle_max_range': 2.0,
                    'raytrace_max_range': 2.4,
                },
            }
        nav[scope] = {scope: {'ros__parameters': params}}
    limits = data['limits']
    v, w = limits['max_linear_mps'], limits['max_angular_rps']
    a, b = limits['max_linear_accel_mps2'], limits['max_angular_accel_rps2']
    nav['velocity_smoother']['ros__parameters'].update(
        max_velocity=[v, 0.0, w],
        min_velocity=[0.0, 0.0, -w],
        max_accel=[a, 0.0, b],
        max_decel=[-limits['max_linear_decel_mps2'], 0.0, -b],
    )
    collision = nav['collision_monitor']['ros__parameters']
    collision['Stop']['points'] = polygon(x + 0.05, y + 0.06, 0.42)
    collision['Slow']['points'] = polygon(x + 0.1, y + 0.12, 0.85)
    nav['bt_navigator']['ros__parameters']['default_nav_to_pose_bt_xml'] = str(
        root / 'config/campus_bt.xml'
    )
    path = run / 'params.yaml'
    path.write_text(yaml.safe_dump(nav))
    return path


def generate_launch_description() -> LaunchDescription:
    if (
        os.getenv('ROS_DOMAIN_ID') != '89'
        or os.getenv('KARGO_SIM_AUTONOMY') != '1'
        or not os.getenv('GZ_PARTITION', '').startswith('kargo_autonomy_')
    ):
        raise RuntimeError('Use tools/sim_autonomy.sh in a dedicated simulation domain')
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    from campus_map import copy_map, reference

    run = Path(os.environ['KARGO_RUN_DIR'])
    root = here.parent
    site = load_site('sim_campus')
    dest = run / 'sites/sim_campus'
    dest.mkdir(parents=True)
    shutil.copyfile(site.path, dest / 'site.yaml')
    maps = dest / 'maps'
    if os.getenv('KARGO_SIM_MAP'):
        copy_map(Path(os.environ['KARGO_SIM_MAP']), maps)
    else:
        reference(root / 'worlds/sim_campus.sdf', maps)
    data = load_validated('sim', 'teleop', 'sim_campus').profile.data
    nav_path = configure(root, run, data)
    clock = {'use_sim_time': True}
    drive = [('/platform/cmd_vel', '/sim_autonomy/drive')]
    button = [('/safety/estop_hw', '/sim_autonomy/estop_hw')]
    motors = [('/platform/motor_states', '/sim_autonomy/motor_states')]
    campus = get_package_share_path('kargo_sim') / 'launch/campus.launch.py'
    nodes = [
        IncludeLaunchDescription(PythonLaunchDescriptionSource(str(campus))),
        Node(
            package='robot_localization',
            executable='ekf_node',
            name='ekf_local',
            parameters=[str(root / 'config/ekf_local.yaml'), clock],
            remappings=[('odometry/filtered', '/estimation/odom/local')],
        ),
        Node(
            package='kargo_safety',
            executable='health_monitor_node',
            parameters=[health_monitor_params(data)],
            remappings=drive + button + motors,
        ),
        Node(
            package='kargo_safety',
            executable='motion_arbiter_node',
            name='motion_arbiter',
            parameters=[motion_arbiter_params(data, site.data)],
            remappings=drive,
        ),
        Node(
            package='kargo_safety',
            executable='system_state_node',
            name='system_state',
            parameters=[clock],
            remappings=button,
        ),
        Node(
            package='kargo_navigation',
            executable='station_navigator.py',
            parameters=[clock, {'site': 'sim_campus', 'config_dir': str(run)}],
        ),
        Node(
            package='slam_toolbox',
            executable='async_slam_toolbox_node',
            name='slam_toolbox',
            parameters=[
                str(
                    get_package_share_path('slam_toolbox')
                    / 'config/mapper_params_online_async.yaml'
                ),
                clock,
                {
                    'transform_publish_period': 0.0,
                    'scan_topic': '/sensors/lidar/scan',
                    'map_update_interval': 1.0,
                    'min_laser_range': 0.15,
                    'max_laser_range': 12.0,
                    'minimum_time_interval': 0.15,
                    'minimum_travel_distance': 0.2,
                    'enable_interactive_mode': False,
                    'use_map_saver': False,
                },
            ],
            remappings=[
                ('/map', '/sim_autonomy/observed_map'),
                ('/map_metadata', '/sim_autonomy/metadata'),
            ],
        ),
    ]
    packages = {
        'map_server': 'nav2_map_server',
        'amcl': 'nav2_amcl',
        'planner_server': 'nav2_planner',
        'controller_server': 'nav2_controller',
        'velocity_smoother': 'nav2_velocity_smoother',
        'collision_monitor': 'nav2_collision_monitor',
        'bt_navigator': 'nav2_bt_navigator',
    }
    remaps = {
        'controller_server': [('cmd_vel', '/sim_autonomy/raw')],
        'velocity_smoother': [
            ('cmd_vel', '/sim_autonomy/raw'),
            ('cmd_vel_smoothed', '/sim_autonomy/smoothed'),
        ],
    }
    if os.getenv('KARGO_SIM_VISION') == '1':
        interpreter = sys.executable
        if os.getenv('KARGO_SIM_DEEP') == '1':
            interpreter = str(Path.home() / '.local/share/kargo/ml/bin/python')
        nodes.append(
            ExecuteProcess(
                cmd=[interpreter, '-u', str(here / 'zone.py')], output='screen', on_exit=Shutdown()
            )
        )
    for name, pkg in packages.items():
        parameters = [str(nav_path), clock]
        if name == 'controller_server' and os.getenv('KARGO_SIM_VISION') == '1':
            parameters.append({'speed_limit_topic': '/sim_zone/limit'})
        if name == 'map_server':
            parameters.append({'yaml_filename': str(maps / 'main.yaml')})
        nodes.append(
            Node(
                package=pkg,
                executable=name,
                name=name,
                parameters=parameters,
                remappings=remaps.get(name, []),
            )
        )
    nodes.append(
        TimerAction(
            period=4.0,
            actions=[
                Node(
                    package='nav2_lifecycle_manager',
                    executable='lifecycle_manager',
                    name='campus_manager',
                    parameters=[clock, {'node_names': list(packages), 'autostart': True}],
                )
            ],
        )
    )
    nodes.append(
        ExecuteProcess(
            cmd=[sys.executable, '-u', str(here / 'mission.py')],
            output='screen',
            on_exit=Shutdown(),
        )
    )
    return LaunchDescription(nodes)
