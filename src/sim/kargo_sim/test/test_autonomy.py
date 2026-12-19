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

import json
from pathlib import Path
from unittest.mock import Mock

from camera import adapt, DepthCloud
from campus_map import copy_map, reference
import numpy as np
from sensor_msgs.msg import CameraInfo, Image
from sensor_msgs_py.point_cloud2 import read_points_numpy
from vision import fresh, infer
import yaml


def test_campus(tmp_path):
    src = tmp_path / 'reference'
    reference(Path(__file__).parents[1] / 'worlds/sim_campus.sdf', src)
    dst = tmp_path / 'replay'
    copy_map(src / 'main.yaml', dst)
    meta = yaml.safe_load((dst / 'main.yaml').read_text())
    left, bottom, _ = meta['origin']
    _, shape, _, pixels = (dst / 'main.pgm').read_bytes().split(b'\n', 3)
    width, height = map(int, shape.split())
    grid = np.frombuffer(pixels, np.uint8).reshape(height, width)[::-1]
    for x, y, value in [(0, 0, 254), (12, 4, 254), (10, 5, 0), (4, 2, 0)]:
        assert (
            grid[round((y - bottom) / meta['resolution']), round((x - left) / meta['resolution'])]
            == value
        )


def test_depth():
    cloud = DepthCloud(Mock())
    image = Image(
        width=9,
        height=1,
        step=36,
        encoding='32FC1',
        data=np.array([np.nan] + [0] * 7 + [2], dtype='<f4').tobytes(),
    )
    cloud.observe(image)
    cloud.pub.publish.assert_not_called()
    info = CameraInfo(width=9, height=1)
    info.k[0], info.k[4], info.k[2] = 8.0, 8.0, 4.0
    cloud.observe(info)
    cloud.observe(image)
    points = cloud.pub.publish.call_args.args[0]
    assert points.header.frame_id == 'camera_depth_optical_frame'
    np.testing.assert_allclose(read_points_numpy(points), [[1.0, 0.0, 2.0]])
    adapt(image, 'depth', Mock())
    assert image.encoding == '16UC1'
    assert list(np.frombuffer(image.data, '<u2')) == [0] * 8 + [2000]


def test_zone_models():
    models = json.loads((Path(__file__).parents[1] / 'autonomy/vision.json').read_text())
    rgb = np.zeros((480, 640, 3), np.uint8)
    for shade in [0, 75, 255]:
        rgb.fill(shade)
        assert infer(rgb, models)[1] < 0
    rgb[240:400, :64] = [255, 0, 0]
    assert infer(rgb, models)[1] < 0
    rgb[240:400, 190:420] = [225, 20, 10]
    assert infer(rgb, models)[1] > 0


def test_camera_drop_and_stale_commands():
    now = 1000000000
    assert fresh(now, now, now - 1, now)
    assert not fresh(now - 2, now, now - 1, now)
    assert not fresh(now, now, 0, now - 350000001)
    assert not fresh(now, now, 0, -1)
    assert not fresh(now - 250000001, now, 0, now)
    assert not fresh(now + 1, now, 0, now)
