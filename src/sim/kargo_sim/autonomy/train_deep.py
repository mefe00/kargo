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

"""Fit a small SegFormer and fine-tune YOLOv8n on separate Gazebo runs."""

import argparse
import os
from pathlib import Path

import numpy as np
from PIL import Image
import torch
import yaml

ROOT = Path.home() / '.local/share/kargo/models'


def dataset(run: Path, split: str, root: Path) -> tuple:
    images = root / 'images' / split
    labels = root / 'labels' / split
    images.mkdir(parents=True)
    labels.mkdir(parents=True)
    samples = []
    for path in sorted((run / 'rgb').glob('*.npy')):
        a = np.load(path, allow_pickle=False)
        assert a.shape == (120, 160, 3)
        mask = (a[:, :, 0] > 150) & (a[:, :, 1] < 100) & (a[:, :, 2] < 100)
        y, x = np.where(mask)
        box = ''
        if x.size:
            left, right = x.min(), x.max() + 1
            top, bottom = y.min(), y.max() + 1
            box = (
                f'0 {(left + right) / 320} {(top + bottom) / 240} '
                f'{(right - left) / 160} {(bottom - top) / 120}\n'
            )
        Image.fromarray(a).save(images / (path.stem + '.png'))
        (labels / (path.stem + '.txt')).write_text(box)
        samples.append((a, mask))
    if (
        not samples
        or not any(m.any() for _, m in samples)
        or not any(not m.any() for _, m in samples)
    ):
        raise ValueError('Both positive and negative frames are required')
    print(split, run, len(samples), 'positive', sum(m.any() for _, m in samples))
    rgb, masks = zip(*samples, strict=True)
    return torch.tensor(np.stack(rgb)).permute(0, 3, 1, 2).float() / 255, torch.tensor(
        np.stack(masks)
    )


def segment(train: tuple, val: tuple, folder: Path) -> None:
    from transformers import SegformerConfig, SegformerForSemanticSegmentation

    config = SegformerConfig(
        hidden_sizes=[8, 16, 32, 64],
        depths=[1] * 4,
        num_attention_heads=[1, 2, 4, 8],
        decoder_hidden_size=32,
        num_labels=2,
        drop_path_rate=0.0,
    )
    model = SegformerForSemanticSegmentation(config)
    opt = torch.optim.AdamW(model.parameters(), lr=0.003)
    x, y = train
    for step in range(120):
        idx = torch.randint(len(x), (6,))
        batch = x[idx]
        label = y[idx]
        if step % 2:
            batch, label = batch.flip(-1), label.flip(-1)
        opt.zero_grad()
        scores = model(batch).logits
        scores = torch.nn.functional.interpolate(
            scores, size=(120, 160), mode='bilinear', align_corners=False
        )
        loss = torch.nn.functional.cross_entropy(
            scores, label.long(), weight=torch.tensor([1.0, 4.0])
        )
        loss.backward()
        opt.step()
    model.eval()
    with torch.no_grad():
        logits = torch.cat([model(chunk).logits for chunk in val[0].split(8)])
        predicted = (
            torch.nn.functional.interpolate(
                logits, size=(120, 160), mode='bilinear', align_corners=False
            )
            .argmax(1)
            .bool()
        )
        truth = val[1]
        iou = (truth & predicted).sum().item() / (truth | predicted).sum().item()
        print('SegFormer validation IoU', iou)
        if iou < 0.5:
            raise ValueError('Segmentation did not converge')
    model.save_pretrained(folder / 'segformer', safe_serialization=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('train', type=Path)
    parser.add_argument('val', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.train.resolve() == args.val.resolve():
        raise ValueError('Use independent runs')
    folder = args.output.resolve()
    folder.mkdir(parents=True)
    torch.manual_seed(17)
    torch.set_num_threads(2)
    train = dataset(args.train, 'train', folder)
    val = dataset(args.val, 'val', folder)
    segment(train, val, folder)
    from ultralytics import YOLO

    data = folder / 'paint.yaml'
    data.write_text(
        yaml.safe_dump(
            {
                'path': str(folder),
                'train': 'images/train',
                'val': 'images/val',
                'names': ['red_zone'],
            }
        )
    )
    detector = YOLO(ROOT / 'yolov8n.pt')
    detector.train(
        data=str(data),
        epochs=12,
        imgsz=160,
        device='cpu',
        workers=0,
        batch=8,
        project=str(folder),
        name='detector',
        freeze=10,
        seed=17,
        plots=False,
        mosaic=0.0,
        scale=0.1,
        translate=0.05,
        hsv_h=0.0,
        amp=False,
        optimizer='AdamW',
        lr0=0.003,
        warmup_epochs=1,
        patience=5,
        verbose=False,
    )
    print('YOLO validation mAP50', detector.metrics.box.map50)


if __name__ == '__main__':
    os.environ['YOLO_AUTOINSTALL'] = 'false'
    main()
