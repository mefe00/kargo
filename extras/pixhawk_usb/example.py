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

"""Emit synthetic sensor data to stdout only. This script never opens a device."""

import sys
import time

from pymavlink.dialects.v20 import common as mav


def main() -> None:
    stream = mav.MAVLink(sys.stdout.buffer, srcSystem=1, srcComponent=1)
    start = time.monotonic()
    for i in range(1000):
        time.sleep(max(0, start + i / 100 - time.monotonic()))
        usec = (i + 1) * 10000
        # Stationary on a level surface in forward/right/down body axes.
        flags = 0x3F
        if i % 5 == 0:
            flags |= 0x1C0 | 0x200 | 0x1000
        stream.highres_imu_send(
            usec, 0, 0, -9.80665, 0, 0, 0, 0.21, 0.02, 0.4, 1013.25, 0, 0, 22, flags
        )
        if i % 20 == 0:
            stream.gps_raw_int_send(
                usec, 3, 410000000, 290000000, 20000, 100, 100, 0, 65535, 10, 55000
            )
        sys.stdout.buffer.flush()


if __name__ == '__main__':
    if sys.stdout.isatty():
        raise SystemExit('Redirect binary output to a file')
    main()
