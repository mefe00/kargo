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

"""Pending vs defect errors and the validate_all CI gate (T-007)."""

import io

from kargo_config import ConfigError, load_validated, MODES, validate_profile, validate_site
from kargo_config.cli import main as validate_main
from kargo_config.validate_all import main
from profile_helpers import (
    copy_config,
    dev_proto_for_bench,
    load,
    modified,
    PACKAGE_DIR,
    REMOVE,
    site,
)
import pytest


def run(config_dir) -> tuple[int, str]:
    out = io.StringIO()
    code = main(['--config-dir', str(config_dir)], out=out)
    return code, out.getvalue()


def pending_paths(report) -> set[str]:
    return {i.path for i in report.pending}


def defect_paths(report) -> set[str]:
    return {i.path for i in report.defects}


# --------------------------------------------------------------------- pending vs defect


def test_tbd_unflashed_firmware_and_planned_estop_are_pending():
    report = validate_profile(load('dev_proto_v0'), 'teleop')
    assert not report.ok  # launch still refuses: pending is not "allowed to start"
    assert {
        'safety.estop.sense_gpio_chip',
        'drive.firmware.flashed',
        'safety.estop.hardware',
        'mechanics.wheel_radius_m',
    } <= pending_paths(report)
    assert not report.defects, report.render()


def test_pending_only_still_blocks_launch():
    # CI accepts WAITING; the launch gate (F-17) must not.
    with pytest.raises(ConfigError, match='drive.firmware.flashed'):
        load_validated('dev_proto_v0', 'teleop', None, PACKAGE_DIR)
    args = ['--profile', 'dev_proto_v0', '--mode', 'teleop', '--config-dir', str(PACKAGE_DIR)]
    assert validate_main(args, out=io.StringIO()) == 1


def test_missing_flashed_key_is_a_defect():
    profile = modified(load('dev_proto_v0'), {'drive.firmware.flashed': REMOVE})
    assert 'drive.firmware.flashed' in defect_paths(validate_profile(profile, 'bench'))


def test_wrong_type_bound_and_missing_key_are_defects():
    profile = modified(
        load('sim'),
        {
            'limits.max_linear_mps': 'fast',  # wrong type
            'safety.cmd_timeout_s': -1.0,  # out of bounds
        },
    )
    report = validate_profile(profile, 'bench')
    assert {'limits.max_linear_mps', 'safety.cmd_timeout_s'} <= defect_paths(report)
    assert not report.pending


def test_no_estop_at_all_is_a_defect_not_pending():
    report = validate_profile(dev_proto_for_bench(**{'safety.estop.hardware': 'none'}), 'teleop')
    assert 'safety.estop.hardware' in defect_paths(report)


def test_missing_map_file_is_pending():
    report = validate_site(site('sim_campus'), 'navigation')
    assert pending_paths(report) == {'zones[0].map'}
    assert not report.defects


# --------------------------------------------------------------------------- the CI gate


def test_repository_config_has_no_defects():
    code, text = run(PACKAGE_DIR)
    assert code == 0, text
    for mode in MODES:  # the nominal twin must stay launchable in every mode
        assert f'profile  sim              {mode:<11} READY' in text, text
    assert 'profile  dev_proto_v0     bench       WAITING' in text
    assert 'ecu_v1' in text and 'draft: loads, not validated' in text


@pytest.mark.parametrize(
    'appended',
    [
        'limits:\n  max_linear_mps: fast\n',  # wrong type
        'limits:\n  max_linear_mpss: 1.0\n',  # typo -> unknown key (a warning) still fails CI
    ],
)
def test_broken_active_profile_fails(tmp_path, appended):
    config = copy_config(tmp_path)
    sim = config / 'profiles' / 'sim.yaml'
    text = sim.read_text(encoding='utf-8')
    assert '\nlimits:' not in text  # sim inherits limits; the appended block is the only one
    sim.write_text(text + '\n' + appended, encoding='utf-8')
    code, out = run(config)
    assert code == 1, out
    assert 'DEFECT' in out and 'RESULT: FAILED' in out


def test_new_tbd_in_an_active_profile_only_waits(tmp_path):
    config = copy_config(tmp_path)
    sim = config / 'profiles' / 'sim.yaml'
    text = sim.read_text(encoding='utf-8')
    sim.write_text(
        text.replace('wheel_radius_m: ', 'wheel_radius_m: TBD  # ', 1), encoding='utf-8'
    )
    code, out = run(config)
    assert code == 0, out
    assert 'profile  sim              teleop      WAITING' in out


def test_deprecated_profile_is_still_validated(tmp_path):
    config = copy_config(tmp_path)
    sim = config / 'profiles' / 'sim.yaml'
    text = sim.read_text(encoding='utf-8').replace('status: active', 'status: deprecated', 1)
    sim.write_text(text + '\nlimits:\n  max_linear_mps: fast\n', encoding='utf-8')
    code, out = run(config)
    assert code == 1, out
    assert 'profile  sim' in out and 'DEFECT' in out


def test_unparsable_yaml_fails(tmp_path):
    config = copy_config(tmp_path)
    (config / 'sites' / 'lab' / 'site.yaml').write_text('site: [unclosed\n', encoding='utf-8')
    code, out = run(config)
    assert code == 1, out
    assert 'site     lab' in out and 'does not load' in out


def test_empty_config_dir_fails(tmp_path):
    code, out = run(tmp_path)
    assert code == 1, out
