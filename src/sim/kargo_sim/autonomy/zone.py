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

"""Simulation only, send a speed advisory solely to the isolated Nav2 controller."""

import json
import os
from pathlib import Path

from geometry_msgs.msg import TwistStamped
from kargo_common_py.qos import default_qos, sensor_image
from nav2_msgs.msg import SpeedLimit
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Image
from vision import fresh, infer


class Zone(Node):
    def __init__(self) -> None:
        super().__init__('sim_zone', parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.models = json.loads(Path(__file__).with_name('vision.json').read_text())
        self.pair = None
        if os.getenv('KARGO_SIM_DEEP') == '1':
            import torch

            torch.set_num_threads(1)
            self.pair = torch.jit.load(
                str(Path.home() / '.local/share/kargo/models/paint1/pair.ts'), map_location='cpu'
            ).eval()
            self.deep(np.zeros((480, 640, 3), np.uint8))
        self.limit = self.create_publisher(SpeedLimit, '~/limit', default_qos())
        self.create_subscription(Image, '/sensors/color/image', self.frame, sensor_image())
        self.create_subscription(TwistStamped, '/sim_autonomy/raw', self.velocity, sensor_image())
        print('VISION backend', 'YOLOv8n + SegFormer' if self.pair is not None else 'MLP')
        self.phase_start = -1
        self.slow = False
        self.negatives = 0
        self.observed = set()
        self.last = -1
        self.saved = -1
        self.record = Path(os.environ['KARGO_RUN_DIR']) / 'rgb'
        if os.getenv('KARGO_SIM_RECORD') == '1':
            self.record.mkdir()

    def deep(self, rgb: np.ndarray) -> tuple:
        import torch

        x = torch.from_numpy(rgb[::4, ::4].copy()).permute(2, 0, 1).unsqueeze(0).float() / 255
        with torch.inference_mode():
            mask, confidence, box = self.pair(x)
        area = int(mask[0, 10:, 10:30].sum())
        hit = confidence.item() > 0.25 and 30 < float(box[0]) < 130
        return area, confidence.item() if hit and area >= 32 else -1.0

    def velocity(self, m: TwistStamped) -> None:
        now = self.get_clock().now().nanoseconds
        t = m.header.stamp.sec * 1000000000 + m.header.stamp.nanosec
        if not fresh(t, now, self.phase_start, self.last):
            return
        v = m.twist.linear.x
        phase = 'slow' if self.slow else ('after' if 'slow' in self.observed else 'before')
        if phase not in self.observed and (
            (self.slow and 0.19 < v < 0.24) or (not self.slow and v > 0.40)
        ):
            self.observed.add(phase)
            print('VISION controller', phase, v)

    def frame(self, m: Image) -> None:
        t = m.header.stamp.sec * 1000000000 + m.header.stamp.nanosec
        if t <= self.last or not 0 <= self.get_clock().now().nanoseconds - t <= 350000000:
            return
        if (m.width, m.height, m.step, m.encoding) != (640, 480, 1920, 'rgb8') or len(
            m.data
        ) != m.step * m.height:
            if self.last < 0:
                print('VISION unsupported', m.width, m.height, m.encoding)
                self.last = t
            return
        rgb = np.frombuffer(m.data, np.uint8).reshape(480, 640, 3)
        if os.getenv('KARGO_SIM_RECORD') == '1' and t - self.saved > 180000000:
            np.save(self.record / f'{t:020d}.npy', rgb[::4, ::4])
            self.saved = t
        count, score = self.deep(rgb) if self.pair is not None else infer(rgb, self.models)
        if not 0 <= self.get_clock().now().nanoseconds - t <= 350000000:
            return
        self.negatives = 0 if score > 0 else self.negatives + 1
        slow = score > 0 or (self.slow and self.negatives < 6)
        if slow != self.slow or self.last < 0:
            self.phase_start = self.get_clock().now().nanoseconds
            print('VISION zone', slow, 'pixels', count, 'score', round(score, 3))
        self.slow = slow
        self.last = t
        self.limit.publish(
            SpeedLimit(header=m.header, percentage=True, speed_limit=50.0 if slow else 0.0)
        )


if __name__ == '__main__':
    if os.getenv('KARGO_SIM_AUTONOMY') != '1' or os.getenv('ROS_DOMAIN_ID') != '89':
        raise RuntimeError('Simulation only')
    # Let Python interrupt spin before invalidating the subscription context.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = Zone()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
