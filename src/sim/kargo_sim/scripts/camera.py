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

"""Translate floating-point depth in metres to the D435i 16UC1 millimetre contract."""

from functools import partial

from kargo_common_py.qos import sensor_image
import numpy as np
import rclpy
from sensor_msgs.msg import CameraInfo, Image


def adapt(msg: Image | CameraInfo, channel: str, pub: object) -> None:
    msg.header.frame_id = f'camera_{channel}_optical_frame'
    if isinstance(msg, Image) and channel == 'depth':
        if msg.encoding != '32FC1' or msg.step != msg.width * 4:
            return
        data = np.frombuffer(msg.data, dtype='>f4' if msg.is_bigendian else '<f4')
        valid = np.isfinite(data) & (data > 0) & (data <= 65.535)
        msg.data = np.where(valid, np.rint(data * 1000), 0).astype('<u2').tobytes()
        msg.encoding, msg.step, msg.is_bigendian = '16UC1', msg.width * 2, 0
    pub.publish(msg)


def main() -> None:
    rclpy.init()
    node = rclpy.create_node('kargo_sim_camera')
    for channel in ('depth', 'color'):
        for suffix, topic, typ in (('', 'image', Image), ('_info', 'camera_info', CameraInfo)):
            pub = node.create_publisher(typ, f'/sensors/{channel}/{topic}', sensor_image())
            node.create_subscription(
                typ,
                f'/kargo_sim/{channel}{suffix}',
                partial(adapt, channel=channel, pub=pub),
                sensor_image(),
            )
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
