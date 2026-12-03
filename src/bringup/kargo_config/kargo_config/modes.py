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
Mode requirement table: mode -> subsystems -> fields that may not be TBD.

The subsystem lists mirror docs/01_mimari.md section 5. A field is only required when a
subsystem that consumes it runs, so a vehicle can be bench-tested before its wheels are
measured (profiles/README.md rule 2).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import policy
from .context import Context, is_number

MODES: tuple[str, ...] = ('bench', 'teleop', 'mapping', 'navigation', 'mission')

_BENCH = ('platform', 'sensors', 'safety', 'diagnostics')
_NAVIGATION = (*_BENCH, 'estimation', 'localization', 'navigation')

MODE_SUBSYSTEMS: dict[str, tuple[str, ...]] = {
    'bench': _BENCH,
    'teleop': (*_BENCH, 'teleop'),
    'mapping': (*_BENCH, 'teleop', 'estimation', 'slam'),
    'navigation': _NAVIGATION,
    'mission': (*_NAVIGATION, 'compartment', 'access', 'mission'),
}

# Modes that need a site file (a map to build, a map to drive on, stations to drive to).
SITE_MODES: tuple[str, ...] = ('mapping', 'navigation', 'mission')


@dataclass(frozen=True)
class Need:
    """Fields (dotted paths) that must be set; `when` names a bool that gates the need."""

    paths: tuple[str, ...]
    reason: str
    when: str | None = None


KINEMATICS = Need(
    ('mechanics.wheel_radius_m', 'mechanics.track_width_m', 'drive.odometry'),
    'diff_drive_controller kinematics',
)
_LIDAR_GEOMETRY = Need(
    ('sensors.lidar.revision', 'sensors.lidar.mount', 'sensors.lidar.range_m'),
    'lidar geometry for scan matching',
    when='sensors.lidar.enabled',
)
_FOOTPRINT = Need(('mechanics.footprint_m',), 'robot footprint for costmaps')

# Everything kargo_config.description reads to build the URDF (ADR-0010). Required where the
# TF geometry is consumed (EKF, scan matching, costmaps); tests keep this list and the generator
# in step. Bench/teleop handling of a TBD geometry is decided with robot.launch.py (T-019).
_DESCRIPTION = 'robot description (URDF/TF geometry)'
ROBOT_DESCRIPTION: tuple[Need, ...] = (
    Need(
        (
            'mechanics.wheel_radius_m',
            'mechanics.track_width_m',
            'mechanics.wheelbase_m',
            'mechanics.wheel_width_m',
            'mechanics.body_size_m',
            'mechanics.body_center_x_m',
            'mechanics.body_ground_clearance_m',
            'compartment.mount',
            'compartment.size_m',
            'drive.hardware_plugin',
            'drive.wheel_joints',
            'sensors.imu.source',
        ),
        _DESCRIPTION,
    ),
    Need(
        ('sensors.lidar.model', 'sensors.lidar.frame_id', 'sensors.lidar.mount'),
        _DESCRIPTION,
        when='sensors.lidar.enabled',
    ),
    Need(
        (
            'sensors.depth_camera.model',
            'sensors.depth_camera.frame_prefix',
            'sensors.depth_camera.mount',
        ),
        _DESCRIPTION,
        when='sensors.depth_camera.enabled',
    ),
)

