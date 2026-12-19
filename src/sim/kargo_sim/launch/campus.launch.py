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

"""Headless sim-only campus. Instantiate the validated drivetrain and sensor geometry."""

from copy import deepcopy
import os
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_share_path
from kargo_config import controllers_params, load_validated
from kargo_config.description import description_args
from launch import LaunchDescription
from launch.actions import ExecuteProcess, Shutdown
from launch_ros.actions import Node
import xacro
import yaml


def add_inertia(link: ET.Element, mass: float, xyz: str, inertia: tuple) -> None:
    inertial = ET.SubElement(link, 'inertial')
    ET.SubElement(inertial, 'origin', xyz=xyz)
    ET.SubElement(inertial, 'mass', value=str(mass))
    x, y, z = map(str, inertia)
    ET.SubElement(inertial, 'inertia', ixx=x, iyy=y, izz=z, ixy='0', ixz='0', iyz='0')
    collision = deepcopy(link.find('visual'))
    collision.tag = 'collision'
    for child in list(collision):
        if child.tag not in ('origin', 'geometry'):
            collision.remove(child)
    link.append(collision)


def model(controller_file: Path, render: bool = True) -> str:
    cfg = load_validated('sim', 'teleop')
    data = cfg.profile.data
    args = description_args(cfg)
    if (
        args['hardware_plugin'] != 'gz_ros2_control/GazeboSimSystem'
        or not data['clock']['use_sim_time']
    ):
        raise ValueError('Only Gazebo simulation profiles are allowed')
    path = get_package_share_path('kargo_description') / 'urdf/kargo.urdf.xacro'
    robot = ET.fromstring(xacro.process_file(str(path), mappings=args).toxml())
    controller_file.write_text(yaml.safe_dump(controllers_params(data)))
    # ASSUMPTION(T-020): nominal wheel mass is 3% of total mass per wheel.
    mass = data['mechanics']['mass_kg']
    wheel = 0.03 * mass
    body = mass - 4 * wheel
    x, y, z = map(float, args['body_size'].split())
    add_inertia(
        robot.find("link[@name='base_link']"),
        body,
        args['body_xyz'],
        tuple(body * v / 12 for v in (y * y + z * z, x * x + z * z, x * x + y * y)),
    )
    r, w = float(args['wheel_radius']), float(args['wheel_width'])
    radial = wheel * (3 * r * r + w * w) / 12
    for joint in data['drive']['wheel_joints'].values():
        child = robot.find(f"joint[@name='{joint}']/child").attrib['link']
        add_inertia(
            robot.find(f"link[@name='{child}']"),
            wheel,
            '0 0 0',
            (radial, wheel * r * r / 2, radial),
        )
    plugin = ET.SubElement(
        ET.SubElement(robot, 'gazebo'),
        'plugin',
        filename='libgz_ros2_control-system.so',
        name='gz_ros2_control::GazeboSimROS2ControlPlugin',
    )
    ET.SubElement(plugin, 'parameters').text = str(controller_file)
    ros = ET.SubElement(plugin, 'ros')
    target = (
        '/test_t021/drive' if os.environ.get('KARGO_SIM_SMOKE') == '1' else '/platform/cmd_vel'
    )
    if os.environ.get('KARGO_SIM_AUTONOMY') == '1':
        target = '/sim_autonomy/drive'
    for rule in (
        f'/diff_drive_controller/cmd_vel:={target}',
        '/diff_drive_controller/odom:=/platform/odom/wheel',
    ):
        ET.SubElement(ros, 'remapping').text = rule

    def sensor(kind: str, name: str, link: str, hz: float) -> ET.Element:
        elem = ET.SubElement(
            ET.SubElement(robot, 'gazebo', reference=link), 'sensor', name=name, type=kind
        )
        ET.SubElement(elem, 'topic').text = '/kargo/' + name
        ET.SubElement(elem, 'gz_frame_id').text = link
        ET.SubElement(elem, 'update_rate').text = str(hz)
        ET.SubElement(elem, 'always_on').text = 'true'
        return elem

    sensor('imu', 'imu', args['imu_frame'], 200)
    if render:
        lidar = data['sensors']['lidar']
        scan = sensor('gpu_lidar', 'lidar', args['lidar_frame'], lidar['scan_hz'])
        scan.append(
            ET.fromstring(f"""<lidar>
          <scan><horizontal><samples>720</samples><resolution>1</resolution>
          <min_angle>-3.14159</min_angle><max_angle>3.14159</max_angle></horizontal></scan>
          <range><min>{lidar['range_m']['min']}</min><max>{lidar['range_m']['max']}</max>
          <resolution>0.01</resolution></range></lidar>""")
        )
        for channel, kind in [('color', 'camera'), ('depth', 'depth_camera')]:
            cfg_cam = data['sensors']['depth_camera'][channel]
            cam = sensor(kind, channel, 'camera_link', cfg_cam['fps'])
            cam.append(
                ET.fromstring(f"""<camera><horizontal_fov>1.4</horizontal_fov>
              <camera_info_topic>/kargo/{channel}_info</camera_info_topic>
              <image><width>{cfg_cam['width']}</width><height>{cfg_cam['height']}</height>
              <format>R8G8B8</format></image><clip><near>0.1</near><far>10</far></clip></camera>""")
            )
    return ET.tostring(robot, encoding='unicode')


