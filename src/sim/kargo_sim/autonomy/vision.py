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

"""Train compact RGB and mask classifiers for a simulated red slow zone."""

import json
from pathlib import Path

import numpy as np


def predict(x: np.ndarray, weights: list) -> np.ndarray:
    w, b, v, c = weights
    return np.tanh(x @ w + b) @ v + c


def fit(x: np.ndarray, y: np.ndarray, seed: int) -> list:
    rng = np.random.default_rng(seed)
    w = rng.normal(0, 0.5, (x.shape[1], 12))
    b = np.zeros(12)
    v = rng.normal(0, 0.2, 12)
    c = 0.0
    for _ in range(1500):
        i = rng.integers(len(x), size=128)
        h = np.tanh(x[i] @ w + b)
        delta = (1 / (1 + np.exp(-(h @ v + c))) - y[i]) / len(i)
        grad = delta[:, None] * v * (1 - h * h)
        w -= 0.18 * x[i].T @ grad
        b -= 0.18 * grad.sum(axis=0)
        v -= 0.18 * h.T @ delta
        c -= 0.18 * delta.sum()
    return [w, b, v, c]


def samples(seed: int, n: int) -> tuple:
    rng = np.random.default_rng(seed)
    labels = rng.integers(2, size=n)
    # Red paint, neutral pavement, green, blue and amber distractors.
    palette = np.array(
        [[1, 0.025, 0.025], [1, 1, 1], [0.1, 1, 0.1], [0.1, 0.1, 1], [1, 0.65, 0.05], [0, 0, 0]]
    )
    rgb = palette[np.where(labels, 0, rng.integers(1, len(palette), n))]
    rgb = rgb * rng.uniform(0.25, 1, (n, 1)) + rng.normal(0, 0.035, (n, 3))
    return rgb.clip(0, 1), labels


def features(mask: np.ndarray) -> np.ndarray:
    # Occupancy in 4 x 4 tiles in the lower two thirds of the view.
    return mask.reshape(4, 10, 4, 20).mean(axis=(1, 3)).ravel()


def scenes(seed: int, n: int) -> tuple:
    rng = np.random.default_rng(seed)
    x, y = [], []
    for _ in range(n):
        mask = rng.random((40, 80)) < 0.002
        center = rng.integers(0, 80)
        width = rng.integers(3, 42)
        height = rng.integers(1, 20)
        top = rng.integers(0, 41 - height)
        if rng.random() < 0.85:
            mask[top : top + height, max(0, center - width // 2) : center + width // 2] = True
        x.append(features(mask))
        y.append(mask[:, 20:60].sum() >= 95)
    return np.array(x), np.array(y)


def train(path: Path) -> None:
    models = {}
    for name, generator in [('paint', samples), ('zone', scenes)]:
        weights = fit(*generator(42, 6000), 17)
        x, y = generator(99, 2000)
        p = predict(x, weights) > 0
        print(
            name,
            'held-out TP FP FN TN',
            int(sum(p & (y == 1))),
            int(sum(p & (y == 0))),
            int(sum(~p & (y == 1))),
            int(sum(~p & (y == 0))),
        )
        models[name] = [np.asarray(a).round(7).tolist() for a in weights]
    path.write_text(json.dumps(models, indent=2) + '\n')


def infer(rgb: np.ndarray, models: dict) -> tuple:
    pixels = rgb[::8, ::8][20:60].astype(np.float32) / 255
    mask = predict(pixels, models['paint']) > 0
    return int(mask.sum()), float(predict(features(mask), models['zone']))


def fresh(t: int, now: int, start: int, last_frame: int) -> bool:
    return (
        start >= 0
        and t > start
        and 0 <= now - t <= 250000000
        and last_frame >= 0
        and 0 <= now - last_frame <= 350000000
    )


if __name__ == '__main__':
    train(Path(__file__).with_name('vision.json'))