SUBSYSTEM_NEEDS: dict[str, tuple[Need, ...]] = {
    'platform': (
        Need(
            (
                'drive.hardware_plugin',
                'drive.controller',
                'drive.control_rate_hz',
                'drive.wheel_joints',
            ),
            'ros2_control',
        ),
    ),
    'sensors': (
        Need(
            ('sensors.lidar.enabled', 'sensors.depth_camera.enabled', 'sensors.imu.source'),
            'which sensors run',
        ),
        Need(('sensors.lidar.driver',), 'lidar driver', when='sensors.lidar.enabled'),
        Need(
            ('sensors.depth_camera.driver',),
            'depth camera driver',
            when='sensors.depth_camera.enabled',
        ),
    ),
    'safety': (
        Need(('clock.use_sim_time',), 'clock source for watchdogs'),
        Need(
            (
                'limits.max_linear_mps',
                'limits.max_angular_rps',
                'limits.max_linear_accel_mps2',
                'limits.max_linear_decel_mps2',
                'limits.max_angular_accel_rps2',
                'limits.teleop_max_linear_mps',
            ),
            'motion_arbiter limits',
        ),
        Need(
            (
                'safety.cmd_timeout_s',
                'safety.state_timeout_s',
                'safety.speed_limit_floor_mps',
                'safety.heartbeat_hz',
                'safety.watchdogs',
                'safety.degraded_max_linear_mps',
                'safety.tilt_estop_deg',
                'safety.estop.hardware',
                'safety.estop.sense',
            ),
            'safety layer',
        ),
    ),
    'diagnostics': (),
    'teleop': (KINEMATICS,),
    'estimation': (
        KINEMATICS,
        Need(('sensors.imu.frame_id',), 'EKF IMU input'),
        *ROBOT_DESCRIPTION,
    ),
    'slam': (_LIDAR_GEOMETRY, _FOOTPRINT, *ROBOT_DESCRIPTION),
    'localization': (_LIDAR_GEOMETRY, *ROBOT_DESCRIPTION),
    'navigation': (
        KINEMATICS,
        _FOOTPRINT,
        *ROBOT_DESCRIPTION,
        Need(
            ('sensors.depth_camera.mount',),
            'depth obstacle geometry',
            when='sensors.depth_camera.enabled',
        ),
    ),
    'compartment': (
        Need(
            ('compartment.lock.backend', 'compartment.lid_sensor.backend'), 'compartment backends'
        ),
    ),
    'access': (
        Need(
            (
                'access.providers',
                'access.pin_length',
                'access.max_failed_attempts',
                'access.lockout_s',
                'hmi.keypad.backend',
            ),
            'courier/recipient authentication',
        ),
    ),
    'mission': (),
}


# ----------------------------------------------------------------- capability/consistency


def _not_above(ctx: Context, path: str, limit_path: str) -> None:
    value, limit = ctx.get(path), ctx.get(limit_path)
    if is_number(value) and is_number(limit) and value > limit:
        ctx.error(path, f'{value} exceeds {limit_path} ({limit})')


def _needs_lidar(ctx: Context) -> None:
    if ctx.get('sensors.lidar.enabled') is False:
        ctx.error(
            'sensors.lidar.enabled',
            f"must be true: mode '{ctx.mode}' scan-matches against lidar data",
        )


def _check_safety(ctx: Context) -> None:
    watchdogs = ctx.get('safety.watchdogs')
    if isinstance(watchdogs, dict) and not watchdogs:
        ctx.error('safety.watchdogs', 'at least one topic watchdog is required')
    policy.check_watchdogs(ctx)
    policy.check_command_timeout(ctx)
    # Every reduced speed goes to motion_arbiter in every mode (an operator can switch to
    # MANUAL during navigation), so these are checked whenever safety runs.
    _not_above(ctx, 'safety.degraded_max_linear_mps', 'limits.max_linear_mps')
    _not_above(ctx, 'safety.speed_limit_floor_mps', 'safety.degraded_max_linear_mps')
    _not_above(ctx, 'limits.teleop_max_linear_mps', 'limits.max_linear_mps')
    accel, decel = ctx.get('limits.max_linear_accel_mps2'), ctx.get('limits.max_linear_decel_mps2')
    if is_number(accel) and is_number(decel) and decel < accel:
        ctx.error(
            'limits.max_linear_decel_mps2',
            f'{decel} is below max_linear_accel_mps2 ({accel}); braking must be at least '
            'as steep as accelerating (docs/05)',
        )


def _check_access(ctx: Context) -> None:
    providers = ctx.get('access.providers')
    if isinstance(providers, list) and not providers:
        ctx.error('access.providers', 'at least one credential provider is required')


SUBSYSTEM_CHECKS: dict[str, tuple[Callable[[Context], None], ...]] = {
    'safety': (_check_safety,),
    'slam': (_needs_lidar,),
    'localization': (_needs_lidar,),
    'access': (_check_access,),
}


def needs_kinematics(mode: str) -> bool:
    """Return True when the mode commands body velocities through diff_drive_controller."""
    return any(KINEMATICS in SUBSYSTEM_NEEDS[s] for s in MODE_SUBSYSTEMS[mode])


def apply(ctx: Context) -> None:
    """Run the requirement table and capability checks for every subsystem of ctx.mode."""
    for subsystem in ctx.subsystems:
        for need in SUBSYSTEM_NEEDS[subsystem]:
            if need.when is not None and not ctx.is_true(need.when):
                continue
            for path in need.paths:
                ctx.require(path, f'{subsystem}: {need.reason}')
        for check in SUBSYSTEM_CHECKS.get(subsystem, ()):
            check(ctx)
