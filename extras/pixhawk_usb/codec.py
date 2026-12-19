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

"""Decode common MAVLink v1/v2 packets without ROS or serial I/O."""

from collections import Counter
from collections.abc import Callable, Iterator
import math

from pymavlink.dialects.v20 import common as mav


def flu(x: float, y: float, z: float, scale: float) -> tuple[float, float, float]:
    return float(x * scale), float(-y * scale), float(-z * scale)


def measurements(m: object) -> Iterator[tuple[str, tuple]]:
    kind = m.get_type()
    if kind == 'GPS_RAW_INT':
        fix = m.fix_type
        if not (2 <= fix <= 8 and abs(m.lat) <= 900000000 and abs(m.lon) <= 1800000000):
            yield 'fix', (False, math.nan, math.nan, math.nan)
            return
        # Extension zero is ambiguous with an absent MAVLink 2 field.
        alt = m.alt_ellipsoid / 1000 if fix >= 3 and m.alt_ellipsoid else math.nan
        yield 'fix', (True, m.lat / 1e7, m.lon / 1e7, alt)
        if fix >= 3:
            yield 'altitude_msl', (m.alt / 1000,)
        return
    if kind == 'SCALED_PRESSURE':
        if math.isfinite(m.press_abs) and m.press_abs > 0:
            yield 'pressure', (m.press_abs * 100.0,)
        yield 'temperature', (m.temperature / 100,)
        return
    high = kind == 'HIGHRES_IMU'
    if not high and kind != 'SCALED_IMU':
        return
    if high and m.id != 0:
        return
    flags = m.fields_updated if high else 0x1FF
    if flags & 0x3F == 0x3F:
        acc = flu(m.xacc, m.yacc, m.zacc, 1.0 if high else 0.00980665)
        gyro = flu(m.xgyro, m.ygyro, m.zgyro, 1.0 if high else 0.001)
        if all(map(math.isfinite, acc + gyro)):
            yield 'imu', acc + gyro
    if flags & 0x1C0 == 0x1C0:
        mag = flu(m.xmag, m.ymag, m.zmag, 1e-4 if high else 1e-7)
        if all(map(math.isfinite, mag)) and any(mag):
            yield 'magnetic_field', mag
    if high and flags & 0x200 and math.isfinite(m.abs_pressure) and m.abs_pressure > 0:
        yield 'pressure', (m.abs_pressure * 100.0,)
    if high and flags & 0x1000 and math.isfinite(m.temperature):
        yield 'temperature', (float(m.temperature),)


class Decoder:
    def __init__(
        self, system: int, component: int, on_packet: Callable[[bytes], None] | None = None
    ) -> None:
        self.parser = mav.MAVLink(None)
        self.parser.robust_parsing = True
        self.on_packet = on_packet
        self.source = (system, component)
        self.counts = Counter()
        self.last = {}
        self.preferred = set()

    def feed(self, chunk: bytes) -> Iterator[tuple[str, tuple]]:
        for msg in self.parser.parse_buffer(chunk) or ():
            name = msg.get_type()
            if name == 'BAD_DATA':
                self.counts['bad'] += 1
                continue
            if (msg.get_srcSystem(), msg.get_srcComponent()) != self.source:
                self.counts['other_source'] += 1
                continue
            self.counts[name] += 1
            if name not in (
                'HIGHRES_IMU',
                'SCALED_IMU',
                'GPS_RAW_INT',
                'SCALED_PRESSURE',
                'RAW_IMU',
            ):
                continue
            if self.on_packet:
                self.on_packet(bytes(msg.get_msgbuf()))
            if name == 'RAW_IMU':
                continue
            if name == 'HIGHRES_IMU' and msg.id != 0:
                continue
            stamp = getattr(msg, 'time_usec', getattr(msg, 'time_boot_ms', 0))
            if stamp <= self.last.get(name, -1):
                self.counts['old'] += 1
                continue
            self.last[name] = stamp
            for key, values in measurements(msg):
                # Once high resolution is present do not interleave the scaled stream.
                if name == 'HIGHRES_IMU':
                    self.preferred.add(key)
                elif key in self.preferred:
                    continue
                yield key, values
