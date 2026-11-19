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
The validation policy (params/validation_policy.yaml) and the rules that apply it.

The policy is itself validated strictly and fails closed: a NaN or infinite bound, a bound on a
field the profile schema does not have, or an unknown key stops validation altogether, because
any of them would silently switch a safety check off.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .context import Context, is_number
from .loader import read_yaml, resolve_config_dir
from .profile_schema import PROFILE_SCHEMA, TOPIC_PATTERN, WATCHDOG_REACTIONS
from .report import ConfigError, Report
from .schema import check as check_schema
from .schema import Map, Node, Num, Seq, Str
from .tree import parse_path, PathParts

REACTION_RANK = {reaction: rank for rank, reaction in enumerate(WATCHDOG_REACTIONS)}

_FIELD_PATH = r'[a-z_]+(\.[a-z_]+)+'
_RANGE = Map({'min': Num(tbd=False), 'max': Num(tbd=False)}, strict=True)
_STRICT_STR = Str(tbd=False)

POLICY_SCHEMA = Map(
    {
        'bounds': Map(values=_RANGE, key_pattern=_FIELD_PATH),
        'cmd_timeout_min_heartbeat_periods': Num(tbd=False, gt=0),
        'watchdog_bounds': Map(
            {'timeout_s': _RANGE, 'recovery_s': _RANGE},
            required=('timeout_s', 'recovery_s'),
            strict=True,
        ),
        'required_watchdogs': Seq(
            Map(
                {
                    'topic': Str(tbd=False, pattern=TOPIC_PATTERN),
                    'when': Str(tbd=False, pattern=_FIELD_PATH),
                    'reaction': Str(tbd=False, choices=WATCHDOG_REACTIONS),
                    'max_timeout_s': Num(tbd=False, gt=0),
                    'min_recovery_s': Num(tbd=False, ge=0),
                    'failure': _STRICT_STR,
                },
                required=('topic', 'reaction', 'failure'),
                strict=True,
            )
        ),
    },
    required=(
        'bounds',
        'cmd_timeout_min_heartbeat_periods',
        'watchdog_bounds',
        'required_watchdogs',
    ),
    strict=True,
)


def _schema_has(node: Node, parts: PathParts) -> bool:
    """Return True if the profile schema defines a field at `parts`."""
    for part in parts:
        if not isinstance(node, Map) or part not in node.fields:
            return False
        node = node.fields[part]
    return True


def validate_policy(policy: dict[str, Any], label: str = 'validation policy') -> None:
    """Raise ConfigError unless the policy is complete, finite and refers to real fields."""
    report = Report()
    check_schema(POLICY_SCHEMA, policy, report, lambda _path: label)
    ranges: list[tuple[str, Any]] = []
    if isinstance(policy.get('bounds'), dict):
        for field_path, bound in policy['bounds'].items():
            if isinstance(field_path, str) and not _schema_has(
                PROFILE_SCHEMA, parse_path(field_path)
            ):
                report.error(f'bounds.{field_path}', 'is not a profile field', label)
            ranges.append((f'bounds.{field_path}', bound))
    if isinstance(policy.get('watchdog_bounds'), dict):
        ranges.extend((f'watchdog_bounds.{k}', v) for k, v in policy['watchdog_bounds'].items())
    for path, bound in ranges:
        if not isinstance(bound, dict) or not bound:
            report.error(path, 'needs min and/or max', label)
        elif all(is_number(bound.get(k)) for k in ('min', 'max')) and bound['min'] > bound['max']:
            report.error(path, 'min is above max', label)
    for index, rule in enumerate(policy.get('required_watchdogs') or []):
        when = rule.get('when') if isinstance(rule, dict) else None
        if isinstance(when, str) and not _schema_has(PROFILE_SCHEMA, parse_path(when)):
            report.error(f'required_watchdogs[{index}].when', 'is not a profile field', label)
    if not report.ok:
        raise ConfigError(f'{label} is invalid; refusing to validate with it', report)


def load_policy(config_dir: Path | str | None = None) -> dict[str, Any]:
    """Load and validate `params/validation_policy.yaml`."""
    path = resolve_config_dir(config_dir) / 'params' / 'validation_policy.yaml'
    policy = read_yaml(path)
    validate_policy(policy, f'params/{path.name}')
    return policy


# --------------------------------------------------------------------------- applying it


def _in_range(ctx: Context, path: PathParts, bound: dict[str, Any], why: str) -> None:
    value = ctx.get(path)
    if not is_number(value):
        return  # type and presence errors come from the schema and the mode table
    low, high = bound.get('min'), bound.get('max')
    if low is not None and value < low:
        ctx.error(path, f'{value} is below the minimum {low} ({why})')
    if high is not None and value > high:
        ctx.error(path, f'{value} exceeds the maximum {high} ({why})')


def check_bounds(ctx: Context) -> None:
    """Apply `bounds` to the profile (every mode)."""
    for field_path, bound in ctx.policy['bounds'].items():
        _in_range(ctx, parse_path(field_path), bound, f'validation policy bounds.{field_path}')


def check_watchdogs(ctx: Context) -> None:
    """Apply `watchdog_bounds` to every watchdog and enforce `required_watchdogs`."""
    watchdogs = ctx.get('safety.watchdogs')
    if not isinstance(watchdogs, dict):
        return
    for topic in watchdogs:
        for key, bound in ctx.policy['watchdog_bounds'].items():
            _in_range(
                ctx,
                ('safety', 'watchdogs', topic, key),
                bound,
                f'validation policy watchdog_bounds.{key}',
            )
    for rule in ctx.policy['required_watchdogs']:
        if 'when' in rule and not ctx.is_true(rule['when']):
            continue
        base: PathParts = ('safety', 'watchdogs', rule['topic'])
        why = f'{rule["failure"]} in docs/05'
        entry = watchdogs.get(rule['topic'])
        if not isinstance(entry, dict):
            ctx.error(base, f'watchdog is required ({why})')
            continue
        reaction = entry.get('reaction')
        if reaction in REACTION_RANK and REACTION_RANK[reaction] < REACTION_RANK[rule['reaction']]:
            ctx.error(
                (*base, 'reaction'),
                f"'{reaction}' is milder than the required '{rule['reaction']}' ({why})",
            )
        if 'max_timeout_s' in rule:
            _in_range(ctx, (*base, 'timeout_s'), {'max': rule['max_timeout_s']}, why)
        if 'min_recovery_s' in rule:
            _in_range(ctx, (*base, 'recovery_s'), {'min': rule['min_recovery_s']}, why)


def check_command_timeout(ctx: Context) -> None:
    """cmd_timeout_s must span several heartbeat periods (one late message is not a stop)."""
    timeout, rate = ctx.get('safety.cmd_timeout_s'), ctx.get('safety.heartbeat_hz')
    periods = ctx.policy['cmd_timeout_min_heartbeat_periods']
    if is_number(timeout) and is_number(rate) and rate > 0 and timeout * rate < periods:
        ctx.error(
            'safety.cmd_timeout_s',
            f'{timeout} s is shorter than {periods} heartbeat '
            f'periods at {rate} Hz (validation policy)',
        )
