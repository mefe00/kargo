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

"""Profile -> xacro arguments (kargo_config.description, ADR-0010); URDF tests: kargo_bringup."""

import math

from kargo_config import (
    check_description,
    ConfigError,
    description_args,
    display_args,
    ensure_valid,
    geometry_args,
    load_display_args,
    load_sensor_models,
    TBD,
    tbd_checklist,
    validate_profile,
)
from kargo_config.description import compose, imu_pose, Pose
from kargo_config.modes import ROBOT_DESCRIPTION
from profile_helpers import (
    CONTRACTS_DIR,
    dev_proto_for_bench,
    error_paths,
    load,
    modified,
    PACKAGE_DIR,
    REMOVE,
)
import pytest
import yaml

MODELS = load_sensor_models(PACKAGE_DIR)
DESCRIPTION_FIELDS = sorted({path for need in ROBOT_DESCRIPTION for path in need.paths})


def floats(text):
    return [float(v) for v in text.split()]


# The Q-07 measurements (test fixtures, not real values): geometry only, nothing else filled.
MEASURED = {
    'mechanics.wheel_radius_m': 0.0825,
    'mechanics.track_width_m': 0.5,
    'mechanics.wheelbase_m': 0.4,
    'mechanics.wheel_width_m': 0.05,
    'mechanics.body_size_m': [0.7, 0.42, 0.25],
    'mechanics.body_center_x_m': 0.0,
    'mechanics.body_ground_clearance_m': 0.05,
    'compartment.mount.xyz': [-0.05, 0.0, 0.12],
    'compartment.size_m': [0.4, 0.34, 0.18],
    'sensors.lidar.mount.xyz': [0.2, 0.0, 0.3],
    'sensors.depth_camera.mount.xyz': [0.32, 0.0, 0.4],
}


def args_of(profile):
    return geometry_args(profile.data, MODELS)


# ------------------------------------------------------------------------------ geometry


