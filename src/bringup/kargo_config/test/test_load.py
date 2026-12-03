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

"""Loading files, schema checks, draft rejection and the launch-time entry point."""

from kargo_config import (
    ConfigError,
    load_profile,
    load_site,
    load_validated,
    MODES,
    validate_profile,
)
from kargo_config.loader import available_profiles, available_sites
from profile_helpers import copy_config, error_paths, load, modified, PACKAGE_DIR, warning_paths
import pytest


def test_every_profile_and_site_loads():
    assert set(available_profiles(PACKAGE_DIR)) >= {'dev_proto_v0', 'sim', 'ecu_v1'}
    assert set(available_sites(PACKAGE_DIR)) >= {'lab', 'sim_campus', 'marmara_maltepe'}
    for profile_id in available_profiles(PACKAGE_DIR):
        assert load_profile(profile_id, PACKAGE_DIR).id == profile_id
    for site_id in available_sites(PACKAGE_DIR):
        assert load_site(site_id, PACKAGE_DIR).id == site_id


def test_active_profiles_match_the_schema_without_warnings():
    # Schema problems (unknown keys, wrong types) show up even when no mode needs the field.
    for profile_id in ('dev_proto_v0', 'sim'):
        for mode in MODES:
            report = validate_profile(load(profile_id), mode)
            assert not report.warnings, report.render()
            # Only "not there yet" errors (TBD, unflashed firmware, planned E-stop) may remain.
            assert not report.defects, report.render()


def test_unknown_profile_lists_the_available_ones():
    with pytest.raises(ConfigError, match=r"profile 'nope' not found .*available: .*sim"):
        load_profile('nope', PACKAGE_DIR)


@pytest.mark.parametrize('bad_id', ['../profiles/sim', 'Sim', '', 'a/b'])
def test_ids_cannot_escape_the_directory(bad_id):
    with pytest.raises(ConfigError, match='invalid profile id'):
        load_profile(bad_id, PACKAGE_DIR)


def test_duplicate_yaml_key_is_rejected(tmp_path):
    config = copy_config(tmp_path)
    (config / 'profiles' / 'dup.yaml').write_text(
        'profile: {id: dup, status: active}\nlimits:\n  max_linear_mps: 0.6\n'
        '  max_linear_mps: 6.0\n',
        encoding='utf-8',
    )
    with pytest.raises(ConfigError, match="duplicate key 'max_linear_mps'"):
        load_profile('dup', config)


def test_non_mapping_file_is_rejected(tmp_path):
    config = copy_config(tmp_path)
    (config / 'profiles' / 'list.yaml').write_text('- 1\n- 2\n', encoding='utf-8')
    with pytest.raises(ConfigError, match='top level must be a mapping'):
        load_profile('list', config)


@pytest.mark.parametrize('mode', MODES)
def test_draft_profile_is_rejected_in_every_mode(mode):
    report = validate_profile(load('ecu_v1'), mode)
    assert not report.ok
    draft = [i for i in report.errors if i.path == 'profile.status']
    assert draft and 'draft' in draft[0].message


def test_unknown_key_is_a_warning_not_a_silent_pass():
    sim = modified(load('sim'), {'mechanics.wheel_radius': 0.08})  # typo: missing _m
    report = validate_profile(sim, 'bench')
    assert report.ok
    assert 'mechanics.wheel_radius' in warning_paths(report)


def test_wrong_type_is_an_error_with_the_field_path():
    sim = modified(load('sim'), {'limits.max_linear_mps': 'fast', 'drive.control_rate_hz': 0})
    report = validate_profile(sim, 'bench')
    assert {'limits.max_linear_mps', 'drive.control_rate_hz'} <= error_paths(report)


def test_profile_id_must_match_the_file_name():
    report = validate_profile(modified(load('sim'), {'profile.id': 'dev_proto_v0'}), 'bench')
    assert 'profile.id' in error_paths(report)


def test_unknown_mode_is_rejected():
    with pytest.raises(ConfigError, match="unknown mode 'drive'"):
        validate_profile(load('sim'), 'drive')


def test_load_validated_returns_config_for_a_good_combination():
    config = load_validated('sim', 'teleop', 'sim_campus', PACKAGE_DIR)
    assert config.profile.id == 'sim' and config.site.id == 'sim_campus'
    assert config.report.ok


def test_load_validated_raises_with_every_error_path():
    with pytest.raises(ConfigError) as caught:
        load_validated('dev_proto_v0', 'bench', None, PACKAGE_DIR)
    message = str(caught.value)
    assert "configuration rejected: profile 'dev_proto_v0', mode 'bench'" in message
    for path in (
        'drive.firmware.flashed',
        'safety.estop.sense_gpio_chip',
        'safety.estop.sense_line',
    ):
        assert path in message
    assert error_paths(caught.value.report) >= {'safety.estop.sense_gpio_chip'}
