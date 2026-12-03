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

"""Which TBD fields block which mode (profiles/README.md rule 2) and the site rules."""

from kargo_config import MODES, TBD, tbd_checklist, validate, validate_profile, validate_site
from kargo_config.loader import load_site
from profile_helpers import (
    copy_config,
    dev_proto_for_bench,
    error_paths,
    load,
    modified,
    site,
    warning_paths,
)
import pytest


@pytest.mark.parametrize('mode', MODES)
def test_sim_profile_is_valid_in_every_mode(mode):
    report = validate_profile(load('sim'), mode)
    assert report.ok, report.render()
    assert not report.warnings, report.render()


def test_dev_proto_bench_is_rejected_naming_each_tbd_field():
    report = validate_profile(load('dev_proto_v0'), 'bench')
    assert not report.ok
    expected = {'safety.estop.sense_gpio_chip', 'safety.estop.sense_line'}
    assert expected <= error_paths(report)
    for issue in report.errors:
        if issue.path in expected:
            assert issue.message.startswith('is TBD')
            assert "mode 'bench'" in issue.message
            assert issue.source == 'profiles/dev_proto_v0.yaml'
            assert issue.path in issue.render()


def test_bench_does_not_need_kinematics_but_teleop_does():
    bench = validate_profile(dev_proto_for_bench(), 'bench')
    assert bench.ok, bench.render()
    teleop = validate_profile(dev_proto_for_bench(), 'teleop')
    # Leaving the bench adds the wheel geometry and the installed E-stop (E-1).
    assert error_paths(teleop) == {
        'mechanics.wheel_radius_m',
        'mechanics.track_width_m',
        'safety.estop.hardware',
    }


def test_filling_the_profile_is_all_hardware_integration_needs():
    measured = dev_proto_for_bench(
        **{
            'mechanics.wheel_radius_m': 0.0825,
            'mechanics.track_width_m': 0.5,
            # URDF geometry (ADR-0010): needed wherever TF geometry is consumed.
            'mechanics.wheelbase_m': 0.4,
            'mechanics.wheel_width_m': 0.05,
            'mechanics.body_size_m': [0.7, 0.42, 0.25],
            'mechanics.body_center_x_m': 0.0,
            'mechanics.body_ground_clearance_m': 0.05,
            'compartment.mount.xyz': [-0.05, 0.0, 0.12],
            'compartment.size_m': [0.4, 0.34, 0.18],
            'sensors.lidar.revision': 'R5',
            'sensors.lidar.mount.xyz': [0.2, 0.0, 0.3],
            'sensors.depth_camera.mount.xyz': [0.3, 0.0, 0.4],
            'safety.estop.hardware': 'mushroom_button_power_cut',  # E-1 installed
        }
    )
    for mode in ('bench', 'teleop', 'mapping', 'navigation'):
        report = validate_profile(measured, mode)
        assert report.ok, f'{mode}:\n{report.render()}'
    mission = validate_profile(measured, 'mission')
    assert error_paths(mission) == {
        'compartment.lock.gpio_chip',
        'compartment.lock.line',
        'hmi.keypad.gpio_chip',
        *{f'hmi.keypad.{lines}[{i}]' for lines in ('row_lines', 'col_lines') for i in range(4)},
    }


def test_each_tbd_leaf_is_reported_separately():
    report = validate_profile(dev_proto_for_bench(), 'mapping')
    assert {'sensors.lidar.mount.xyz[0]', 'sensors.lidar.mount.xyz[2]'} <= error_paths(report)
    assert 'sensors.lidar.mount.xyz[1]' not in error_paths(report)  # 0.0 is known


def test_a_field_needed_by_two_subsystems_is_reported_once():
    report = validate_profile(dev_proto_for_bench(), 'navigation')
    radius = [i for i in report.errors if i.path == 'mechanics.wheel_radius_m']
    assert len(radius) == 1


def test_disabled_sensor_fields_are_not_required():
    profile = modified(
        dev_proto_for_bench(), {'sensors.lidar.enabled': False, 'sensors.lidar.driver': TBD}
    )
    assert validate_profile(profile, 'bench').ok


def test_checklist_maps_each_tbd_to_the_modes_it_blocks():
    checklist = tbd_checklist(load('dev_proto_v0'))
    assert checklist['safety.estop.sense_gpio_chip'] == list(MODES)
    assert checklist['mechanics.wheel_radius_m'] == ['teleop', 'mapping', 'navigation', 'mission']
    assert checklist['sensors.lidar.revision'] == ['mapping', 'navigation', 'mission']
    assert checklist['compartment.lock.line'] == ['mission']
    with_tbd_serial = modified(load('dev_proto_v0'), {'sensors.depth_camera.serial': TBD})
    assert tbd_checklist(with_tbd_serial)['sensors.depth_camera.serial'] == []
    sim = tbd_checklist(load('sim'))
    assert sim and not any(sim.values())  # inherited TBDs exist but no sim mode needs them


def test_inherited_tbd_names_the_parent_file():
    sim = modified(load('sim'), {'sensors.lidar.driver': TBD})
    sim = type(sim)(sim.id, sim.data, (sim.chain[1],))  # pretend the child did not set it
    issue = next(
        i for i in validate_profile(sim, 'bench').errors if i.path == 'sensors.lidar.driver'
    )
    assert issue.source == 'profiles/dev_proto_v0.yaml'


# ------------------------------------------------------------------------------------ sites


def test_mapping_and_later_modes_need_a_site():
    for mode in ('mapping', 'navigation', 'mission'):
        assert '<site>' in error_paths(validate(load('sim'), mode))
    for mode in ('bench', 'teleop'):
        assert validate(load('sim'), mode).ok


def test_draft_site_is_only_a_warning():
    report = validate(load('sim'), 'mapping', site('sim_campus'))
    assert report.ok, report.render()
    assert 'site.status' in warning_paths(report)


def test_navigation_needs_the_saved_map_file(tmp_path):
    report = validate_site(site('sim_campus'), 'navigation')
    assert 'zones[0].map' in error_paths(report)
    config = copy_config(tmp_path)
    map_file = config / 'sites' / 'sim_campus' / 'maps' / 'main.yaml'
    map_file.parent.mkdir()
    map_file.write_text('image: main.pgm\n', encoding='utf-8')
    assert validate_site(load_site('sim_campus', config), 'navigation').ok


def test_map_path_cannot_leave_the_site_directory():
    sim_campus = site('sim_campus')
    sim_campus.data['zones'][0]['map'] = 'maps/../../lab/site.yaml'
    report = validate_site(sim_campus, 'navigation')
    issue = next(i for i in report.errors if i.path == 'zones[0].map')
    assert 'outside the site directory' in issue.message


def test_mission_needs_station_poses():
    report = validate_site(site('lab'), 'mission')
    assert {'stations[0].pose', 'stations[1].pose', 'stations[2].pose'} <= error_paths(report)
    assert 'stations[0].pose' not in error_paths(validate_site(site('lab'), 'mapping'))


def test_station_must_reference_a_zone_and_ids_are_unique():
    lab = site('lab')
    lab.data['stations'][1]['zone'] = 'basement'
    lab.data['stations'][2]['id'] = 'base'
    errors = error_paths(validate_site(lab, 'bench'))
    assert {'stations[1].zone', 'stations'} <= errors


def test_site_faster_than_the_vehicle_is_a_warning():
    report = validate_site(site('marmara_maltepe'), 'bench', load('dev_proto_v0'))
    assert 'speed.default_max_mps' in warning_paths(report)
