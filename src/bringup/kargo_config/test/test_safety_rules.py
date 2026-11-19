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

"""Safety review findings of T-005, each pinned by a test (values present but dangerous)."""

import copy

from kargo_config import ConfigError, load_policy, validate_profile
from kargo_config.loader import read_yaml
from kargo_config.policy import validate_policy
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

LIDAR = ('safety', 'watchdogs', '/sensors/lidar/scan')
LIDAR_PATH = 'safety.watchdogs["/sensors/lidar/scan"]'
ODOM = ('safety', 'watchdogs', '/platform/odom/wheel')
GROUND_READY = {  # what dev_proto_v0 needs besides BENCH_FILL to leave the bench
    'mechanics.wheel_radius_m': 0.0825,
    'mechanics.track_width_m': 0.5,
    'safety.estop.hardware': 'mushroom_button_power_cut',
}


def errors(profile, mode='bench'):
    return error_paths(validate_profile(profile, mode))


def ground_ready(**extra):
    return dev_proto_for_bench(**{**GROUND_READY, **extra})


# ------------------------------------------------------ B1: E-stop before the first ground run


def test_ground_ready_fixture_is_valid_in_teleop():
    report = validate_profile(ground_ready(), 'teleop')
    assert report.ok, report.render()


@pytest.mark.parametrize('hardware', ['planned_mushroom_power_cut', 'none'])
def test_real_vehicle_without_installed_estop_stays_on_the_bench(hardware):
    profile = ground_ready(**{'safety.estop.hardware': hardware})
    assert 'safety.estop.hardware' not in errors(profile, 'bench')
    for mode in ('teleop', 'navigation'):
        assert 'safety.estop.hardware' in errors(profile, mode)


@pytest.mark.parametrize('hardware', ['', 'PLANNED', 'not_installed', 'todo'])
def test_estop_hardware_is_an_allow_list(hardware):
    profile = ground_ready(**{'safety.estop.hardware': hardware})
    assert 'safety.estop.hardware' in errors(profile, 'teleop')


def test_real_vehicle_must_sense_estop_and_tilt_off_the_bench():
    profile = ground_ready(**{'safety.estop.sense': 'none', 'sensors.imu.source': 'none'})
    assert {'safety.estop.sense', 'sensors.imu.source'} <= errors(profile, 'teleop')
    assert not {'safety.estop.sense', 'sensors.imu.source'} & errors(profile, 'bench')


def test_sim_may_run_without_estop_hardware():
    assert validate_profile(load('sim'), 'navigation').ok  # sim: estop {hardware: none}


# --------------------------------------------- B2: the policy file fails closed when broken


def _policy():
    return copy.deepcopy(load_policy(PACKAGE_DIR))


@pytest.mark.parametrize('bound', [float('nan'), float('inf'), True, '0.5'])
def test_policy_bound_must_be_a_finite_number(bound):
    policy = _policy()
    policy['bounds']['safety.cmd_timeout_s']['max'] = bound
    with pytest.raises(ConfigError, match='validation policy is invalid'):
        validate_policy(policy)


@pytest.mark.parametrize(
    'change',
    [
        lambda p: p.pop('watchdog_bounds'),
        lambda p: p.update(limits={'max_linear_mps': {'max': 1.0}}),  # unknown section
        lambda p: p['bounds'].update({'limits.max_liner_mps': {'max': 1.0}}),  # not a field
        lambda p: p['bounds'].update({'limits.max_linear_mps': {}}),
        lambda p: p['bounds'].update({'limits.max_linear_mps': {'min': 2.0, 'max': 1.0}}),
        lambda p: p['required_watchdogs'][0].update(reaction='ignore'),
    ],
)
def test_incomplete_or_unknown_policy_is_rejected(change):
    policy = _policy()
    change(policy)
    with pytest.raises(ConfigError):
        validate_profile(load('sim'), 'bench', policy)


def test_installed_policy_keeps_its_critical_rules():
    # Deleting a rule from the policy passes its own schema, so pin the shipped ones here.
    policy = load_policy(PACKAGE_DIR)
    assert policy['bounds']['safety.cmd_timeout_s']['max'] <= 0.5
    assert policy['watchdog_bounds']['timeout_s']['max'] <= 1.0
    rules = {rule['failure']: rule for rule in policy['required_watchdogs']}
    assert rules['F-01']['topic'] == '/sensors/lidar/scan'
    assert rules['F-01']['reaction'] == 'stop'
    assert rules['F-01']['max_timeout_s'] <= 0.5 and rules['F-01']['min_recovery_s'] >= 2.0
    assert rules['F-02']['reaction'] == 'degraded'
    assert (rules['F-03']['topic'], rules['F-03']['reaction']) == ('/platform/odom/wheel', 'fault')


def test_installed_policy_bounds_match_the_contract_rate_minimums():
    topics_file = CONTRACTS_DIR / 'topics.yaml'
    if not topics_file.is_file():
        pytest.skip('contracts/ not available')
    topics = {t['name']: t for t in read_yaml(topics_file)['topics']}
    bounds = load_policy(PACKAGE_DIR)['bounds']
    assert bounds['safety.heartbeat_hz']['min'] == topics['/safety/heartbeat']['rate_hz']['min']
    assert (
        bounds['drive.control_rate_hz']['min']
        == (topics['/platform/odom/wheel']['rate_hz']['min'])
    )


