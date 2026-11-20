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
Profile -> xacro -> URDF against the contracts (T-006 acceptance, ADR-0010).

Joins kargo_config (profile, generator) and kargo_description (template) both ways a launch file
does: the full URDF of a validated configuration (with <ros2_control>) and the display URDF.
"""

import copy
import itertools
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_share_directory
from kargo_config import (
    ConfigError,
    description_args,
    display_args,
    ensure_valid,
    load_display_args,
    load_profile,
    load_sensor_models,
    Profile,
)
import pytest
import xacro
import yaml

CONTRACTS_DIR = Path(
    os.environ.get('KARGO_CONTRACTS_DIR', Path(__file__).resolve().parents[4] / 'contracts')
)
DESCRIPTION_DIR = Path(get_package_share_directory('kargo_description'))
XACRO_FILE = DESCRIPTION_DIR / 'urdf' / 'kargo.urdf.xacro'
WHEELS = ('front_left', 'front_right', 'rear_left', 'rear_right')
DRIVE_PLUGINS = (
    'gz_ros2_control/GazeboSimSystem',
    'mock_components/GenericSystem',
    'kargo_hardware/HoverboardUartSystem',
)


# Test fixtures standing in for real measurements and wiring (not vehicle values).
MEASURED = {
    ('mechanics', 'wheel_radius_m'): 0.0825,
    ('mechanics', 'track_width_m'): 0.5,
    ('mechanics', 'wheelbase_m'): 0.4,
    ('mechanics', 'wheel_width_m'): 0.05,
    ('mechanics', 'body_size_m'): [0.7, 0.42, 0.25],
    ('mechanics', 'body_center_x_m'): 0.0,
    ('mechanics', 'body_ground_clearance_m'): 0.05,
    ('compartment', 'mount', 'xyz'): [-0.05, 0.0, 0.12],
    ('compartment', 'size_m'): [0.4, 0.34, 0.18],
    ('sensors', 'lidar', 'mount', 'xyz'): [0.2, 0.0, 0.3],
    ('sensors', 'depth_camera', 'mount', 'xyz'): [0.32, 0.0, 0.4],
}
BENCH_READY = {
    ('sensors', 'lidar', 'driver'): 'rplidar_ros',
    ('safety', 'estop', 'sense_gpio_chip'): 'gpiochip0',
    ('safety', 'estop', 'sense_line'): 105,
    ('drive', 'firmware', 'flashed'): True,
}


def modified(profile_id, changes=None):
    profile = load_profile(profile_id)
    data = copy.deepcopy(profile.data)
    for path, value in (changes or {}).items():
        node = data
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
    return Profile(profile.id, data, profile.chain)


def to_urdf(args):
    return xacro.process_file(str(XACRO_FILE), mappings=args).toxml()


def full(profile, mode='teleop'):
    """URDF of a validated configuration: what robot.launch.py (T-019) starts controllers with."""
    return to_urdf(description_args(ensure_valid(profile, mode)))


def display(profile):
    return to_urdf(display_args(profile, load_sensor_models()))


def floats(text):
    return [float(v) for v in text.split()]


class Robot:
    """The parts of a URDF the tests look at."""

    def __init__(self, urdf):
        self.root = ET.fromstring(urdf)
        self.links = {link.get('name') for link in self.root.findall('link')}
        self.joints = {}
        for joint in self.root.findall('joint'):
            origin = joint.find('origin')
            axis = joint.find('axis')
            self.joints[joint.get('name')] = {
                'type': joint.get('type'),
                'parent': joint.find('parent').get('link'),
                'child': joint.find('child').get('link'),
                'xyz': floats(origin.get('xyz', '0 0 0')) if origin is not None else [0.0] * 3,
                'rpy': floats(origin.get('rpy', '0 0 0')) if origin is not None else [0.0] * 3,
                'axis': floats(axis.get('xyz')) if axis is not None else None,
            }
        self.parent_of = {j['child']: j['parent'] for j in self.joints.values()}

    def joint_to(self, child):
        return next(j for j in self.joints.values() if j['child'] == child)


@pytest.fixture(scope='module')
def contract():
    return yaml.safe_load((CONTRACTS_DIR / 'tf_tree.yaml').read_text(encoding='utf-8'))


@pytest.fixture(scope='module')
def sim():
    return Robot(full(modified('sim')))


def _expand(text):
    """Expand shell-style braces: wheel_{front,rear}_link -> wheel_front_link, wheel_rear_link."""
    parts = re.split(r'\{([^}]*)\}', text)
    choices = [[p] if i % 2 == 0 else p.split(',') for i, p in enumerate(parts)]
    return [''.join(combo) for combo in itertools.product(*choices)]


# ------------------------------------------------------------------------- acceptance


@pytest.mark.parametrize('build', [full, display], ids=['validated', 'display'])
def test_check_urdf_accepts_the_sim_robot(tmp_path, build):
    check_urdf = shutil.which('check_urdf')
    assert check_urdf, 'check_urdf (urdfdom) is not installed'
    urdf_file = tmp_path / 'sim.urdf'
    urdf_file.write_text(build(modified('sim')), encoding='utf-8')
    result = subprocess.run(
        [check_urdf, str(urdf_file)], capture_output=True, text=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'Successfully Parsed XML' in result.stdout
    assert 'root Link: base_footprint' in result.stdout


def test_frames_and_parents_match_the_tf_contract(sim, contract):
    expected = contract['robot_frames']
    assert sim.links == set(expected) | {'base_footprint'}
    for child, parent in expected.items():
        assert sim.parent_of[child] == parent, child
    assert not sim.links & set(contract['planned_robot_frames'])


def test_contract_frame_map_agrees_with_its_drawn_tree(contract):
    names = {
        name
        for token in re.findall(r'[a-z_{},]+', contract['tree'])
        for name in _expand(token)
        if name
    }
    for frame in (*contract['robot_frames'], *contract['planned_robot_frames']):
        assert frame in names, f'{frame} is in robot_frames but not in the drawn tree'


@pytest.mark.parametrize('plugin', DRIVE_PLUGINS)
def test_ros2_control_plugin_follows_the_profile(plugin):
    if plugin.startswith('kargo_hardware/'):  # real hardware: only a bench-ready vehicle
        profile, mode = modified('dev_proto_v0', {**MEASURED, **BENCH_READY}), 'bench'
    else:
        profile, mode = modified('sim', {('drive', 'hardware_plugin'): plugin}), 'teleop'
    assert profile.data['drive']['hardware_plugin'] == plugin
    robot = Robot(full(profile, mode))
    assert robot.root.find('ros2_control/hardware/plugin').text == plugin


def test_display_urdf_has_no_ros2_control_block():
    # Measured but not bench-ready (firmware not flashed): the safety review's case.
    for profile in (modified('sim'), modified('dev_proto_v0', MEASURED)):
        assert Robot(display(profile)).root.find('ros2_control') is None
    with pytest.raises(ConfigError):
        full(modified('dev_proto_v0', MEASURED), 'bench')


def test_model_faces_x_forward_with_left_wheels_on_plus_y(sim):
    for wheel in WHEELS:
        joint = sim.joint_to(f'wheel_{wheel}_link')
        assert joint['parent'] == 'base_link'
        x, y, z = joint['xyz']
        assert (x > 0) == wheel.startswith('front'), wheel
        assert (y > 0) == wheel.endswith('left'), wheel
        assert z == 0.0  # base_link is on the axle line
        assert joint['type'] == 'continuous'
        assert joint['axis'] == [0.0, 1.0, 0.0]  # +angle rolls forward on both sides
    lidar = sim.joint_to('lidar_link')
    camera = sim.joint_to('camera_link')
    assert lidar['xyz'][0] > 0 and camera['xyz'][0] > 0  # sensors at the front (sim mounts)


def test_base_link_sits_one_wheel_radius_above_the_floor(sim):
    radius = load_profile('sim').data['mechanics']['wheel_radius_m']
    assert sim.joint_to('base_link')['xyz'] == pytest.approx([0.0, 0.0, radius])


def test_wheel_joints_and_interfaces_come_from_the_profile(sim):
    names = load_profile('sim').data['drive']['wheel_joints']
    for wheel in WHEELS:
        assert sim.joints[names[wheel]]['child'] == f'wheel_{wheel}_link'
    hardware = sim.root.find('ros2_control')
    controlled = {j.get('name'): j for j in hardware.findall('joint')}
    assert set(controlled) == set(names.values())
    for joint in controlled.values():
        assert [c.get('name') for c in joint.findall('command_interface')] == ['velocity']
        assert [s.get('name') for s in joint.findall('state_interface')] == [
            'position',
            'velocity',
        ]


def test_optical_frames_follow_the_camera_convention(sim):
    for stream in ('depth', 'color', 'imu'):
        joint = sim.joint_to(f'camera_{stream}_optical_frame')
        assert joint['rpy'] == pytest.approx([-1.5707963, 0.0, -1.5707963])


# -------------------------------------------------------------------------- modularity


def test_changing_a_profile_dimension_changes_the_urdf():
    changes = {('mechanics', 'wheel_radius_m'): 0.1, ('mechanics', 'track_width_m'): 0.6}
    robot = Robot(display(modified('sim', changes)))
    assert robot.joint_to('base_link')['xyz'][2] == pytest.approx(0.1)
    assert robot.joint_to('wheel_front_left_link')['xyz'][1] == pytest.approx(0.3)
    tyre = robot.root.find("link[@name='wheel_front_left_link']/visual[@name='tyre']")
    assert float(tyre.find('geometry/cylinder').get('radius')) == pytest.approx(0.1)


def test_a_disabled_sensor_has_no_frames():
    robot = Robot(display(modified('sim', {('sensors', 'lidar', 'enabled'): False})))
    assert 'lidar_link' not in robot.links
    assert 'camera_link' in robot.links


def test_dev_proto_v0_is_rejected_until_measured():
    with pytest.raises(ConfigError) as caught:
        load_display_args('dev_proto_v0')
    message = str(caught.value)
    for field in ('mechanics.wheel_radius_m', 'mechanics.body_size_m[0]', 'compartment.size_m[0]'):
        assert field in message and 'TBD' in message


def test_every_xacro_argument_is_generated_and_used():
    used = set()
    for path in (DESCRIPTION_DIR / 'urdf').glob('*.xacro'):
        used |= set(re.findall(r'\$\(arg (\w+)\)', path.read_text(encoding='utf-8')))
    # sim enables every sensor; the validated path adds the ros2_control block.
    generated = set(description_args(ensure_valid(modified('sim'), 'teleop')))
    assert used == generated


def test_rviz_config_uses_the_contract_frame_and_topic():
    rviz = yaml.safe_load((DESCRIPTION_DIR / 'rviz' / 'kargo.rviz').read_text(encoding='utf-8'))
    manager = rviz['Visualization Manager']
    assert manager['Global Options']['Fixed Frame'] == 'base_footprint'
    model = next(d for d in manager['Displays'] if d['Class'].endswith('RobotModel'))
    assert model['Description Topic']['Value'] == '/robot_description'
    # View-only: no tool that publishes (goal, initial pose, clicked point).
    tools = {tool['Class'] for tool in manager['Tools']}
    assert not tools & {
        'rviz_default_plugins/SetGoal',
        'rviz_default_plugins/SetInitialPose',
        'rviz_default_plugins/PublishPoint',
    }
