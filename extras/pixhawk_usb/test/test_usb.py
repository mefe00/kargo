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

import os
import pty
import select
import time

from codec import mav
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from kargo_common_py.qos import sensor_imu
import rclpy
from receiver import Receiver, TYPES
from std_msgs.msg import UInt8MultiArray


def test_hotplug(tmp_path):
    path = tmp_path / 'serial'
    cfg = {
        'port': str(path),
        'baud': 115200,
        'system_id': 1,
        'component_id': 1,
        'imu_frame': 'pix_imu',
        'gps_frame': 'pix_gps',
        'retry_s': 0.05,
        'stale_s': 0.5,
    }
    rclpy.init()
    node = Receiver(cfg)
    seen = {k: [] for k in TYPES}
    for key, typ in TYPES.items():
        node.create_subscription(typ, '~/' + key, seen[key].append, sensor_imu())
    raw = []
    node.create_subscription(UInt8MultiArray, '~/mavlink_sensor_packet', raw.append, sensor_imu())
    states = []
    node.create_subscription(DiagnosticArray, '~/diagnostics', states.append, 1)

    def wait(condition):
        end = time.monotonic() + 4
        while not condition():
            assert time.monotonic() < end
            rclpy.spin_once(node, timeout_sec=0.02)

    def state():
        return states[-1].status[0].level if states else None

    try:
        wait(lambda: state() == DiagnosticStatus.ERROR)
        for cycle in (1, 2):
            master, slave = pty.openpty()
            try:
                path.symlink_to(os.ttyname(slave))
                wait(lambda: node.port is not None)
                p = mav.MAVLink(None, srcSystem=1, srcComponent=1)
                packets = [
                    p.scaled_imu_encode(1, 0, 0, -1000, 1, 2, 3, 4, 5, 6),
                    p.scaled_pressure_encode(1, 1013.25, 0, 2030),
                    p.gps_raw_int_encode(1, 3, 410000000, 290000000, 20000, 0, 0, 0, 0, 9, 55000),
                ]
                os.write(master, b''.join(m.pack(p) for m in packets))
                wait(lambda cycle=cycle: all(len(v) == cycle for v in seen.values()))
                assert seen['imu'][-1].header.frame_id == 'pix_imu'
                assert seen['imu'][-1].orientation_covariance[0] == -1
                assert seen['fix'][-1].header.frame_id == 'pix_gps'
                assert seen['fix'][-1].altitude == 55.0
                assert seen['pressure'][-1].fluid_pressure == 101325.0
                wait(lambda cycle=cycle: len(raw) == cycle * 3)
                assert bytes(raw[-1].data) == bytes(packets[-1].get_msgbuf())
                node.report()
                wait(lambda: state() == DiagnosticStatus.OK)
                wait(lambda: state() == DiagnosticStatus.STALE)
                assert not select.select([master], [], [], 0)[0]
                assert all(len(v) == cycle for v in seen.values())
            finally:
                path.unlink()
                os.close(master)
                os.close(slave)
            wait(lambda: node.port is None)
            wait(lambda: state() == DiagnosticStatus.ERROR)
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()


def test_sender_over_serial():
    from pathlib import Path
    import subprocess
    import sys
    import threading

    import yaml

    master, slave = pty.openpty()
    root = Path(__file__).resolve().parents[1]
    cfg = yaml.safe_load((root / 'profile.yaml').read_text())
    cfg['port'] = os.ttyname(slave)
    rclpy.init()
    node = Receiver(cfg)
    try:
        node.poll()
        with subprocess.Popen(
            [sys.executable, str(root / 'example.py')], stdout=subprocess.PIPE
        ) as source:

            def forward():
                while chunk := source.stdout.read1(4096):
                    assert os.write(master, chunk) == len(chunk)

            pump = threading.Thread(target=forward)
            pump.start()
            end = time.monotonic() + 15
            while time.monotonic() < end and (pump.is_alive() or node.counts['imu'] < 1000):
                rclpy.spin_once(node, timeout_sec=0.02)
            pump.join(timeout=1)
            assert source.wait(timeout=1) == 0
            assert node.counts == {
                'imu': 1000,
                'magnetic_field': 200,
                'pressure': 200,
                'temperature': 200,
                'fix': 50,
                'altitude_msl': 50,
            }
            assert node.decoder.counts['bad'] == 0
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()
        os.close(master)
        os.close(slave)
