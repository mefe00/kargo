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

"""Contract test: kargo_common_py.qos presets match contracts/qos_profiles.yaml."""

import os
from pathlib import Path

from kargo_common_py import qos
import pytest
from rclpy.qos import DurabilityPolicy, HistoryPolicy, ReliabilityPolicy
import yaml

CONTRACTS_DIR = Path(
    os.environ.get('KARGO_CONTRACTS_DIR', Path(__file__).resolve().parents[4] / 'contracts')
)
RELIABILITY = {
    'best_effort': ReliabilityPolicy.BEST_EFFORT,
    'reliable': ReliabilityPolicy.RELIABLE,
}
DURABILITY = {
    'volatile': DurabilityPolicy.VOLATILE,
    'transient_local': DurabilityPolicy.TRANSIENT_LOCAL,
}
HISTORY = {'keep_last': HistoryPolicy.KEEP_LAST, 'keep_all': HistoryPolicy.KEEP_ALL}


def contract_presets():
    data = yaml.safe_load((CONTRACTS_DIR / 'qos_profiles.yaml').read_text(encoding='utf-8'))
    return data['presets']


def test_same_preset_names_as_contract():
    assert set(qos.PRESETS) == set(contract_presets())


@pytest.mark.parametrize('name', sorted(contract_presets()))
def test_preset_matches_contract(name):
    spec = contract_presets()[name]
    profile = qos.PRESETS[name]()
    assert profile.reliability == RELIABILITY[spec['reliability']]
    assert profile.durability == DURABILITY[spec['durability']]
    assert profile.history == HISTORY[spec['history']]
    assert profile.depth == spec['depth']
