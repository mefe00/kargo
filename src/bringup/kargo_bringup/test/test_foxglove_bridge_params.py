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

"""foxglove_bridge stays read-only, local and PIN-free (ADR-0009, docs/05 section 5)."""

import ipaddress
import os
from pathlib import Path
import re

from ament_index_python.packages import get_package_share_directory
import pytest
import yaml

CONTRACTS_DIR = Path(
    os.environ.get('KARGO_CONTRACTS_DIR', Path(__file__).resolve().parents[4] / 'contracts')
)
PARAMS_FILE = Path(get_package_share_directory('kargo_config')) / 'params' / 'foxglove_bridge.yaml'
WRITE_CAPABILITIES = {'clientPublish', 'parameters', 'parametersSubscribe', 'services'}
# Message types that carry PIN digits in clear text (Credential.msg, KeyEvent.msg).
SECRET_TYPES = {'kargo_interfaces/msg/Credential', 'kargo_interfaces/msg/KeyEvent'}


@pytest.fixture(scope='module')
def params():
    return yaml.safe_load(PARAMS_FILE.read_text(encoding='utf-8'))['/**']['ros__parameters']


@pytest.fixture(scope='module')
def topics():
    contract = yaml.safe_load((CONTRACTS_DIR / 'topics.yaml').read_text(encoding='utf-8'))
    return contract['topics']


def _allowed(patterns, name):
    # foxglove_bridge matches whole names (std::regex_match), like re.fullmatch.
    return any(re.fullmatch(pattern, name) for pattern in patterns)


def test_bridge_listens_on_loopback_only(params):
    assert ipaddress.ip_address(params['address']).is_loopback
    assert params['remote_access'] is False


def test_bridge_has_no_write_capability(params):
    assert set(params['capabilities']) <= {'connectionGraph', 'assets'}
    assert not set(params['capabilities']) & WRITE_CAPABILITIES


def test_pin_topics_never_reach_the_bridge(params, topics):
    secret = [t['name'] for t in topics if t['type'] in SECRET_TYPES]
    assert secret, 'expected PIN-carrying topics in contracts/topics.yaml'
    for name in secret:
        assert not _allowed(params['topic_whitelist'], name), name


def test_hidden_introspection_topics_never_reach_the_bridge(params):
    assert params['include_hidden'] is False
    for name in (
        '/compartment/set_expected_credential/_service_event',
        '/mission/execute_delivery/_action/send_goal/_service_event',
        '/access/anything_new',
        '/hmi/keypad/raw',
    ):
        assert not _allowed(params['topic_whitelist'], name), name


def test_assets_are_limited_to_package_models(params):
    patterns = params['asset_uri_allowlist']
    assert _allowed(patterns, 'package://kargo_description/meshes/body.stl')
    for uri in (
        'package://kargo_config/profiles/dev_proto_v0.yaml',
        'package://kargo_config/../../../etc/passwd.urdf',
        'file:///etc/passwd',
        'https://example.com/robot.urdf',
    ):
        assert not _allowed(patterns, uri), uri


def test_every_other_contract_topic_is_visible(params, topics):
    visible = [t['name'] for t in topics if t['type'] not in SECRET_TYPES]
    for name in (*visible, '/tf', '/tf_static'):
        assert _allowed(params['topic_whitelist'], name), name


def test_client_side_whitelists_match_nothing(params):
    for key in ('client_topic_whitelist', 'service_whitelist', 'param_whitelist'):
        for probe in ('/cmd_vel/teleop', '/platform/cmd_vel', '/system/set_mode', 'use_sim_time'):
            assert not _allowed(params[key], probe), (key, probe)
