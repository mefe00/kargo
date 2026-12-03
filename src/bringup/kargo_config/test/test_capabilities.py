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

"""Capability, plugin, safety-policy and contract cross-checks."""

from kargo_config import validate_profile
from kargo_config.loader import available_profiles, read_yaml
from kargo_config.plugins import PLUGINS, SLOTS
from profile_helpers import (
    CONTRACTS_DIR,
    dev_proto_for_bench,
    error_paths,
    load,
    modified,
    PACKAGE_DIR,
    REMOVE,
    warning_paths,
)
import pytest

LIDAR_WATCHDOG = ('safety', 'watchdogs', '/sensors/lidar/scan')
LIDAR_WATCHDOG_PATH = 'safety.watchdogs["/sensors/lidar/scan"]'


def errors(profile, mode='bench'):
    return error_paths(validate_profile(profile, mode))


# ------------------------------------------------------------------------------ capabilities


@pytest.mark.parametrize('mode', ['mapping', 'navigation', 'mission'])
def test_scan_matching_modes_need_a_lidar(mode):
    sim = modified(load('sim'), {'sensors.lidar.enabled': False})
    assert 'sensors.lidar.enabled' in errors(sim, mode)
    assert errors(sim, 'teleop') == set()


def test_imu_from_camera_needs_the_camera_and_its_imu():
    sim = modified(
        load('sim'),
        {'sensors.imu.source': 'depth_camera', 'sensors.depth_camera.imu.enabled': False},
    )
    assert 'sensors.depth_camera.imu.enabled' in errors(sim)


def test_mission_needs_a_credential_provider():
    sim = modified(load('sim'), {'access.providers': []})
    assert 'access.providers' in errors(sim, 'mission')


def test_tensorrt_detector_needs_cuda():
    sim = modified(
        load('sim'),
        {'perception.detector.backend': 'tensorrt_gpu', 'perception.detector.model': 'yolo'},
    )
    assert {'compute.cuda', 'compute.accelerators'} <= errors(sim, 'navigation')
    assert errors(sim, 'bench') == set()  # perception does not run in bench


# ---------------------------------------------------------------------- clock (T-004 K9)


def test_hardware_profile_must_not_use_sim_time():
    profile = dev_proto_for_bench(**{'clock.use_sim_time': True})
    assert 'clock.use_sim_time' in errors(profile)


def test_gazebo_profile_must_use_sim_time():
    assert 'clock.use_sim_time' in errors(modified(load('sim'), {'clock.use_sim_time': False}))


def test_clock_is_mandatory():
    assert 'clock.use_sim_time' in errors(modified(load('sim'), {'clock': REMOVE}))


# ---------------------------------------------------------------- safety (T-004 K5 / K6)


def test_watchdog_recovery_is_mandatory():
    sim = modified(load('sim'), {(*LIDAR_WATCHDOG, 'recovery_s'): REMOVE})
    assert f'{LIDAR_WATCHDOG_PATH}.recovery_s' in errors(sim)


@pytest.mark.parametrize('field, value', [('timeout_s', 1.5), ('recovery_s', 30.0)])
def test_watchdog_values_above_policy_are_rejected(field, value):
    sim = modified(load('sim'), {(*LIDAR_WATCHDOG, field): value})
    assert f'{LIDAR_WATCHDOG_PATH}.{field}' in errors(sim)


def test_watchdog_key_must_be_a_topic_and_reaction_known():
    sim = modified(
        load('sim'),
        {
            ('safety', 'watchdogs', 'lidar'): {
                'timeout_s': 0.5,
                'recovery_s': 1.0,
                'reaction': 'stop',
            },
            (*LIDAR_WATCHDOG, 'reaction'): 'ignore',
        },
    )
    assert {'safety.watchdogs.lidar', f'{LIDAR_WATCHDOG_PATH}.reaction'} <= errors(sim)


def test_empty_watchdog_list_is_rejected():
    assert 'safety.watchdogs' in errors(modified(load('sim'), {'safety.watchdogs': {}}))


@pytest.mark.parametrize(
    'path',
    [
        'safety.cmd_timeout_s',
        'safety.state_timeout_s',
        'safety.speed_limit_floor_mps',
        'safety.heartbeat_hz',
        'safety.degraded_max_linear_mps',
        'limits.max_linear_mps',
        'limits.max_linear_decel_mps2',
        'limits.teleop_max_linear_mps',
    ],
)
def test_safety_values_have_no_silent_default(path):
    assert path in errors(modified(load('sim'), {path: REMOVE}))


def test_command_timeout_above_policy_is_rejected():
    assert 'safety.cmd_timeout_s' in errors(modified(load('sim'), {'safety.cmd_timeout_s': 2.0}))


def test_braking_must_not_be_softer_than_accelerating():
    sim = modified(load('sim'), {'limits.max_linear_decel_mps2': 0.2})
    assert 'limits.max_linear_decel_mps2' in errors(sim)