def generate_launch_description() -> LaunchDescription:
    root = get_package_share_path('kargo_sim')
    tmp = tempfile.TemporaryDirectory(prefix='kargo_sim_')
    folder = Path(tmp.name)
    xml = model(folder / 'controllers.yaml')
    urdf = folder / 'kargo.urdf'
    urdf.write_text(xml)
    world = root / 'worlds/sim_campus.sdf'
    if os.getenv('KARGO_SIM_AUTONOMY') == '1' and os.getenv('KARGO_SIM_VISION') == '1':
        scene = ET.parse(world)
        scene.find('./world').append(
            ET.fromstring("""
        <model name="paint"><static>true</static><pose>4 1 0.002 0 0 0</pose>
        <link name="stripe"><visual name="zone">
        <geometry><box><size>1.5 1.6 0.002</size></box></geometry>
        <material><ambient>1 0 0 1</ambient><diffuse>1 0 0 1</diffuse>
        <emissive>0.6 0 0 1</emissive></material></visual></link></model>""")
        )
        if os.getenv('KARGO_SIM_SHIFT') == '1':
            scene.find("./world/model[@name='paint']/pose").text = '5.5 1.15 0.002 0 0 0'
        if os.getenv('KARGO_SIM_SHIFT') == 'test':
            scene.find("./world/model[@name='paint']/pose").text = '7 1.05 0.002 0 0 0'
        if os.getenv('KARGO_SIM_SHIFT') == 'clear':
            scene.find('./world').remove(scene.find("./world/model[@name='paint']"))
        world = folder / 'vision.sdf'
        scene.write(world)
    gz = ExecuteProcess(
        cmd=['gz', 'sim', '-s', '-r', '--headless-rendering', str(world)],
        output='screen',
        on_exit=Shutdown(),
    )
    # Hold the controller YAML until the server exits.
    gz.kargo_directory = tmp
    nodes = [
        gz,
        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            parameters=[{'robot_description': xml, 'use_sim_time': True}],
        ),
        Node(
            package='ros_gz_bridge',
            executable='parameter_bridge',
            parameters=[{'config_file': str(root / 'config/bridge.yaml')}],
        ),
        Node(package='kargo_sim', executable='camera.py', parameters=[{'use_sim_time': True}]),
        Node(
            package='ros_gz_sim',
            executable='create',
            arguments=['-world', 'sim_campus', '-file', str(urdf), '-name', 'kargo', '-z', '0.01'],
        ),
        Node(
            package='controller_manager',
            executable='spawner',
            arguments=[
                'joint_state_broadcaster',
                'diff_drive_controller',
                '--controller-manager-timeout',
                '40',
                '--param-file',
                str(folder / 'controllers.yaml'),
            ],
        ),
    ]
    return LaunchDescription(nodes)
