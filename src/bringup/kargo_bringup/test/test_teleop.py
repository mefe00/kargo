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

"""Test the deadman gate without DDS or input hardware."""

from pathlib import Path
import runpy

from geometry_msgs.msg import TwistStamped
from kargo_config import load_validated
from kargo_config.params import motion_arbiter_params
import pytest
from rclpy.time import Time
from sensor_msgs.msg import Joy
import yaml

_module = runpy.run_path(str(Path(__file__).parents[1] / 'scripts/teleop_gate.py'))
Gate, keyboard_axes = _module['Gate'], _module['keyboard_axes']

NOW = 2_000_000_000
CONFIG = yaml.safe_load((Path(__file__).parents[1] / 'config/teleop.yaml').read_text())
LIMITS = motion_arbiter_params(load_validated('sim', 'teleop').profile.data)


def sample(enabled=1, stamp=NOW):
    msg = Joy(axes=[-1.0, 1.0], buttons=[0, 0, 0, 0, enabled])
    msg.header.stamp = Time(nanoseconds=stamp).to_msg()
    return msg


def response(msg):
    out = TwistStamped(header=msg.header)
    out.twist.linear.x = LIMITS['teleop_max_linear_mps']
    out.twist.angular.z = -LIMITS['max_angular_rps']
    return out


@pytest.fixture
def gate():
    return Gate(CONFIG, LIMITS)


def test_release_invalidates_inflight_and_requires_initial_release(gate):
    assert not gate.accept(sample(), NOW)
    assert not gate.accept(sample(0, NOW + 1), NOW + 1)
    msg = sample(stamp=NOW + 2)
    assert gate.accept(msg, NOW + 2)
    assert not gate.accept(sample(0, NOW + 3), NOW + 3)
    assert not gate.check(response(msg), NOW + 4)


@pytest.mark.parametrize('value', [float('nan'), float('inf'), -1.1, 1.1])
def test_bad_axis(gate, value):
    gate.accept(sample(0, NOW - 1), NOW)
    msg = sample()
    msg.axes[0] = value
    assert not gate.accept(msg, NOW)
    assert not gate.accept(sample(stamp=NOW + 1), NOW + 1)


@pytest.mark.parametrize('stamp', [0, NOW - 500_000_000, NOW + 1, NOW - 1])
def test_bad_time(gate, stamp):
    gate.accept(sample(0, NOW - 1), NOW)
    assert not gate.accept(sample(stamp=stamp), NOW)


def test_feedback_must_match_current_command_once(gate):
    gate.accept(sample(0, NOW - 1), NOW)
    msg = sample()
    assert gate.accept(msg, NOW)
    assert gate.check(response(msg), NOW)
    assert not gate.check(response(msg), NOW)


@pytest.mark.parametrize('fault', ['overspeed', 'nan', 'wrong_sign', 'late', 'stamp'])
def test_invalid_response(gate, fault):
    gate.accept(sample(0, NOW - 1), NOW)
    msg = sample()
    gate.accept(msg, NOW)
    result = response(msg)
    if fault == 'overspeed':
        result.twist.linear.x += 0.01
    if fault == 'nan':
        result.twist.linear.x = float('nan')
    if fault == 'wrong_sign':
        result.twist.angular.z *= -1
    if fault == 'stamp':
        result.header.stamp = Time(nanoseconds=NOW - 1).to_msg()
    assert not gate.check(result, NOW + (500_000_000 if fault == 'late' else 0))


def test_keyboard():
    assert keyboard_axes(set()) == (False, 0.0, 0.0)
    assert keyboard_axes({'KEY_W'}) == (False, 1.0, 0.0)
    assert keyboard_axes({'KEY_SPACE', 'KEY_S', 'KEY_A'}) == (True, -1.0, 1.0)


def test_converter_uses_its_own_clock(gate):
    gate.accept(sample(0, NOW - 1), NOW)
    msg = sample()
    gate.accept(msg, NOW)
    result = response(msg)
    result.header.stamp = Time(nanoseconds=NOW + 100).to_msg()
    assert gate.check(result, NOW + 200)


def test_reconnect_held_is_denied(gate):
    gate.accept(sample(0, NOW - 1), NOW)
    assert not gate.accept(sample(stamp=NOW + gate.timeout), NOW + gate.timeout)


def test_startup_release_requests_no_stop(gate):
    assert not gate.accept(sample(0, NOW), NOW)
    assert not gate.accept(sample(0, NOW + 1), NOW + 1)
    assert not gate.take_stop()


def test_release_after_motion_requests_one_stop(gate):
    gate.accept(sample(0, NOW - 1), NOW)
    assert gate.accept(sample(stamp=NOW), NOW)
    assert not gate.take_stop()
    assert not gate.accept(sample(0, NOW + 1), NOW + 1)
    assert gate.take_stop()
    assert not gate.take_stop()
    assert not gate.accept(sample(0, NOW + 2), NOW + 2)
    assert not gate.take_stop()


@pytest.mark.parametrize('fault', ['nan', 'stale', 'button', 'duplicate', 'reordered'])
def test_bad_input_during_motion_requests_stop(gate, fault):
    gate.accept(sample(0, NOW - 1), NOW)
    assert gate.accept(sample(stamp=NOW), NOW)
    msg = sample(stamp=NOW + 1)
    now = NOW + 1
    if fault == 'nan':
        msg.axes[0] = float('nan')
    if fault == 'stale':
        now += gate.timeout
    if fault == 'button':
        msg.buttons[4] = 2
    if fault == 'duplicate':
        msg.header.stamp = Time(nanoseconds=NOW).to_msg()
    if fault == 'reordered':
        msg.header.stamp = Time(nanoseconds=NOW - 1).to_msg()
    assert not gate.accept(msg, now)
    assert gate.take_stop()


def test_concurrent_launch_rejected(tmp_path):
    launch = Path(__file__).parents[1] / 'launch/teleop.launch.py'
    reserve = runpy.run_path(str(launch))['_reserve']
    reserve(tmp_path)
    with pytest.raises(BlockingIOError):
        reserve(tmp_path)
