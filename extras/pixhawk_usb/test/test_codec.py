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

import math

from codec import Decoder, mav
import pytest

V1 = bytes.fromhex('fe160001011a2a0000000a00140018fc0100020003000400050006008148')
V2 = bytes.fromhex('fd1500000001011a00002a0000000a00140018fc01000200030004000500060c17')
P = mav.MAVLink(None, srcSystem=1, srcComponent=1)


@pytest.mark.parametrize('wire', [V1, V2])
def test_every_split(wire):
    for i in range(len(wire) + 1):
        decoder = Decoder(1, 1)
        out = dict([*decoder.feed(wire[:i]), *decoder.feed(wire[i:])])
        assert out['imu'] == pytest.approx((0.0980665, -0.196133, 9.80665, 0.001, -0.002, -0.003))
        assert out['magnetic_field'] == pytest.approx((4e-7, -5e-7, -6e-7))


def test_noise_crc_and_duplicate():
    decoder = Decoder(1, 1)
    bad = V2[:-1] + bytes([V2[-1] ^ 1])
    assert not list(decoder.feed(b'garbage' + bad))
    assert len(list(decoder.feed(V2 + V2))) == 2
    assert decoder.counts['bad'] and decoder.counts['old'] == 1
    assert not list(Decoder(2, 1).feed(V2))


def high(t=1, flags=0x1FFF, z=-9.81):
    return P.highres_imu_encode(
        t, 1, 2, z, 0.1, 0.2, 0.3, 1, 2, 3, 1013.25, 0, 5, 21.5, flags
    ).pack(P)


def test_highres_and_priority():
    d = Decoder(1, 1)
    out = dict(d.feed(high()))
    assert out['imu'] == pytest.approx((1, -2, 9.81, 0.1, -0.2, -0.3))
    assert out['pressure'] == (101325.0,)
    assert out['temperature'] == (21.5,)
    assert out['magnetic_field'] == pytest.approx((1e-4, -2e-4, -3e-4))
    assert not list(d.feed(V2))
    assert 'imu' not in dict(d.feed(high(2, z=math.nan)))
    assert set(dict(d.feed(high(3, 0x200)))) == {'pressure'}


def test_scaled_pressure():
    packet = P.scaled_pressure_encode(99, 1000, 0, -125).pack(P)
    assert dict(Decoder(1, 1).feed(packet)) == {'pressure': (100000.0,), 'temperature': (-1.25,)}


@pytest.mark.parametrize(
    'fix,lat,valid',
    [(1, 410000000, False), (3, 910000000, False), (3, 410000000, True), (2, 410000000, True)],
)
def test_gps(fix, lat, valid):
    msg = P.gps_raw_int_encode(1, fix, lat, 290000000, 20000, 0, 0, 0, 0, 9, 55000)
    out = dict(Decoder(1, 1).feed(msg.pack(P)))
    assert out['fix'][0] is valid
    if not valid:
        assert all(math.isnan(v) for v in out['fix'][1:])
    elif fix == 3:
        assert out['fix'] == (True, 41.0, 29.0, 55.0)
        assert out['altitude_msl'] == (20.0,)
    else:
        assert math.isnan(out['fix'][3])
        assert 'altitude_msl' not in out


def test_absent_ellipsoid_is_unknown():
    packet = P.gps_raw_int_encode(1, 3, 0, 0, 20000, 0, 0, 0, 0, 9).pack(P)
    assert math.isnan(dict(Decoder(1, 1).feed(packet))['fix'][3])


def test_raw_counts_preserved_without_guessing_scale():
    packets = []
    d = Decoder(1, 1, packets.append)
    msg = P.raw_imu_encode(123, 1, 2, 3, 4, 5, 6, 7, 8, 9)
    wire = bytes(msg.pack(P))
    assert not list(d.feed(wire))
    assert packets == [wire]
    assert d.counts['RAW_IMU'] == 1


def test_batched_high_rate_packets():
    packets = b''.join(high(t) for t in range(1, 1001))
    d = Decoder(1, 1)
    out = []
    for i in range(0, len(packets), 137):
        out.extend(d.feed(packets[i : i + 137]))
    assert len(out) == 4000
    assert d.counts['HIGHRES_IMU'] == 1000
