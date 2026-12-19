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

"""Passively check P1 sensor streams without storing images or publishing commands."""

import argparse
from dataclasses import dataclass
from functools import partial
import math
from pathlib import Path
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from rosidl_runtime_py.utilities import get_message
import yaml

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Stream:
    frame: str
    minimum: float
    timeout: float
    last: float
    count: int = 0
    gap: float = 0.0
    invalid: int = 0
    stamp: int = 0

    def observe(self, now: float, frame: str, stamp: int) -> None:
        if frame != self.frame or stamp <= self.stamp:
            self.invalid += 1
            return
        self.stamp = stamp
        self.count += 1
        self.gap = max(self.gap, now - self.last)
        self.last = now

    def result(self, start: float, end: float) -> tuple[float, float, bool]:
        rate = self.count / (end - start)
        gap = max(self.gap, end - self.last)
        return rate, gap, not self.invalid and rate >= self.minimum and gap < self.timeout


def receive(stream: Stream, message: object) -> None:
    header = message.header
    stamp = header.stamp.sec * 1_000_000_000 + header.stamp.nanosec
    stream.observe(time.monotonic(), header.frame_id, stamp)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=float, default=30.0)
    args = parser.parse_args()
    if not math.isfinite(args.seconds) or args.seconds <= 0:
        parser.error('duration must be positive and finite')
    topics = yaml.safe_load((ROOT / 'contracts/topics.yaml').read_text())['topics']
    profile = ROOT / 'src/bringup/kargo_config/profiles/dev_proto_v0.yaml'
    limits = yaml.safe_load(profile.read_text())['safety']['watchdogs']
    streams = {}
    rclpy.init()
    node = rclpy.create_node('sensor_check')
    try:
        for spec in topics:
            name = spec['name']
            if not name.startswith('/sensors/') or spec['phase'] != 'P1':
                continue
            if spec['stability'] != 'stable':
                continue
            timeout = limits.get(name, {}).get('timeout_s', math.inf)
            stream = Stream(spec['frame'], spec['rate_hz']['min'], timeout, 0.0)
            streams[name] = stream
            node.create_subscription(
                get_message(spec['type']), name, partial(receive, stream), qos_profile_sensor_data
            )
        warm = time.monotonic() + 4
        while time.monotonic() < warm:
            rclpy.spin_once(node, timeout_sec=0.1)
        start = time.monotonic()
        for stream in streams.values():
            stream.last = start
            stream.gap = stream.count = stream.invalid = stream.stamp = 0
        while (remaining := start + args.seconds - time.monotonic()) > 0:
            rclpy.spin_once(node, timeout_sec=min(0.1, remaining))
        end = time.monotonic()
        passed = bool(streams)
        for name, stream in streams.items():
            rate, gap, ok = stream.result(start, end)
            passed &= ok
            status = 'PASS' if ok else 'FAIL'
            print(f'{status} {name} {rate:.2f} Hz max_gap={gap:.3f}s invalid={stream.invalid}')
        return int(not passed)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
