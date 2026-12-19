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

"""
RPLIDAR A1 serial link check without ROS (bench diagnostic for Q-14).

Reads the device identity, then polls GET_HEALTH at about 5 Hz with the motor stopped and
running (A1 USB adapter: DTR high stops the motor). A healthy link answers every poll in both
phases. Usage:

    python3 tools/diag/rplidar_link_check.py /dev/ttyUSB0 [--seconds 8]

Needs python3-serial and membership in the dialout group. Exit code 0 when both phases reach
at least 95 % answers, 1 otherwise.
"""

import argparse
import math
import sys
import time

import serial

BAUD_A1 = 115200
SYNC = b'\xa5\x5a'
REQ_STOP = b'\xa5\x25'
REQ_GET_INFO = b'\xa5\x50'
REQ_GET_HEALTH = b'\xa5\x52'
PASS_RATIO = 0.95
POLL_S = 0.2


def request(ser: serial.Serial, req: bytes, size: int, wait_s: float) -> bytes:
    ser.reset_input_buffer()
    ser.write(req)
    ser.flush()
    data = b''
    end = time.monotonic() + wait_s
    while time.monotonic() < end and len(data) < size:
        data += ser.read(size - len(data))
    return data


def identity(ser: serial.Serial) -> str:
    data = request(ser, REQ_GET_INFO, 27, 0.5)
    if len(data) != 27 or data[:2] != SYNC:
        return 'no answer to GET_INFO'
    p = data[7:]
    return f'model=0x{p[0]:02x} firmware={p[2]}.{p[1]:02d} hardware_rev={p[3]}'


def phase(ser: serial.Serial, motor_on: bool, seconds: float) -> float:
    ser.dtr = not motor_on
    time.sleep(3.0)  # let the motor reach (or leave) its speed
    ser.write(REQ_STOP)
    ser.flush()
    time.sleep(0.05)
    marks = ''
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        started = time.monotonic()
        data = request(ser, REQ_GET_HEALTH, 10, 0.15)
        marks += '#' if len(data) == 10 and data[:2] == SYNC else '.'
        time.sleep(max(0.0, started + POLL_S - time.monotonic()))
    ok = marks.count('#')
    label = 'motor ON ' if motor_on else 'motor OFF'
    print(f'{label}: {ok}/{len(marks)} answered  {marks}')
    return ok / len(marks) if marks else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('port', help='serial device, e.g. /dev/ttyUSB0 or /dev/kargo/lidar')
    parser.add_argument('--seconds', type=float, default=8.0, help='poll time per phase')
    args = parser.parse_args()

    if not math.isfinite(args.seconds) or args.seconds < POLL_S:
        parser.error('duration must allow at least one poll')

    with serial.Serial(args.port, BAUD_A1, timeout=0.02, exclusive=True) as ser:
        ser.dtr = True  # motor off while reading the identity
        time.sleep(1.0)
        print(f'identity: {identity(ser)}')
        try:
            off = phase(ser, motor_on=False, seconds=args.seconds)
            on = phase(ser, motor_on=True, seconds=args.seconds)
        finally:
            ser.dtr = True  # also stop on interruption

    healthy = off >= PASS_RATIO and on >= PASS_RATIO
    print(
        'RESULT: link OK'
        if healthy
        else 'RESULT: link UNRELIABLE (see Q-14 in docs/02_donanim.md)'
    )
    return 0 if healthy else 1


if __name__ == '__main__':
    sys.exit(main())
