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

"""`extends` resolution: deep merge, list replacement, null removal, chains and cycles."""

import copy
import textwrap

from kargo_config import ConfigError, deep_merge, load_profile, TBD
from profile_helpers import copy_config, load
import pytest


def test_nested_dicts_merge_key_by_key():
    base = {'a': {'b': {'c': 1, 'd': 2}, 'e': 3}, 'f': 4}
    override = {'a': {'b': {'c': 10}}}
    assert deep_merge(base, override) == {'a': {'b': {'c': 10, 'd': 2}, 'e': 3}, 'f': 4}


def test_lists_are_replaced_not_merged():
    base = {'boards': [{'name': 'front'}, {'name': 'rear'}], 'xs': [1, 2, 3]}
    assert deep_merge(base, {'boards': [], 'xs': [9]}) == {'boards': [], 'xs': [9]}


def test_null_removes_inherited_key():
    base = {'drive': {'firmware': {'variant': 'v7'}, 'boards': [1]}}
    assert deep_merge(base, {'drive': {'firmware': None}}) == {'drive': {'boards': [1]}}


def test_null_inside_new_mapping_means_absent():
    assert deep_merge({}, {'a': {'b': None, 'c': 1}}) == {'a': {'c': 1}}


def test_scalar_replaced_by_mapping_and_back():
    assert deep_merge({'a': 1}, {'a': {'b': 2}}) == {'a': {'b': 2}}
    assert deep_merge({'a': {'b': 2}}, {'a': 1}) == {'a': 1}


def test_inputs_are_not_mutated():
    base = {'a': {'b': [1, 2]}}
    override = {'a': {'c': {'d': 1}}}
    base_before, override_before = copy.deepcopy(base), copy.deepcopy(override)
    merged = deep_merge(base, override)
    merged['a']['b'].append(3)
    merged['a']['c']['d'] = 99
    assert base == base_before and override == override_before


def test_sim_profile_resolves_against_dev_proto():
    sim = load('sim')
    drive = sim.data['drive']
    assert 'extends' not in sim.data
    assert [s.id for s in sim.chain] == ['sim', 'dev_proto_v0']
    assert drive['hardware_plugin'] == 'gz_ros2_control/GazeboSimSystem'
    assert drive['boards'] == []  # list replaced
    assert 'firmware' not in drive  # firmware: null
    assert drive['control_rate_hz'] == 50  # inherited
    assert sim.data['limits'] == load('dev_proto_v0').data['limits']
    lock = sim.data['compartment']['lock']
    assert lock['backend'] == 'kargo_drivers/MockLock'
    assert lock['gpio_chip'] == TBD  # inherited, irrelevant for MockLock


def test_source_of_points_at_the_file_that_sets_the_value():
    sim = load('sim')
    assert sim.source_of(('drive', 'hardware_plugin')) == 'profiles/sim.yaml'
    assert sim.source_of(('limits', 'max_linear_mps')) == 'profiles/dev_proto_v0.yaml'
    assert sim.source_of(('nope',)) is None


def _write(config_dir, profile_id, body):
    text = textwrap.dedent(body)
    (config_dir / 'profiles' / f'{profile_id}.yaml').write_text(text, encoding='utf-8')


def test_three_level_chain(tmp_path):
    config = copy_config(tmp_path)
    _write(
        config,
        'base',
        """
        profile: {id: base, status: active}
        limits: {max_linear_mps: 1.0, max_angular_rps: 1.0}
        sensors: {range_sensors: [{name: a, type: tof}]}
        """,
    )
    _write(
        config,
        'middle',
        """
        extends: base
        profile: {id: middle}
        limits: {max_linear_mps: 0.5}
        """,
    )
    _write(
        config,
        'leaf',
        """
        extends: middle
        profile: {id: leaf}
        sensors: {range_sensors: []}
        """,
    )
    leaf = load_profile('leaf', config)
    assert [s.id for s in leaf.chain] == ['leaf', 'middle', 'base']
    assert leaf.data['limits'] == {'max_linear_mps': 0.5, 'max_angular_rps': 1.0}
    assert leaf.data['sensors']['range_sensors'] == []
    assert leaf.data['profile'] == {'id': 'leaf', 'status': 'active'}
    assert leaf.source_of(('limits', 'max_angular_rps')) == 'profiles/base.yaml'


def test_extends_cycle_is_rejected(tmp_path):
    config = copy_config(tmp_path)
    _write(config, 'one', 'extends: two\nprofile: {id: one, status: active}\n')
    _write(config, 'two', 'extends: one\nprofile: {id: two, status: active}\n')
    with pytest.raises(ConfigError, match='extends cycle: one -> two -> one'):
        load_profile('one', config)


def test_missing_parent_is_rejected(tmp_path):
    config = copy_config(tmp_path)
    _write(config, 'orphan', 'extends: ghost\nprofile: {id: orphan, status: active}\n')
    with pytest.raises(ConfigError, match="profile 'ghost' not found"):
        load_profile('orphan', config)


def test_extends_must_be_a_string(tmp_path):
    config = copy_config(tmp_path)
    _write(config, 'bad', 'extends: [sim]\nprofile: {id: bad, status: active}\n')
    with pytest.raises(ConfigError, match='extends must be a profile id'):
        load_profile('bad', config)
