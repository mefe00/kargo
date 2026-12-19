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

"""Standalone receive-only Pixhawk adapter. No flight commands or stream negotiation."""

import argparse
from collections import Counter
import math
from pathlib import Path
import time

from codec import Decoder
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from kargo_common_py.qos import sensor_imu
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import FluidPressure, Imu, MagneticField, NavSatFix, NavSatStatus, Temperature
import serial
from serial.tools import list_ports
from std_msgs.msg import Float64, UInt8MultiArray
import yaml

TYPES = {
    'imu': Imu,
    'fix': NavSatFix,
    'pressure': FluidPressure,
    'temperature': Temperature,
    'magnetic_field': MagneticField,
    'altitude_msl': Float64,
}


def config() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--profile', type=Path, default=Path(__file__).with_name('profile.yaml'))
    args = parser.parse_args()
    if args.list:
        for item in list_ports.comports():
            print(item.device, item.description)
        for link in Path('/dev/serial/by-id').glob('*'):
            print(link, '->', link.resolve())
        raise SystemExit(0)
    cfg = yaml.safe_load(args.profile.read_text())
    if args.port:
        cfg['port'] = args.port
    if not isinstance(cfg.get('port'), str) or not cfg['port'].startswith('/dev/'):
        parser.error('select an explicit USB device using --list and --port /dev/serial/by-id/...')
    for key in ('system_id', 'component_id'):
        if type(cfg[key]) is not int or not 1 <= cfg[key] <= 255:
            parser.error(key)
    for key in ('retry_s', 'stale_s'):
        if not math.isfinite(cfg[key]) or not 0 < cfg[key] <= 60:
            parser.error(key)
    if type(cfg['baud']) is not int or cfg['baud'] <= 0:
        parser.error('baud')
    for key in ('imu_frame', 'gps_frame'):
        if not isinstance(cfg[key], str) or not cfg[key] or cfg[key].startswith('/'):
            parser.error(key)
    return cfg


def convert(key: str, values: tuple) -> object:
    msg = TYPES[key]()
    if key == 'imu':
        msg.orientation_covariance[0] = -1.0
        msg.linear_acceleration.x, msg.linear_acceleration.y, msg.linear_acceleration.z = values[
            :3
        ]
        msg.angular_velocity.x, msg.angular_velocity.y, msg.angular_velocity.z = values[3:]
    elif key == 'magnetic_field':
        msg.magnetic_field.x, msg.magnetic_field.y, msg.magnetic_field.z = values
    elif key == 'fix':
        valid, msg.latitude, msg.longitude, msg.altitude = values
        msg.status.status = NavSatStatus.STATUS_FIX if valid else NavSatStatus.STATUS_NO_FIX
        msg.position_covariance_type = NavSatFix.COVARIANCE_TYPE_UNKNOWN
    elif key == 'pressure':
        msg.fluid_pressure = values[0]
    elif key == 'temperature':
        msg.temperature = values[0]
    else:
        msg.data = values[0]
    return msg


class Receiver(Node):
    def __init__(self, cfg: dict) -> None:
        super().__init__('pixhawk_usb')
        self.cfg = cfg
        self.outputs = {
            k: self.create_publisher(t, '~/' + k, sensor_imu()) for k, t in TYPES.items()
        }
        self.raw = self.create_publisher(UInt8MultiArray, '~/mavlink_sensor_packet', sensor_imu())
        self.previous = Counter()
        self.report_time = time.monotonic()
        self.diag = self.create_publisher(DiagnosticArray, '~/diagnostics', 1)
        self.port = None
        self.retry = 0.0
        self.last = {}
        self.counts = Counter()
        self.decoder = None
        self.fix_valid = False
        self.create_timer(0.005, self.poll)
        self.create_timer(1.0, self.report)

    def packet(self, data: bytes) -> None:
        if self.raw.get_subscription_count():
            self.raw.publish(UInt8MultiArray(data=list(data)))

    def close(self) -> None:
        if self.port is not None:
            self.port.close()
            self.port = None
        self.last.clear()
        self.fix_valid = False

    def poll(self) -> None:
        now = time.monotonic()
        if now < self.retry:
            return
        try:
            if self.port is None:
                self.port = serial.Serial(
                    self.cfg['port'], self.cfg['baud'], timeout=0, exclusive=True
                )
                self.decoder = Decoder(
                    self.cfg['system_id'], self.cfg['component_id'], self.packet
                )
                self.get_logger().info('USB opened, waiting for MAVLink')
            data = self.port.read(8192)
        except (OSError, serial.SerialException) as exc:
            self.close()
            self.retry = now + self.cfg['retry_s']
            self.get_logger().warning(str(exc), throttle_duration_sec=10)
            return
        if not data:
            return
        for key, values in self.decoder.feed(data):
            msg = convert(key, values)
            if key == 'fix':
                self.fix_valid = values[0]
            if key != 'altitude_msl':
                msg.header.stamp = self.get_clock().now().to_msg()
                msg.header.frame_id = self.cfg['gps_frame' if key == 'fix' else 'imu_frame']
            self.outputs[key].publish(msg)
            self.last[key] = now
            self.counts[key] += 1

    def report(self) -> None:
        now = time.monotonic()
        missing = [
            k
            for k in ('imu', 'fix', 'pressure')
            if now - self.last.get(k, -math.inf) >= self.cfg['stale_s']
        ]
        status = DiagnosticStatus(name='pixhawk_usb', hardware_id='USB MAVLink')
        if self.port is None:
            status.level, status.message = DiagnosticStatus.ERROR, 'USB disconnected'
        elif missing:
            status.level, status.message = DiagnosticStatus.STALE, 'Missing: ' + ','.join(missing)
        elif not self.fix_valid:
            status.level, status.message = DiagnosticStatus.WARN, 'No GNSS fix'
        else:
            status.level, status.message = DiagnosticStatus.OK, 'Receiving'
        stats = dict(self.counts)
        elapsed = max(1e-9, now - self.report_time)
        for key in TYPES:
            stats[key + '_hz'] = round((self.counts[key] - self.previous[key]) / elapsed, 2)
        self.previous = self.counts.copy()
        self.report_time = now
        if self.decoder is not None:
            stats.update(self.decoder.counts)
        status.values = [KeyValue(key=k, value=str(v)) for k, v in stats.items()]
        report = DiagnosticArray(status=[status])
        report.header.stamp = self.get_clock().now().to_msg()
        self.diag.publish(report)
        self.get_logger().info(f'{status.message} {stats}', throttle_duration_sec=5)


def main() -> None:
    cfg = config()
    rclpy.init(args=[])
    node = Receiver(cfg)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
