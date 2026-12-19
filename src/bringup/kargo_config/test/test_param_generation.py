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

"""Profile -> ROS 2 parameters: pure functions, no defaults, no TBD leaks."""

import io

from kargo_config import (
    all_params,
    ConfigError,
    controllers_params,
    depth_camera_params,
    diff_drive_controller_params,
    ensure_valid,
    imu_adapter_params,
    lidar_params,
    load_validated,
    MODES,
    motion_arbiter_params,
    Report,
    TBD,
    ValidatedConfig,
)
from kargo_config.cli import main
from kargo_config.tree import iter_leaves
from profile_helpers import (
    add_map,
    CONTRACTS_DIR,
    copy_config,
    dev_proto_for_bench,
    load,
    modified,
    site,
)
import pytest
import yaml

DOUBLE_KEYS = (
    'wheel_separation',
    'wheel_radius',
    'wheel_separation_multiplier',
    'left_wheel_radius_multiplier',
    'right_wheel_radius_multiplier',
    'publish_rate',
    'cmd_vel_timeout',
    'linear.x.max_velocity',
    'linear.x.min_velocity',
    'angular.z.max_velocity',
    'angular.z.min_velocity',
)


def test_diff_drive_parameters_from_the_sim_profile():
    params = diff_drive_controller_params(load('sim').data)
    assert params['left_wheel_names'] == ['wheel_front_left_joint', 'wheel_rear_left_joint']
    assert params['right_wheel_names'] == ['wheel_front_right_joint', 'wheel_rear_right_joint']
    assert params['wheel_radius'] == pytest.approx(0.0825)
    assert params['wheel_separation'] == pytest.approx(0.50)
    assert params['enable_odom_tf'] is False  # EKF owns odom -> base_footprint
    assert params['cmd_vel_timeout'] == pytest.approx(0.25)
    assert params['linear.x.min_velocity'] == -params['linear.x.max_velocity'] == -0.6
    assert params['use_sim_time'] is True
    ramp_words = ('acceleration', 'deceleration', 'jerk')
    assert not any(word in key for key in params for word in ramp_words)  # ramps: arbiter only
    for key in DOUBLE_KEYS:
        assert type(params[key]) is float, key


def test_diff_drive_frames_exist_in_the_tf_contract():
    contract = CONTRACTS_DIR / 'tf_tree.yaml'
    if not contract.is_file():
        pytest.skip('contracts/ not available')
    frames = yaml.safe_load(contract.read_text(encoding='utf-8'))['frames']
    params = diff_drive_controller_params(load('sim').data)
    assert params['odom_frame_id'] in frames and params['base_frame_id'] in frames


def test_integer_yaml_values_reach_nodes_as_double():
    profile = modified(load('sim'), {'limits.max_linear_mps': 1, 'mechanics.track_width_m': 1})
    assert type(diff_drive_controller_params(profile.data)['wheel_separation']) is float
    assert type(motion_arbiter_params(profile.data)['max_linear_mps']) is float


def test_tbd_input_raises_with_the_field_path():
    with pytest.raises(ConfigError) as caught:
        diff_drive_controller_params(load('dev_proto_v0').data)
    assert 'mechanics.' in str(caught.value) and 'TBD' in str(caught.value)


def test_missing_safety_value_raises_instead_of_defaulting():
    data = modified(load('sim'), {'safety.cmd_timeout_s': TBD}).data
    with pytest.raises(ConfigError, match='safety.cmd_timeout_s'):
        motion_arbiter_params(data)


def test_controllers_document_declares_both_controllers():
    document = controllers_params(load('sim').data)
    manager = document['controller_manager']['ros__parameters']
    assert manager['update_rate'] == 50 and type(manager['update_rate']) is int
    assert manager['diff_drive_controller']['type'] == 'diff_drive_controller/DiffDriveController'
    assert set(document) == {
        'controller_manager',
        'diff_drive_controller',
        'joint_state_broadcaster',
    }


def test_lidar_parameters_for_the_real_driver():
    params = lidar_params(dev_proto_for_bench().data)
    assert params == {
        'use_sim_time': False,
        'serial_port': '/dev/kargo/lidar',
        'serial_baudrate': 115200,
        'frame_id': 'lidar_link',
    }


def test_simulated_or_disabled_sensors_have_no_driver_parameters():
    assert lidar_params(load('sim').data) is None
    assert depth_camera_params(load('sim').data) is None
    off = modified(dev_proto_for_bench(), {'sensors.lidar.enabled': False})
    assert lidar_params(off.data) is None


def test_realsense_parameters_follow_the_profile():
    params = depth_camera_params(load('dev_proto_v0').data)
    assert params['depth_module.depth_profile'] == '848x480x15'
    assert params['rgb_camera.color_profile'] == '640x480x15'
    assert params['unite_imu_method'] == 2
    assert params['publish_tf'] is False
    assert params['enable_gyro'] is params['enable_accel'] is True
    assert params['depth_qos'] == 'SENSOR_DATA'
    assert params['depth_info_qos'] == 'SENSOR_DATA'
    assert params['color_qos'] == 'SENSOR_DATA'
    assert params['color_info_qos'] == 'SENSOR_DATA'
    assert params['imu_qos'] == 'SENSOR_DATA'
    assert params['serial_no'] == '233622078523'
    tbd_serial = modified(load('dev_proto_v0'), {'sensors.depth_camera.serial': TBD})
    assert 'serial_no' not in depth_camera_params(tbd_serial.data)  # optional: never 'TBD'
    with_serial = modified(load('dev_proto_v0'), {'sensors.depth_camera.serial': 123456789012})
    assert depth_camera_params(with_serial.data)['serial_no'] == '123456789012'