# --------------------------------------------------- S1: watchdogs the failure matrix needs


def test_lidar_watchdog_cannot_be_removed_by_a_child_profile():
    sim = modified(load('sim'), {LIDAR: REMOVE})
    assert LIDAR_PATH in errors(sim)


@pytest.mark.parametrize(
    'field, value',
    [
        ('reaction', 'degraded'),  # F-01 needs stop
        ('recovery_s', 0.5),  # F-01: 2 s of clean data
        ('timeout_s', 0.8),  # F-01: > 0.5 s silence
    ],
)
def test_lidar_watchdog_cannot_be_weakened(field, value):
    assert f'{LIDAR_PATH}.{field}' in errors(modified(load('sim'), {(*LIDAR, field): value}))


def test_stricter_reaction_is_allowed_and_disabled_sensor_needs_no_watchdog():
    assert errors(modified(load('sim'), {(*LIDAR, 'reaction'): 'fault'})) == set()
    no_lidar = modified(load('sim'), {'sensors.lidar.enabled': False, LIDAR: REMOVE})
    assert errors(no_lidar, 'teleop') == set()
    assert 'safety.watchdogs["/platform/odom/wheel"].reaction' in errors(
        modified(load('sim'), {(*ODOM, 'reaction'): 'stop'})
    )


# ---------------------------------------------------- S2: no stand-ins on a real vehicle


def test_real_vehicle_rejects_mock_compartment_and_simulated_lidar():
    profile = ground_ready(
        **{
            'compartment.lock': {'backend': 'kargo_drivers/MockLock'},
            'compartment.lid_sensor': {'backend': 'kargo_drivers/MockLidSensor'},
        }
    )
    assert {'compartment.lock.backend', 'compartment.lid_sensor.backend'} <= errors(
        profile, 'mission'
    )
    simulated_lidar = dev_proto_for_bench(**{'sensors.lidar.driver': 'gazebo_gpu_lidar'})
    assert 'sensors.lidar.driver' in errors(simulated_lidar)


def test_mock_detector_is_allowed_on_a_real_vehicle_because_it_only_advises():
    profile = ground_ready(
        **{'perception.detector.enabled': True, 'perception.detector.backend': 'mock'}
    )
    assert 'perception.detector.backend' not in errors(profile, 'navigation')


# ----------------------------------------------------- S3: firmware fields one by one


@pytest.mark.parametrize(
    'field',
    [
        'flashed',
        'command_units_per_rad_s',
        'feedback_sign_vs_cmd',
        'command_range',
        'control_mode',
    ],
)
def test_every_hoverboard_firmware_field_is_required(field):
    profile = dev_proto_for_bench(**{f'drive.firmware.{field}': REMOVE})
    assert f'drive.firmware.{field}' in errors(profile)


# ---------------------------------------------- S5 / S6 / S7: sanity and strict sections


@pytest.mark.parametrize(
    'path, value',
    [
        ('limits.max_linear_mps', 6.0),
        ('limits.max_angular_rps', 5.0),
        ('safety.heartbeat_hz', 1),
        ('drive.control_rate_hz', 1),
        ('safety.cmd_timeout_s', 0.04),
    ],
)
def test_implausible_rates_and_speeds_are_rejected(path, value):
    assert path in errors(modified(load('sim'), {path: value}))


@pytest.mark.parametrize(
    'path, value',
    [
        ('safety.cmd_timeout_s', float('nan')),
        ('safety.cmd_timeout_s', float('inf')),
        ('limits.max_linear_mps', True),
        ((*LIDAR, 'timeout_s'), float('nan')),
    ],
)
def test_non_finite_or_boolean_safety_values_are_rejected(path, value):
    report = validate_profile(modified(load('sim'), {path: value}), 'bench')
    assert not report.ok


@pytest.mark.parametrize(
    'typo',
    ['limits.max_liner_mps', 'safety.cmd_timout_s', 'clock.use_simtime', (*LIDAR, 'timeout')],
)
def test_unknown_key_in_a_safety_section_is_an_error(typo):
    assert not validate_profile(modified(load('sim'), {typo: 0.3}), 'bench').ok


def test_teleop_cap_is_checked_in_every_mode():
    sim = modified(load('sim'), {'limits.teleop_max_linear_mps': 0.9})
    assert 'limits.teleop_max_linear_mps' in errors(sim, 'navigation')


def test_tbd_is_recognised_in_any_letter_case():
    profile = ground_ready(**{'safety.estop.sense_gpio_chip': 'tbd'})
    assert 'safety.estop.sense_gpio_chip' in errors(profile, 'teleop')


def test_unknown_drive_plugin_is_an_error():
    sim = modified(load('sim'), {'drive.hardware_plugin': 'kargo_hardware/Teleporter'})
    assert 'drive.hardware_plugin' in errors(sim)
