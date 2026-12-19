#!/usr/bin/env python3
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

from unittest.mock import MagicMock, patch

import pytest

from tools.diag import rplidar_link_check as link
from tools.diag.sensor_check import Stream


def test_rates_and_trailing_gap():
    data = Stream('lidar_link', 4, 0.5, 0)
    for index in range(1, 5):
        data.observe(index / 8, 'lidar_link', index)
    assert data.result(0, 0.99)[2]
    assert not data.result(0, 1)[2]


def test_missing_and_slow():
    data = Stream('imu_link', 100, 0.3, 0)
    assert not data.result(0, 0.2)[2]
    data.observe(0.1, 'imu_link', 1)
    assert not data.result(0, 0.2)[2]


@pytest.mark.parametrize('frame, stamp', [('wrong', 2), ('imu', 0), ('imu', 1)])
def test_invalid_does_not_refresh(frame, stamp):
    data = Stream('imu', 1, 1, 0)
    data.observe(0.1, 'imu', 1)
    data.observe(0.2, frame, stamp)
    assert data.last == 0.1
    assert not data.result(0, 0.3)[2]


def test_gap_in_middle():
    data = Stream('scan', 2, 0.5, 0)
    data.observe(0.1, 'scan', 1)
    data.observe(0.8, 'scan', 2)
    assert not data.result(0, 1)[2]


def test_poll_rate(monkeypatch):
    now = 0.0
    sent = []

    def advance(seconds):
        nonlocal now
        now += seconds

    def request(*args):
        sent.append(now)
        advance(0.03 if len(sent) % 2 else 0.16)
        return link.SYNC + bytes(8)

    monkeypatch.setattr(link, 'request', request)
    with patch.object(link, 'time') as clock:
        clock.monotonic.side_effect = lambda: now
        clock.sleep.side_effect = advance
        assert link.phase(MagicMock(), True, 0.95) == 1
    assert len(sent) == 5
    assert [t - sent[0] for t in sent] == pytest.approx([0, 0.2, 0.4, 0.6, 0.8])


def test_interruption_stops_motor(monkeypatch):
    port = MagicMock()
    monkeypatch.setattr(link.sys, 'argv', ['check', 'mock'])
    monkeypatch.setattr(link.serial, 'Serial', lambda *args, **kwargs: port)
    monkeypatch.setattr(link, 'identity', lambda ser: 'mock')

    def interrupt(ser, motor_on, seconds):
        ser.dtr = not motor_on
        if motor_on:
            raise KeyboardInterrupt
        return 1.0

    monkeypatch.setattr(link, 'phase', interrupt)
    with patch.object(link, 'time'), pytest.raises(KeyboardInterrupt):
        link.main()
    assert port.__enter__.return_value.dtr is True