def test_reduced_speeds_must_not_exceed_the_vehicle_limit():
    sim = modified(
        load('sim'),
        {
            'safety.degraded_max_linear_mps': 0.9,
            'safety.speed_limit_floor_mps': 0.4,
            'limits.teleop_max_linear_mps': 0.9,
        },
    )
    assert 'safety.degraded_max_linear_mps' in errors(sim)
    assert 'limits.teleop_max_linear_mps' in errors(sim, 'teleop')
    floor_above = modified(load('sim'), {'safety.speed_limit_floor_mps': 0.4})
    assert 'safety.speed_limit_floor_mps' in errors(floor_above)


# ------------------------------------------------------------------------------- plugins


def test_unknown_plugin_is_an_error_when_active_and_a_warning_otherwise():
    sim = modified(load('sim'), {'compartment.lock.backend': 'kargo_drivers/MagicLock'})
    assert 'compartment.lock.backend' in errors(sim, 'mission')
    report = validate_profile(sim, 'bench')
    assert report.ok and 'compartment.lock.backend' in warning_paths(report)


def test_hoverboard_board_must_drive_each_wheel_once():
    profile = dev_proto_for_bench(
        **{
            'drive.boards': [
                {**board, 'channel_map': {'L': 'front_left', 'R': 'front_right'}}
                for board in load('dev_proto_v0').data['drive']['boards']
            ]
        }
    )
    assert 'drive.boards' in errors(profile)


def test_hoverboard_needs_flashed_firmware():
    profile = dev_proto_for_bench(**{'drive.firmware.flashed': False})
    assert 'drive.firmware.flashed' in errors(profile)


def test_hoverboard_board_port_must_be_a_device():
    profile = modified(dev_proto_for_bench(), {('drive', 'boards', 0, 'port'): 'COM3'})
    assert 'drive.boards[0].port' in errors(profile)


def test_realsense_must_not_publish_tf():
    profile = dev_proto_for_bench(**{'sensors.depth_camera.publish_tf': True})
    assert 'sensors.depth_camera.publish_tf' in errors(profile)


def test_lock_pulse_must_respect_solenoid_limit():
    sim = modified(
        load('sim'),
        {
            'compartment.lock': {
                'backend': 'kargo_drivers/JetsonGpioLock',
                'gpio_chip': 'gpiochip0',
                'line': 7,
                'active_high': True,
                'pulse_ms': 3000,
                'max_on_ms': 2000,
            }
        },
    )
    assert 'compartment.lock.pulse_ms' in errors(sim, 'mission')


def test_keypad_layout_must_match_its_lines():
    sim = modified(
        load('sim'),
        {
            'hmi.keypad.backend': 'gpio_matrix_keypad',
            'hmi.keypad.gpio_chip': 'gpiochip0',
            'hmi.keypad.row_lines': [1, 2, 3],
            'hmi.keypad.col_lines': [4, 5, 6, 7],
        },
    )
    assert 'hmi.keypad.layout' in errors(sim, 'mission')


def test_confirm_key_must_exist_on_the_keypad():
    sim = modified(
        load('sim'),
        {
            'hmi.keypad.backend': 'gpio_matrix_keypad',
            'hmi.keypad.gpio_chip': 'gpiochip0',
            'hmi.keypad.row_lines': [1, 2, 3, 4],
            'hmi.keypad.col_lines': [5, 6, 7, 8],
            'compartment.lid_sensor': {
                'backend': 'kargo_drivers/AssumedClosed',
                'confirm_key': 'E',
            },
        },
    )
    assert 'compartment.lid_sensor.confirm_key' in errors(sim, 'mission')


# ----------------------------------------------------------------- contract cross-checks


def _contract(name):
    path = CONTRACTS_DIR / name
    if not path.is_file():
        pytest.skip(f'{path} not available (package tested outside the repository)')
    return read_yaml(path)


def test_registered_plugins_are_listed_in_the_plugin_contract():
    interfaces = {i['id']: i for i in _contract('plugin_interfaces.yaml')['extension_points']}
    for slot in SLOTS:
        if slot.interface is None:
            continue
        listed = {impl['name'] for impl in interfaces[slot.interface]['implementations']}
        registered = {p.name for p in PLUGINS if p.slot == slot.name}
        assert registered <= listed, f'{slot.name}: {registered - listed} not in contract'


def test_watchdog_topics_exist_in_the_topic_contract():
    contract = _contract('topics.yaml')
    topics = {
        t['name']
        for section in contract.values()
        if isinstance(section, list)
        for t in section
        if isinstance(t, dict) and 'name' in t
    }
    for profile_id in available_profiles(PACKAGE_DIR):
        watchdogs = load(profile_id).data.get('safety', {}).get('watchdogs', {})
        assert set(watchdogs) <= topics, f'{profile_id}: {set(watchdogs) - topics}'