def test_imu_adapter_parameters_follow_the_profile():
    params = imu_adapter_params(load('dev_proto_v0').data)
    assert params == {
        'use_sim_time': False,
        'source_frame': 'camera_imu_optical_frame',
        'target_frame': 'imu_link',
    }
    assert imu_adapter_params(load('sim').data) is None
    no_imu = modified(load('dev_proto_v0'), {'sensors.imu.source': 'none'})
    assert imu_adapter_params(no_imu.data) is None


def test_arbiter_parameters_include_site_speed_when_given():
    params = motion_arbiter_params(load('sim').data, site('sim_campus').data)
    assert params['site_max_linear_mps'] == pytest.approx(0.6)
    assert params['teleop_max_linear_mps'] == pytest.approx(0.4)
    assert params['state_timeout_s'] == pytest.approx(1.5)
    assert params['speed_limit_floor_mps'] == pytest.approx(0.15)
    assert 'site_max_linear_mps' not in motion_arbiter_params(load('sim').data)


def test_bundle_depends_on_the_mode():
    bench = all_params(ensure_valid(dev_proto_for_bench(), 'bench'))
    assert set(bench) == {'motion_arbiter', 'lidar', 'depth_camera', 'imu_adapter'}
    assert 'controllers' in all_params(ensure_valid(load('sim'), 'teleop'))
    assert set(all_params(ensure_valid(load('sim'), 'bench'))) == {'motion_arbiter'}


def test_parameters_are_only_generated_for_a_validated_configuration():
    with pytest.raises(ConfigError, match='needs a ValidatedConfig'):
        all_params(load('ecu_v1'))
    rejected = Report()
    rejected.error('profile.status', 'draft')
    with pytest.raises(ConfigError, match='needs a ValidatedConfig'):
        all_params(ValidatedConfig(load('ecu_v1'), None, 'bench', rejected))
    with pytest.raises(ConfigError, match='configuration rejected'):
        ensure_valid(load('ecu_v1'), 'bench')


@pytest.mark.parametrize(
    'path, value',
    [
        ('safety.cmd_timeout_s', float('nan')),
        ('safety.cmd_timeout_s', float('inf')),
        ('limits.max_linear_mps', True),
        ('limits.max_linear_mps', '0.6'),
    ],
)
def test_generators_reject_values_that_are_not_finite_numbers(path, value):
    with pytest.raises(ConfigError, match=path.replace('.', r'\.')):
        motion_arbiter_params(modified(load('sim'), {path: value}).data)


def test_string_false_is_not_a_boolean():
    with pytest.raises(ConfigError, match='clock.use_sim_time'):
        motion_arbiter_params(modified(load('sim'), {'clock.use_sim_time': 'false'}).data)


@pytest.mark.parametrize('mode', MODES)
def test_generated_parameters_never_contain_tbd_and_dump_to_yaml(mode, tmp_path):
    config_dir = copy_config(tmp_path)
    add_map(config_dir)
    documents = all_params(load_validated('sim', mode, 'sim_campus', config_dir))
    for label, document in documents.items():
        assert all(value != TBD for _, value in iter_leaves(document)), label
        assert yaml.safe_load(yaml.safe_dump(document)) == document


# ------------------------------------------------------------------------------------- CLI


def run_cli(*args):
    out = io.StringIO()
    code = main(['--config-dir', str(load('sim').chain[0].path.parents[1]), *args], out)
    return code, out.getvalue()


def test_cli_accepts_a_valid_combination_and_prints_parameters():
    code, text = run_cli(
        '--profile', 'sim', '--site', 'sim_campus', '--mode', 'teleop', '--print-params'
    )
    assert code == 0
    assert 'RESULT: OK' in text and 'diff_drive_controller/DiffDriveController' in text


def test_cli_rejects_with_field_paths_and_checklist():
    code, text = run_cli(
        '--profile', 'dev_proto_v0', '--site', 'lab', '--mode', 'bench', '--checklist'
    )
    assert code == 1
    assert 'RESULT: REJECTED' in text
    assert 'ERROR   safety.estop.sense_gpio_chip: is TBD' in text
    assert 'TBD checklist' in text and 'mechanics.wheel_radius_m' in text


def test_cli_reports_load_errors_and_bad_arguments():
    code, text = run_cli('--profile', 'nope', '--mode', 'bench')
    assert code == 1 and "profile 'nope' not found" in text
    with pytest.raises(SystemExit) as caught:
        run_cli('--profile', 'sim', '--mode', 'fly')
    assert caught.value.code == 2


def test_health_monitor_preserves_order_and_imu_mount():
    from kargo_config.params import health_monitor_params

    params = health_monitor_params(load('sim').data)
    assert params['timeouts'] == pytest.approx([0.35, 0.5, 0.3, 0.3, 0.3, 0.3])
    assert params['recoveries'][0] >= 2
    assert params['reactions'] == ['stop', 'degraded', 'degraded', 'fault', 'fault', 'stop']
    assert params['imu_rpy'] == pytest.approx([0.0, 0.26, 0.0])
    assert len(set(params['wheels'])) == 4


def test_health_monitor_rejects_unmeasured_hardware_thresholds():
    from kargo_config.params import health_monitor_params

    with pytest.raises(ConfigError, match='stall_current_a'):
        health_monitor_params(load('dev_proto_v0').data)
