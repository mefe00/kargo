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

"""
Check every profile and site in every mode; the CI gate for the config files (T-007).

    ros2 run kargo_config validate_all --config-dir src/bringup/kargo_config

A combination is READY (launchable), WAITING (only pending errors: TBD values to measure,
firmware to flash, maps to record) or DEFECT (a wrong value: type, bound, missing key, unknown
key, broken cross rule). Only defects fail: dev_proto_v0 is expected to wait for hardware.
Draft profiles are loaded (YAML and `extends` chain) but not validated: they cannot launch.
Every other status (active, deprecated, missing or misspelled) is validated.

Exit status: 0 no defect, 1 at least one defect or a file that does not load, 2 bad command line.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import TextIO

from .loader import available_profiles, available_sites, load_profile, load_site
from .modes import MODES
from .report import ConfigError, Issue, Report
from .validation import validate_profile, validate_site

# Declared lifecycle states, reported as warnings by design; every other warning is a defect.
_STATUS_PATHS = frozenset({'profile.status', 'site.status'})


def _defects(report: Report) -> list[Issue]:
    warnings = [w for w in report.warnings if w.path not in _STATUS_PATHS]
    return report.defects + warnings


def _row(kind: str, name: str, mode: str, report: Report, out: TextIO) -> bool:
    """Print one result line (plus its defects); return True when the combination is defective."""
    defects = _defects(report)
    if defects:
        state = f'DEFECT  ({len(defects)})'
    elif report.pending:
        state = f'WAITING ({len(report.pending)} pending)'
    else:
        state = 'READY'
    print(f'{kind:<8} {name:<16} {mode:<11} {state}', file=out)
    for issue in defects:
        print(f'           {issue.render()}', file=out)
    return bool(defects)


def main(argv: list[str] | None = None, out: TextIO = sys.stdout) -> int:
    parser = argparse.ArgumentParser(
        prog='validate_all',
        description='Validate every profile and site in every mode; fail only on defects.',
    )
    parser.add_argument(
        '--config-dir',
        help='directory holding profiles/, sites/ and params/ '
        '(default: the installed kargo_config share directory)',
    )
    args = parser.parse_args(argv)
    config_dir = Path(args.config_dir) if args.config_dir else None

    failed = 0
    waiting = 0
    print(f'kargo_config validate_all: config={args.config_dir or "<installed share>"}', file=out)
    try:
        profile_ids = available_profiles(config_dir)
        site_ids = available_sites(config_dir)
    except ConfigError as exc:
        print(f'ERROR   {exc}\nRESULT: FAILED (config directory could not be read)', file=out)
        return 1
    if not profile_ids:  # a wrong --config-dir must not pass as "nothing to check"
        print('ERROR   no profiles/*.yaml found\nRESULT: FAILED', file=out)
        return 1

    for profile_id in profile_ids:
        try:
            profile = load_profile(profile_id, config_dir)
        except ConfigError as exc:
            print(f'profile  {profile_id:<16} {"-":<11} DEFECT  (does not load)', file=out)
            print(f'           {exc}', file=out)
            failed += 1
            continue
        status = profile.data.get('profile', {}).get('status')
        if status == 'draft':  # cannot launch; deprecated and malformed statuses are validated
            print(f'profile  {profile_id:<16} {"-":<11} draft: loads, not validated', file=out)
            continue
        for mode in MODES:
            report = validate_profile(profile, mode)
            failed += _row('profile', profile_id, mode, report, out)
            waiting += bool(report.pending) and not _defects(report)

    for site_id in site_ids:
        try:
            site = load_site(site_id, config_dir)
        except ConfigError as exc:
            print(f'site     {site_id:<16} {"-":<11} DEFECT  (does not load)', file=out)
            print(f'           {exc}', file=out)
            failed += 1
            continue
        for mode in MODES:
            report = validate_site(site, mode)
            failed += _row('site', site_id, mode, report, out)
            waiting += bool(report.pending) and not _defects(report)

    if failed:
        print(f'RESULT: FAILED ({failed} defective combination(s))', file=out)
        return 1
    print(
        f'RESULT: OK (no defects; {waiting} combination(s) wait for TBD values or generated '
        'files: `validate --profile <id> --mode <mode> --checklist` lists them)',
        file=out,
    )
    return 0


if __name__ == '__main__':
    sys.exit(main())
