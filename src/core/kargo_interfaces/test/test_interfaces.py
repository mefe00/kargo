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

"""Tests for kargo_interfaces (T-003): types exist, follow the IDL rules and match the contract."""

from collections import defaultdict
import importlib
import os
from pathlib import Path
import re

import pytest
import yaml

PKG_DIR = Path(__file__).resolve().parents[1]
CONTRACTS_DIR = Path(os.environ.get('KARGO_CONTRACTS_DIR', PKG_DIR.parents[2] / 'contracts'))

# docs/04 §5. Must match CMakeLists.txt; test_idl_files_match_expected guards drift.
EXPECTED = {
    'msg': [
        'CompartmentState',
        'Credential',
        'DeliveryStatus',
        'KeyEvent',
        'MotorState',
        'MotorStateArray',
        'SafetyEvent',
        'SafetyState',
        'SpeedLimitRequest',
        'SystemState',
    ],
    'srv': ['RequestCompartmentOpen', 'SetExpectedCredential', 'SetSystemMode'],
    'action': ['ExecuteDelivery', 'GoToStation'],
}
ALL_TYPES = [(kind, name) for kind, names in EXPECTED.items() for name in names]

# Constant groups that are bit fields, not enums: zero means "no flag set".
BIT_FIELD_PREFIXES = {'ERROR'}
# Zero-valued enum constants must be named *_UNKNOWN, except these (already "no motion").
ZERO_NAME_EXCEPTIONS = {'MODE_BOOT'}

CONSTANT_RE = re.compile(r'^(?P<type>\S+)\s+(?P<name>[A-Z][A-Z0-9_]*)\s*=\s*(?P<value>[^\s#]+)')


def load_type(kind, name):
    return getattr(importlib.import_module(f'kargo_interfaces.{kind}'), name)


def idl_path(kind, name):
    return PKG_DIR / kind / f'{name}.{kind}'


def idl_sections(path):
    """Yield (line_number, stripped line) for non-comment lines; separators come as '---'."""
    for number, raw in enumerate(path.read_text(encoding='utf-8').splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        yield number, line


@pytest.mark.parametrize(('kind', 'name'), ALL_TYPES)
def test_type_imports_and_instantiates(kind, name):
    interface = load_type(kind, name)
    if kind == 'msg':
        interface()
    elif kind == 'srv':
        interface.Request()
        interface.Response()
    else:
        interface.Goal()
        interface.Result()
        interface.Feedback()


def test_idl_files_match_expected():
    for kind, names in EXPECTED.items():
        found = sorted(p.stem for p in (PKG_DIR / kind).glob(f'*.{kind}'))
        assert found == sorted(names), f'{kind}/ files differ from EXPECTED'


@pytest.mark.parametrize(('kind', 'name'), ALL_TYPES)
def test_fields_commented_and_constants_uint8(kind, name):
    problems = []
    for number, line in idl_sections(idl_path(kind, name)):
        if line == '---':
            continue
        if '#' not in line:
            problems.append(f'line {number}: no comment (meaning/unit): {line}')
        constant = CONSTANT_RE.match(line)
        if constant and constant['type'] != 'uint8':
            problems.append(f'line {number}: constant is not uint8: {line}')
    assert not problems, '\n'.join(problems)


@pytest.mark.parametrize(('kind', 'name'), ALL_TYPES)
def test_enum_zero_means_unknown(kind, name):
    """Every enum group has a zero value, so an unfilled field never means a real state."""
    section = 0
    groups = defaultdict(dict)
    for _, line in idl_sections(idl_path(kind, name)):
        if line == '---':
            section += 1
            continue
        constant = CONSTANT_RE.match(line)
        if constant:
            prefix = constant['name'].split('_', 1)[0]
            groups[(section, prefix)][constant['name']] = int(constant['value'])
    for (_, prefix), values in groups.items():
        if prefix in BIT_FIELD_PREFIXES:
            continue
        zero_names = [n for n, v in values.items() if v == 0]
        assert zero_names, f'{name}: enum group {prefix}_* has no zero value'
        for zero_name in zero_names:
            assert zero_name.endswith('_UNKNOWN') or zero_name in ZERO_NAME_EXCEPTIONS, (
                f'{name}: zero value {zero_name} must be *_UNKNOWN (an unfilled field is unknown)'
            )


def test_safety_state_defaults_to_unknown():
    safety_state = load_type('msg', 'SafetyState')
    assert safety_state.LEVEL_UNKNOWN == 0
    assert safety_state().level == safety_state.LEVEL_UNKNOWN
    allowed_motion = {safety_state.LEVEL_OK, safety_state.LEVEL_SLOW}
    assert safety_state.LEVEL_UNKNOWN not in allowed_motion
    # min() with the default cap stops the vehicle; "no cap" must be written as +inf.
    assert safety_state().speed_limit == 0.0


def test_system_state_defaults_to_boot():
    system_state = load_type('msg', 'SystemState')
    assert system_state().mode == system_state.MODE_BOOT == 0


def test_unfilled_speed_limit_request_is_invalid():
    """Zero validity and zero stamp mark the request invalid, so it can never cancel a limit."""
    request = load_type('msg', 'SpeedLimitRequest')()
    assert (request.validity.sec, request.validity.nanosec) == (0, 0)
    assert (request.header.stamp.sec, request.header.stamp.nanosec) == (0, 0)


def test_unfilled_motor_state_is_not_measured():
    motor_state = load_type('msg', 'MotorState')()
    assert motor_state.feedback_valid is False
    assert (motor_state.last_feedback.sec, motor_state.last_feedback.nanosec) == (0, 0)


def test_contract_types_exist():
    contract = yaml.safe_load((CONTRACTS_DIR / 'topics.yaml').read_text(encoding='utf-8'))
    referenced = {
        entry['type']
        for group in ('topics', 'services', 'actions')
        for entry in contract.get(group, [])
        if entry['type'].startswith('kargo_interfaces/')
    }
    assert referenced, 'no kargo_interfaces type found in contracts/topics.yaml'
    for full_name in sorted(referenced):
        _, kind, name = full_name.split('/')
        assert (kind, name) in ALL_TYPES, f'{full_name} is in the contract but not in EXPECTED'
        load_type(kind, name)
