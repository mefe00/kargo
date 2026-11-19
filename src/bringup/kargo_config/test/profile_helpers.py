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

"""Shared helpers for the kargo_config tests (not a test module)."""

import copy
from pathlib import Path
import shutil
from typing import Any

from kargo_config import load_profile, load_site, Profile, Report
from kargo_config.tree import parse_path

PACKAGE_DIR = Path(__file__).resolve().parents[1]  # holds profiles/, sites/, params/
REPO_ROOT = Path(__file__).resolve().parents[4]
CONTRACTS_DIR = REPO_ROOT / 'contracts'

REMOVE = object()

# What dev_proto_v0 still lacks for bench mode (values are test fixtures, not measurements).
BENCH_FILL = {
    'sensors.lidar.driver': 'rplidar_ros',
    'safety.estop.sense_gpio_chip': 'gpiochip0',
    'safety.estop.sense_line': 105,
    'drive.firmware.flashed': True,
}


def load(profile_id: str) -> Profile:
    return load_profile(profile_id, PACKAGE_DIR)


def site(site_id: str):
    return load_site(site_id, PACKAGE_DIR)


def set_path(data: dict, path, value: Any) -> None:
    parts = parse_path(path) if isinstance(path, str) else path
    node = data
    for part in parts[:-1]:
        node = node.setdefault(part, {}) if isinstance(node, dict) else node[part]
    if value is REMOVE:
        node.pop(parts[-1], None)
    else:
        node[parts[-1]] = value


def modified(profile: Profile, changes: dict) -> Profile:
    """Return a copy of the profile with dotted-path (or tuple-path) changes applied."""
    data = copy.deepcopy(profile.data)
    for path, value in changes.items():
        set_path(data, path, value)
    return Profile(profile.id, data, profile.chain)


def dev_proto_for_bench(**extra) -> Profile:
    return modified(load('dev_proto_v0'), {**BENCH_FILL, **extra})


def error_paths(report: Report) -> set[str]:
    return {issue.path for issue in report.errors}


def warning_paths(report: Report) -> set[str]:
    return {issue.path for issue in report.warnings}


def add_map(config: Path, site_id: str = 'sim_campus') -> None:
    """Create the zone map file navigation needs (a placeholder, as map_saver would)."""
    map_file = config / 'sites' / site_id / 'maps' / 'main.yaml'
    map_file.parent.mkdir(parents=True, exist_ok=True)
    map_file.write_text('image: main.pgm\n', encoding='utf-8')


def copy_config(tmp_path: Path) -> Path:
    """Copy profiles/, sites/ and params/ into tmp_path so a test can add or edit files."""
    target = tmp_path / 'config'
    for name in ('profiles', 'sites', 'params'):
        shutil.copytree(PACKAGE_DIR / name, target / name)
    return target
