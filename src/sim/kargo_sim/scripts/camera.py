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
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import CameraInfo, Image, PointCloud2
from sensor_msgs_py.point_cloud2 import create_cloud_xyz32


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


class DepthCloud:
    """Project sparse depth pixels through the simulated camera intrinsics."""

    def __init__(self, node: object) -> None:
        self.pub = node.create_publisher(PointCloud2, '/sensors/depth/points', sensor_image())
        self.info = None

    def observe(self, m: Image | CameraInfo) -> None:
        if isinstance(m, CameraInfo):
            self.info = m
            return
        info = self.info
        if (
            not self.pub.get_subscription_count()
            or info is None
            or (m.width, m.height) != (info.width, info.height)
            or m.encoding != '32FC1'
            or m.step != m.width * 4
            or len(m.data) != m.height * m.step
            or not (info.k[0] > 0 and info.k[4] > 0)
        ):
            return
        z = np.frombuffer(m.data, dtype='>f4' if m.is_bigendian else '<f4').reshape(
            m.height, m.width
        )
        z = z[::8, ::8]
        v, u = np.nonzero(np.isfinite(z) & (z > 0))
        z = z[v, u]
        xyz = np.column_stack(
            ((8 * u - info.k[2]) * z / info.k[0], (8 * v - info.k[5]) * z / info.k[4], z)
        )
        m.header.frame_id = 'camera_depth_optical_frame'
        self.pub.publish(create_cloud_xyz32(m.header, xyz.astype(np.float32)))


def forward(msg: Image | CameraInfo, channel: str, pub: object, cloud: DepthCloud) -> None:
    if channel == 'depth':
        cloud.observe(msg)
    adapt(msg, channel, pub)


def main() -> None:
    # Let Python interrupt spin before invalidating the subscription context.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node('kargo_sim_camera')
    cloud = DepthCloud(node)
    for channel in ('depth', 'color'):
        for suffix, topic, typ in (('', 'image', Image), ('_info', 'camera_info', CameraInfo)):
            pub = node.create_publisher(typ, f'/sensors/{channel}/{topic}', sensor_image())
            node.create_subscription(
                typ,
                f'/kargo_sim/{channel}{suffix}',
                partial(forward, channel=channel, pub=pub, cloud=cloud),
                2 if channel == 'depth' and not suffix else sensor_image(),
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
