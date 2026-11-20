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

"""Validate profile x site x mode and reject bad configurations before launch (F-17)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import modes, plugins
from .context import Context, is_number
from .loader import load_profile, load_site, Profile, Site
from .policy import check_bounds, load_policy, validate_policy
from .profile_schema import PROFILE_SCHEMA
from .report import ConfigError, Report
from .schema import check as check_schema
from .site_schema import SITE_SCHEMA
from .tree import format_path, is_tbd, MISSING, tbd_paths

# Slots whose stand-in (mock/simulated) plugin would hide a real hazard on a real vehicle.
SAFETY_SLOTS = ('lidar', 'depth_camera', 'imu', 'estop_sense', 'lock', 'lid_sensor', 'keypad')


def _config_dir_of(profile: Profile) -> Path:
    return profile.chain[0].path.parent.parent  # <config>/profiles/<id>.yaml


def _check_mode(mode: str) -> None:
    if mode not in modes.MODES:
        raise ConfigError(f"unknown mode '{mode}' (modes: {', '.join(modes.MODES)})")


# ---------------------------------------------------------------------------------- profile


def _check_slots(ctx: Context) -> None:
    for slot in plugins.SLOTS:
        name = ctx.get(slot.selector)
        if name is MISSING or name is None or is_tbd(name):
            continue  # required-ness is decided by the mode table
        active = slot.subsystem in ctx.subsystems and (
            slot.enabled is None or ctx.is_true(slot.enabled)
        )
        plugin = plugins.find(slot.name, name)
        if plugin is None:
            message = (
                f'unknown {slot.name} plugin {name!r}; registered: '
                f'{", ".join(plugins.names(slot.name))} (kargo_config/plugins.py)'
            )
            (ctx.error if active else ctx.warning)(slot.selector, message)
            continue
        if not active:
            continue
        for path in plugin.needs:
            ctx.require(path, f'{slot.name} plugin {name}')
        if plugin.check is not None:
            plugin.check(ctx)


def _check_clock(ctx: Context) -> None:
    """T-004 review K9: a frozen /clock would stop every watchdog on real hardware."""
    plugin = plugins.find('drive', ctx.get('drive.hardware_plugin'))
    use_sim_time = ctx.get('clock.use_sim_time')
    if plugin is None or not isinstance(use_sim_time, bool):
        return
    if plugin.clock == 'system' and use_sim_time:
        ctx.error(
            'clock.use_sim_time',
            f'must be false with real hardware ({plugin.name}): a '
            'stalled /clock would freeze the safety watchdogs',
        )
    elif plugin.clock == 'sim' and not use_sim_time:
        ctx.error('clock.use_sim_time', f'must be true with {plugin.name} (simulator clock)')


def _active_plugin(ctx: Context, slot: plugins.Slot) -> plugins.Plugin | None:
    if slot.subsystem not in ctx.subsystems:
        return None
    if slot.enabled is not None and not ctx.is_true(slot.enabled):
        return None
    return plugins.find(slot.name, ctx.get(slot.selector))


def _check_real_vehicle(ctx: Context) -> None:
    """
    Rules for a profile that drives real motors.

    Stand-in plugins would hide a real hazard (a mock lid always reads closed). Off the bench
    the wheels touch the ground, so the physical E-stop must exist (E-1, docs/02) and software
    must sense it (F-12) and the vehicle tilt (F-13).
    """
    drive = plugins.find('drive', ctx.get('drive.hardware_plugin'))
    if drive is None or drive.clock != 'system':
        return
    for slot in plugins.SLOTS:
        if slot.name not in SAFETY_SLOTS:
            continue
        plugin = _active_plugin(ctx, slot)
        if plugin is not None and plugin.stand_in:
            ctx.error(
                slot.selector,
                f'{plugin.name!r} is a stand-in; a real vehicle '
                f'({drive.name}) needs the real device here',
            )
    if ctx.mode == 'bench':
        return  # wheels in the air
    on_ground = f"mode '{ctx.mode}' puts the vehicle on the ground"
    hardware = ctx.get('safety.estop.hardware')
    if isinstance(hardware, str) and (hardware == 'none' or hardware.startswith('planned')):
        ctx.error(
            'safety.estop.hardware',
            f"is '{hardware}': the physical E-stop must be "
            f'installed before the first ground run (E-1); {on_ground}',
            # 'planned_*' waits for hardware to be installed; 'none' is a wrong value.
            pending=hardware.startswith('planned'),
        )
    if ctx.get('safety.estop.sense') == 'none':
        ctx.error(
            'safety.estop.sense',
            f'must not be none: software must see the E-stop (F-12); {on_ground}',
        )
    if ctx.get('sensors.imu.source') == 'none':
        ctx.error(
            'sensors.imu.source',
            f'must not be none: tilt detection needs an IMU (F-13); {on_ground}',
        )


def validate_profile(profile: Profile, mode: str, policy: dict[str, Any] | None = None) -> Report:
    """Validate one profile for one mode; the report lists every finding with its path."""
    _check_mode(mode)
    if policy is None:
        policy = load_policy(_config_dir_of(profile))
    else:
        validate_policy(policy)
    report = Report()
    check_schema(PROFILE_SCHEMA, profile.data, report, profile.source_of)
    ctx = Context(
        profile.data, mode, modes.MODE_SUBSYSTEMS[mode], report, profile.source_of, policy
    )

    declared_id = ctx.get('profile.id')
    if isinstance(declared_id, str) and declared_id != profile.id:
        ctx.error(
            'profile.id',
            f"is '{declared_id}' but the file is profiles/{profile.id}.yaml "
            '(a child profile must set its own id)',
        )
    status = ctx.get('profile.status')
    if status == 'draft':
        ctx.error(
            'profile.status',
            'draft profiles cannot be launched in any mode (profiles/README.md rule 3)',
        )
    elif status == 'deprecated':
        ctx.warning('profile.status', 'profile is deprecated')

    modes.apply(ctx)
    check_bounds(ctx)
    _check_slots(ctx)
    _check_clock(ctx)
    _check_real_vehicle(ctx)
    return report


# ------------------------------------------------------------------------------------- site


def _unique_ids(ctx: Context, list_path: str) -> set[str]:
    items = ctx.get(list_path)
    ids = [i.get('id') for i in items if isinstance(i, dict)] if isinstance(items, list) else []
    for duplicate in sorted({str(i) for i in ids if ids.count(i) > 1}):
        ctx.error(list_path, f"duplicate id '{duplicate}'")
    return {i for i in ids if isinstance(i, str)}


def _check_file(ctx: Context, site: Site, path: tuple[str | int, ...], reason: str) -> None:
    relative = ctx.get(path)
    if not isinstance(relative, str) or is_tbd(relative):
        return
    target = (site.directory / relative).resolve()
    if not target.is_relative_to(site.directory.resolve()):
        ctx.error(path, f'{relative!r} points outside the site directory')
    elif not target.is_file():
        ctx.error(
            path,
            f'file {relative!r} does not exist in {site.label.rsplit("/", 1)[0]}/; '
            f"mode '{ctx.mode}' needs it ({reason})",
            pending=True,  # produced later (map_saver, mask editor), not a wrong value
        )


def validate_site(site: Site, mode: str, profile: Profile | None = None) -> Report:
    """Validate a site for a mode (and against the vehicle's limits when a profile is given)."""
    _check_mode(mode)
    report = Report()
    check_schema(SITE_SCHEMA, site.data, report, lambda _path: site.label)
    ctx = Context(site.data, mode, modes.MODE_SUBSYSTEMS[mode], report, lambda _p: site.label, {})

    declared_id = ctx.get('site.id')
    if isinstance(declared_id, str) and declared_id != site.id:
        ctx.error('site.id', f"is '{declared_id}' but the directory is sites/{site.id}/")
    if ctx.get('site.status') == 'draft':
        ctx.warning('site.status', 'site is still a draft')

    zone_ids = _unique_ids(ctx, 'zones')
    _unique_ids(ctx, 'stations')
    for list_path, keys in (('stations', ('zone',)), ('portals', ('from', 'to'))):
        items = ctx.get(list_path)
        for index, item in enumerate(items if isinstance(items, list) else []):
            for key in keys:
                ref = item.get(key) if isinstance(item, dict) else None
                if isinstance(ref, str) and ref not in zone_ids:
                    ctx.error((list_path, index, key), f"unknown zone '{ref}'")

    if profile is not None:
        site_max, vehicle_max = (
            ctx.get('speed.default_max_mps'),
            profile.data.get('limits', {}).get('max_linear_mps'),
        )
        if is_number(site_max) and is_number(vehicle_max) and site_max > vehicle_max:
            ctx.warning(
                'speed.default_max_mps',
                f'{site_max} is above the vehicle limit {vehicle_max}; the vehicle limit applies',
            )

    if mode not in modes.SITE_MODES:
        return report
    zones = ctx.get('zones')
    zones = zones if isinstance(zones, list) else []
    if not zones:
        ctx.error('zones', f"mode '{mode}' needs at least one zone")
    for index in range(len(zones)):
        ctx.require(('zones', index, 'map'), 'map file of the zone')

    if mode in ('navigation', 'mission'):
        for index, zone in enumerate(zones):
            if isinstance(zone, dict) and zone.get('localization') in ('amcl', 'slam_toolbox'):
                _check_file(ctx, site, ('zones', index, 'map'), 'saved map to localize on')
            _check_file(ctx, site, ('zones', index, 'route_graph'), 'route graph')
        speed_zones = ctx.get('speed.zones')
        for index in range(len(speed_zones) if isinstance(speed_zones, list) else 0):
            _check_file(ctx, site, ('speed', 'zones', index, 'mask'), 'speed filter mask')
        _check_file(ctx, site, ('keepout', 'mask'), 'keepout filter mask')
        ctx.require('speed.default_max_mps', 'site speed limit')
        ctx.require('operation.goal_tolerance', 'goal checker')

    if mode == 'mission':
        stations = ctx.get('stations')
        stations = stations if isinstance(stations, list) else []
        types = {s.get('type') for s in stations if isinstance(s, dict)}
        for wanted in ('base', 'dropoff'):
            if wanted not in types:
                ctx.error('stations', f"mode 'mission' needs at least one '{wanted}' station")
        for index in range(len(stations)):
            ctx.require(('stations', index, 'pose'), 'station pose')
        for key in ('pickup_timeout_s', 'loading_timeout_s', 'blocked_timeout_s'):
            ctx.require(f'operation.{key}', 'delivery state machine')
    return report


# ---------------------------------------------------------------------------------- combined


def validate(
    profile: Profile, mode: str, site: Site | None = None, policy: dict[str, Any] | None = None
) -> Report:
    """Validate profile x site x mode. A mode that drives on a map needs a site."""
    report = validate_profile(profile, mode, policy)
    if site is not None:
        report.extend(validate_site(site, mode, profile))
    elif mode in modes.SITE_MODES:
        report.error('<site>', f"mode '{mode}' needs a site (site:=<id>)")
    return report


def tbd_checklist(profile: Profile, policy: dict[str, Any] | None = None) -> dict[str, list[str]]:
    """
    Map every TBD field of the profile to the modes that cannot start while it stays TBD.

    This is the "fill in when the hardware arrives" list; an empty list means no mode needs the
    field yet.
    """
    needed_in: dict[str, list[str]] = {format_path(path): [] for path in tbd_paths(profile.data)}
    for mode in modes.MODES:
        report = validate_profile(profile, mode, policy)
        for issue in report.errors:
            if issue.path in needed_in and issue.message.startswith('is TBD'):
                needed_in[issue.path].append(mode)
    return needed_in


@dataclass(frozen=True)
class ValidatedConfig:
    """A profile x site x mode that passed validation; the only input `all_params` accepts."""

    profile: Profile
    site: Site | None
    mode: str
    report: Report  # warnings and infos that did not block the launch


def ensure_valid(
    profile: Profile, mode: str, site: Site | None = None, policy: dict[str, Any] | None = None
) -> ValidatedConfig:
    """Validate; raise ConfigError listing every error if anything blocks the launch."""
    report = validate(profile, mode, site, policy)
    if not report.ok:
        where = f"profile '{profile.id}'" + (f", site '{site.id}'" if site else '')
        raise ConfigError(
            f"configuration rejected: {where}, mode '{mode}' ({len(report.errors)} error(s))",
            report,
        )
    return ValidatedConfig(profile, site, mode, report)


def load_validated(
    profile_id: str, mode: str, site_id: str | None = None, config_dir: Path | str | None = None
) -> ValidatedConfig:
    """Load and validate (the launch-time entry point, F-17)."""
    profile = load_profile(profile_id, config_dir)
    site = load_site(site_id, config_dir) if site_id else None
    return ensure_valid(profile, mode, site)
