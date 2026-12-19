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

"""Export a CPU inference pair for static 160x120 Gazebo RGB frames."""

from pathlib import Path
import sys

import torch
from transformers import SegformerForSemanticSegmentation
from ultralytics import YOLO


class Pair(torch.nn.Module):
    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.segmenter = SegformerForSemanticSegmentation.from_pretrained(folder / 'segformer')
        self.detector = YOLO(folder / 'detector/weights/best.pt').model.float()
        if self.detector.names != {0: 'red_zone'}:
            raise ValueError('Expected red_zone only')

    def forward(self, rgb: torch.Tensor) -> tuple:
        mask = self.segmenter(rgb).logits.argmax(1)
        # Match the square letterbox used to train the detector.
        padded = torch.nn.functional.pad(rgb, (0, 0, 20, 20), value=114 / 255)
        predictions = self.detector(padded)[0]
        confidence, index = predictions[0, 4].max(dim=0)
        return mask, confidence, predictions[0, :4, index]


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    torch.set_num_threads(2)
    pair = Pair(folder).eval()
    with torch.no_grad():
        x = torch.rand(1, 3, 120, 160)
        pair(x)
        traced = torch.jit.freeze(torch.jit.trace(pair, x))
        for a, b in zip(pair(x), traced(x), strict=True):
            torch.testing.assert_close(a, b, rtol=0.001, atol=0.001)
        traced.save(str(folder / 'pair.ts'))