def test_compose_with_identity_is_a_no_op():
    pose = Pose((0.1, -0.2, 0.3), (0.1, 0.2, 0.3))
    identity = Pose((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    for result in (compose(pose, identity), compose(identity, pose)):
        assert result.xyz == pytest.approx(pose.xyz)
        assert result.rpy == pytest.approx(pose.rpy)


def test_compose_applies_the_parent_rotation_to_the_child_offset():
    # Parent turned 90 degrees left (yaw): a child 1 m ahead of it is 1 m to the left (+y).
    turned_left = Pose((1.0, 0.0, 0.0), (0.0, 0.0, math.pi / 2))
    result = compose(turned_left, Pose((1.0, 0.0, 0.0), (0.0, 0.0, 0.0)))
    assert result.xyz == pytest.approx((1.0, 1.0, 0.0))
    assert result.rpy == pytest.approx((0.0, 0.0, math.pi / 2))
    # Pitched down by 0.26 rad (the D435i mount): a point ahead drops below the camera.
    pitched = compose(Pose((0.0, 0.0, 0.0), (0.0, 0.26, 0.0)), Pose((1.0, 0.0, 0.0), (0, 0, 0)))
    assert pitched.xyz == pytest.approx((math.cos(0.26), 0.0, -math.sin(0.26)))


def test_compose_adds_rotations_about_the_same_axis():
    result = compose(Pose((0, 0, 0), (0.0, 0.0, 0.4)), Pose((0, 0, 0), (0.0, 0.0, 0.5)))
    assert result.rpy == pytest.approx((0.0, 0.0, 0.9))


# ----------------------------------------------------------------------------- generator


def test_sim_arguments_follow_the_profile():
    args = args_of(load('sim'))
    assert args['base_height'] == args['wheel_radius'] == '0.0825'  # base_link on the axle line
    assert (args['wheel_x'], args['wheel_y']) == ('0.2', '0.25')  # half wheelbase, half track
    # Body box: bottom 0.05 m above the floor, 0.25 m tall, the floor 0.0825 m below base_link.
    assert floats(args['body_xyz']) == pytest.approx([0.0, 0.0, 0.05 + 0.125 - 0.0825])
    assert args['ros2_control'] == 'false' and 'hardware_plugin' not in args  # geometry only
    assert args['joint_front_left'] == 'wheel_front_left_joint'
    assert args['lidar_frame'] == 'lidar_link' and args['camera_prefix'] == 'camera'
    assert all(isinstance(value, str) for value in args.values())  # xacro mappings


def test_imu_inside_the_camera_moves_with_the_camera_mount():
    sim = load('sim')  # gazebo_imu: the twin of the D435i IMU
    camera = sim.data['sensors']['depth_camera']['mount']
    expected = compose(
        Pose(tuple(camera['xyz']), tuple(camera['rpy'])),
        Pose((-0.01174, -0.00552, 0.0051), (0.0, 0.0, 0.0)),
    )
    args = args_of(sim)
    assert floats(args['imu_xyz']) == pytest.approx(expected.xyz, abs=1e-8)
    assert floats(args['imu_rpy']) == pytest.approx(camera['rpy'])
    moved = modified(sim, {'sensors.depth_camera.mount.xyz': [0.1, 0.0, 0.5]})
    assert floats(args_of(moved)['imu_xyz'])[2] != pytest.approx(expected.xyz[2])


def test_imu_on_its_own_board_takes_its_mount():
    board = {'xyz': [0.0, 0.05, 0.1], 'rpy': [0.0, 0.0, math.pi]}
    ecu = modified(load('sim'), {'sensors.imu.source': 'ecu', 'sensors.imu.mount': board})
    pose = imu_pose(ecu.data, MODELS)
    assert pose == Pose((0.0, 0.05, 0.1), (0.0, 0.0, math.pi))


def test_imu_on_its_own_board_without_mount_is_reported():
    ecu = modified(load('sim'), {'sensors.imu.source': 'ecu'})
    assert 'sensors.imu.mount' in error_paths(check_description(ecu))


def test_no_imu_means_no_imu_frame():
    args = args_of(modified(load('sim'), {'sensors.imu.source': 'none'}))
    assert args['imu_enabled'] == 'false' and 'imu_xyz' not in args


def test_camera_imu_without_the_camera_is_rejected():
    no_camera = modified(load('sim'), {'sensors.depth_camera.enabled': False})
    with pytest.raises(ConfigError, match='sensors.depth_camera.enabled'):
        args_of(no_camera)


def test_disabled_sensor_needs_no_mount():
    profile = modified(
        load('sim'), {'sensors.lidar.enabled': False, 'sensors.lidar.mount': REMOVE}
    )
    args = args_of(profile)
    assert args['lidar_enabled'] == 'false'
    assert not [key for key in args if key.startswith('lidar_') and key != 'lidar_enabled']


def test_unknown_sensor_model_names_the_field():
    profile = modified(load('sim'), {'sensors.lidar.model': 'rplidar_s3'})
    with pytest.raises(ConfigError, match='sensors.lidar.model'):
        args_of(profile)


# ------------------------------------------------- drive plugin only from a validated config


def test_display_never_writes_a_drive_plugin():
    # Safety review case: measured but not bench-ready (firmware not flashed, E-stop line TBD).
    measured = modified(load('dev_proto_v0'), MEASURED)
    for profile in (load('sim'), measured):
        args = display_args(profile, MODELS)
        assert args['ros2_control'] == 'false'
        assert 'hardware_plugin' not in args


def test_real_drive_plugin_needs_a_validated_config():
    measured = modified(load('dev_proto_v0'), MEASURED)
    with pytest.raises(ConfigError):
        ensure_valid(measured, 'bench')  # so no description_args for it
    for unvalidated in (measured, measured.data):
        with pytest.raises(ConfigError, match='ValidatedConfig'):
            description_args(unvalidated, MODELS)
    ready = ensure_valid(dev_proto_for_bench(**MEASURED), 'bench')
    args = description_args(ready, MODELS)
    assert args['ros2_control'] == 'true'
    assert args['hardware_plugin'] == 'kargo_hardware/HoverboardUartSystem'


def test_validated_config_still_needs_its_geometry():
    bench_ready = ensure_valid(dev_proto_for_bench(), 'bench')  # bench needs no geometry
    with pytest.raises(ConfigError, match='mechanics.wheel_radius_m'):
        description_args(bench_ready, MODELS)  # T-019 decides how bench gets its URDF


def test_sim_description_reads_its_models_from_the_profile_directory():
    args = description_args(ensure_valid(load('sim'), 'teleop'))
    assert args['hardware_plugin'] == 'gz_ros2_control/GazeboSimSystem'


@pytest.mark.parametrize(
    'path, value',
    [
        ('mechanics.wheel_radius_m', 0.0),
        ('mechanics.wheel_radius_m', float('nan')),
        ('mechanics.wheel_radius_m', True),
        ('mechanics.body_size_m', [0.7, 0.42]),
        ('mechanics.body_size_m', [0.7, -0.4, 0.25]),
        ('mechanics.body_ground_clearance_m', -0.01),
        ('compartment.mount.xyz', [0.0, float('inf'), 0.1]),
    ],
)
def test_bad_geometry_is_rejected_with_its_path(path, value):
    with pytest.raises(ConfigError, match=path.replace('.', r'\.').split('[')[0]):
        args_of(modified(load('sim'), {path: value}))


# ---------------------------------------------------------------------- TBD and the modes


def test_dev_proto_v0_lists_every_measurement_the_urdf_needs():
    report = check_description(load('dev_proto_v0'))
    expected = {
        'mechanics.wheel_radius_m',
        'mechanics.track_width_m',
        'mechanics.wheelbase_m',
        'mechanics.wheel_width_m',
        'mechanics.body_center_x_m',
        'mechanics.body_ground_clearance_m',
        *{f'mechanics.body_size_m[{i}]' for i in range(3)},
        *{f'compartment.size_m[{i}]' for i in range(3)},
        'compartment.mount.xyz[0]',
        'compartment.mount.xyz[2]',
        'sensors.lidar.mount.xyz[0]',
        'sensors.lidar.mount.xyz[2]',
        'sensors.depth_camera.mount.xyz[0]',
        'sensors.depth_camera.mount.xyz[2]',
    }
    assert error_paths(report) == expected
    for issue in report.errors:
        assert issue.source == 'profiles/dev_proto_v0.yaml'


def test_load_display_args_rejects_with_the_whole_list():
    with pytest.raises(ConfigError) as caught:
        load_display_args('dev_proto_v0', PACKAGE_DIR)
    assert caught.value.report.errors and len(caught.value.report.errors) > 10


def test_draft_profile_cannot_build_a_description():
    assert 'profile.status' in error_paths(check_description(load('ecu_v1')))


@pytest.mark.parametrize('path', DESCRIPTION_FIELDS)
def test_every_description_field_blocks_the_tf_modes_when_tbd(path):
    """The mode table and the generator read the same list (modes.ROBOT_DESCRIPTION)."""
    profile = modified(load('sim'), {path: TBD})
    assert path in error_paths(check_description(profile))
    if path != 'drive.hardware_plugin':  # read by description_args only, not the geometry
        with pytest.raises(ConfigError):
            args_of(profile)
    for mode in ('mapping', 'navigation', 'mission'):
        assert path in error_paths(validate_profile(profile, mode)), mode


def test_checklist_shows_the_new_measurements_as_blocking_navigation():
    checklist = tbd_checklist(load('dev_proto_v0'))
    assert 'navigation' in checklist['mechanics.wheel_width_m']
    assert 'bench' not in checklist['mechanics.wheel_width_m']


# ---------------------------------------------------------------------------- catalog


@pytest.mark.parametrize('model', sorted(MODELS['depth_camera']))
def test_every_camera_model_in_the_catalog_builds(model):
    args = args_of(modified(load('sim'), {'sensors.depth_camera.model': model}))
    assert args['camera_enabled'] == 'true'


@pytest.mark.parametrize('model', sorted(MODELS['lidar']))
def test_every_lidar_model_in_the_catalog_builds(model):
    args = args_of(modified(load('sim'), {'sensors.lidar.model': model}))
    assert float(args['lidar_visual_radius']) > 0


def test_every_catalog_entry_names_its_source():
    for kind in ('lidar', 'depth_camera'):
        for name, entry in MODELS[kind].items():
            assert entry.get('source'), f'{kind}.{name} has no source'


# ------------------------------------------------------------------------- frame contract


@pytest.mark.parametrize('profile_id', ['sim', 'dev_proto_v0'])
def test_profile_frame_names_are_contract_frames(profile_id):
    """Frame names come from the profile; they must still be contracts/tf_tree.yaml names."""
    contract = CONTRACTS_DIR / 'tf_tree.yaml'
    if not contract.is_file():
        pytest.skip('contracts/ not available')
    frames = yaml.safe_load(contract.read_text(encoding='utf-8'))['robot_frames']
    sensors = load(profile_id).data['sensors']
    assert sensors['lidar']['frame_id'] in frames
    assert sensors['imu']['frame_id'] in frames
    assert f'{sensors["depth_camera"]["frame_prefix"]}_link' in frames
    assert f'{sensors["depth_camera"]["frame_prefix"]}_imu_optical_frame' in frames
