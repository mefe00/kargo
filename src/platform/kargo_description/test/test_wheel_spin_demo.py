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

"""Unit tests of the wheel spin demo's angle math (the node itself runs in the launch test)."""

import importlib.util
import math
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'wheel_spin_demo.py'


def _load():
    spec = importlib.util.spec_from_file_location('wheel_spin_demo', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


demo = _load()


def test_angle_grows_forward_at_the_given_rate():
    assert demo.wheel_angle(1.0, 0.5) == pytest.approx(0.5)
    assert demo.wheel_angle(2.0, 0.5) > demo.wheel_angle(1.0, 0.5)  # positive = rolling forward


def test_angle_stays_wrapped_for_long_runs():
    for elapsed in (0.0, 3.0, 7.0, 1e5):
        angle = demo.wheel_angle(elapsed, 1.3)
        assert -math.pi <= angle <= math.pi


def test_negative_rate_turns_backwards():
    assert demo.wheel_angle(1.0, -0.5) == pytest.approx(-0.5)
