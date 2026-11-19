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
Command line validator.

    ros2 run kargo_config validate --profile dev_proto_v0 --site lab --mode bench

Exit status: 0 valid, 1 rejected or not loadable, 2 bad command line.
"""

from __future__ import annotations

import argparse
import sys
from typing import TextIO

import yaml

from .loader import load_profile, load_site
from .modes import MODES
from .params import all_params
from .report import ConfigError, Severity
from .validation import tbd_checklist, validate, ValidatedConfig


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='validate',
        description='Validate a KARGO vehicle profile x site x mode before launch.',
    )
    parser.add_argument('--profile', required=True, help='profile id (profiles/<id>.yaml)')
    parser.add_argument('--mode', required=True, choices=MODES)
    parser.add_argument('--site', help='site id (sites/<id>/site.yaml); needed from mapping on')
    parser.add_argument(
        '--config-dir',
        help='directory holding profiles/, sites/ and params/ '
        '(default: the installed kargo_config share directory)',
    )
    parser.add_argument(
        '--print-params',
        action='store_true',
        help='print the generated node parameters as YAML when valid',
    )
    parser.add_argument(
        '--checklist',
        action='store_true',
        help='list every TBD field of the profile and the modes it blocks',
    )
    parser.add_argument('-q', '--quiet', action='store_true', help='print errors only')
    return parser


def _print_checklist(checklist: dict[str, list[str]], out: TextIO) -> None:
    print(
        f'\nTBD checklist ({len(checklist)} fields; fill in when the hardware is known):', file=out
    )
    width = max((len(path) for path in checklist), default=0)
    for path, blocked in sorted(checklist.items(), key=lambda item: (-len(item[1]), item[0])):
        modes_text = ', '.join(blocked) if blocked else 'no mode yet'
        print(f'  {path:<{width}}  blocks: {modes_text}', file=out)


def main(argv: list[str] | None = None, out: TextIO = sys.stdout) -> int:
    args = _parser().parse_args(argv)
    try:
        profile = load_profile(args.profile, args.config_dir)
        site = load_site(args.site, args.config_dir) if args.site else None
        report = validate(profile, args.mode, site)
    except ConfigError as exc:
        print(f'ERROR   {exc}', file=out)
        print('RESULT: REJECTED (configuration could not be loaded)', file=out)
        return 1

    target = f'profile={profile.id} site={site.id if site else "-"} mode={args.mode}'
    print(f'kargo_config validate: {target}', file=out)
    details = report.render(Severity.ERROR if args.quiet else Severity.INFO)
    if details:
        print(details, file=out)
    if args.checklist:
        _print_checklist(tbd_checklist(profile), out)

    counts = f'{len(report.errors)} error(s), {len(report.warnings)} warning(s)'
    if not report.ok:
        print(f'RESULT: REJECTED ({counts})', file=out)
        return 1
    print(f'RESULT: OK ({counts})', file=out)
    if args.print_params:
        try:
            documents = all_params(ValidatedConfig(profile, site, args.mode, report))
        except ConfigError as exc:
            print(f'ERROR   {exc}', file=out)
            return 1
        for label, document in documents.items():
            print(f'\n# --- {label}', file=out)
            print(
                yaml.safe_dump(document, sort_keys=False, default_flow_style=False),
                end='',
                file=out,
            )
    return 0


if __name__ == '__main__':
    sys.exit(main())
