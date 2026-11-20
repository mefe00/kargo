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
Profile -> xacro arguments for the KARGO URDF (kargo_description, ADR-0010).

The xacro in kargo_description is a template with no numbers in it: every dimension, joint name
and plugin arrives here as a string argument. The functions are pure (profile data and the sensor
model catalog in, a dict out), so display.launch.py, the tests and robot.launch.py (T-019) build
the same robot. Every pose is relative to base_link (contracts/tf_tree.yaml mount_reference);
base_link sits on the axle line, in the middle of the four wheels.

Two entry points, on purpose (T-006 safety review):

    args = load_display_args('sim')                   # display: geometry only, no <ros2_control>
    args = description_args(load_validated(...))      # controllers: + the profile's drive plugin
    urdf = xacro.process_file(xacro_path, mappings=args).toxml()

A real drive plugin reaches a URDF only through a fully validated configuration (F-17), the same
rule as params.all_params: controller_manager loads hardware from the first URDF it sees, so a
display URDF must not be able to start motors from a profile that failed validation.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any

from . import modes, plugins
from .loader import load_profile, Profile, read_yaml, resolve_config_dir
from .profile_schema import PROFILE_SCHEMA, WHEELS
from .report import ConfigError, Report
from .schema import check as check_schema
from .tree import format_path, get, MISSING, parse_path, tbd_paths
from .validation import ValidatedConfig

SENSOR_MODELS = Path('params') / 'sensor_models.yaml'
_WHAT = 'robot description'

Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class Pose:
    """A rigid transform as URDF writes it: xyz [m] and fixed-axis roll, pitch, yaw [rad]."""

    xyz: Vec3
    rpy: Vec3


# ------------------------------------------------------------------------------- reading


def _fail(where: str, problem: str) -> ConfigError:
    report = Report()
    report.error(where, f'{problem}; needed to build the {_WHAT}')
    return ConfigError(f'cannot build the {_WHAT}', report)


def _require(tree: dict[str, Any], dotted: str) -> Any:  # noqa: ANN401 (YAML value)
    value = get(tree, parse_path(dotted))
    if value is MISSING or value is None or tbd_paths(value):
        raise _fail(dotted, 'is missing or TBD')
    return value


def _number(value: object, where: str, *, positive: bool = False) -> float:
    """Return a finite float; bool is not a number and NaN would hide a missing value."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise _fail(where, f'must be a finite number, got {value!r}')
    if positive and value <= 0:
        raise _fail(where, f'must be > 0, got {value}')
    return float(value)


def _float(tree: dict[str, Any], dotted: str, *, positive: bool = False) -> float:
    return _number(_require(tree, dotted), dotted, positive=positive)


def _vec3(tree: dict[str, Any], dotted: str, *, positive: bool = False) -> Vec3:
    value = _require(tree, dotted)
    if not isinstance(value, list) or len(value) != 3:
        raise _fail(dotted, f'must be a list of 3 numbers, got {value!r}')
    x, y, z = (_number(v, f'{dotted}[{i}]', positive=positive) for i, v in enumerate(value))
    return (x, y, z)


def _pose(tree: dict[str, Any], dotted: str) -> Pose:
    return Pose(_vec3(tree, f'{dotted}.xyz'), _vec3(tree, f'{dotted}.rpy'))


def _bool(tree: dict[str, Any], dotted: str) -> bool:
    value = _require(tree, dotted)
    if not isinstance(value, bool):
        raise _fail(dotted, f'must be true or false, got {value!r}')
    return value


def _str(tree: dict[str, Any], dotted: str) -> str:
    value = _require(tree, dotted)
    if not isinstance(value, str) or not value:
        raise _fail(dotted, f'must be a non-empty string, got {value!r}')
    return value


def _model(models: dict[str, Any], kind: str, data: dict[str, Any], dotted: str) -> str:
    """Return the catalog path of the profile's sensor model, e.g. `lidar.rplidar_a1m8`."""
    name = _str(data, dotted)
    catalog = models.get(kind)
    if not isinstance(catalog, dict) or name not in catalog:
        raise _fail(dotted, f'no geometry for model {name!r} in {SENSOR_MODELS} ({kind})')
    return f'{kind}.{name}'


# ------------------------------------------------------------------------------ geometry


def _matrix(rpy: Vec3) -> tuple[Vec3, Vec3, Vec3]:
    """Rotation matrix of URDF rpy: R = Rz(yaw) Ry(pitch) Rx(roll)."""
    cr, sr = math.cos(rpy[0]), math.sin(rpy[0])
    cp, sp = math.cos(rpy[1]), math.sin(rpy[1])
    cy, sy = math.cos(rpy[2]), math.sin(rpy[2])
    return (
        (cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr),
        (sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr),
        (-sp, cp * sr, cp * cr),
    )


def _rpy(m: tuple[Vec3, Vec3, Vec3]) -> Vec3:
    pitch = math.atan2(-m[2][0], math.hypot(m[0][0], m[1][0]))
    return (math.atan2(m[2][1], m[2][2]), pitch, math.atan2(m[1][0], m[0][0]))


def _row(r: tuple[Vec3, Vec3, Vec3], i: int, column: Vec3) -> float:
    return r[i][0] * column[0] + r[i][1] * column[1] + r[i][2] * column[2]


def compose(parent: Pose, child: Pose) -> Pose:
    """
    Chain two transforms: `parent` is frame B in A, `child` is frame C in B; return C in A.

    Used for imu_link = camera mount (camera_link in base_link) then the IMU point inside the
    camera (camera_imu_frame in camera_link).
    """
    r = _matrix(parent.rpy)
    c = _matrix(child.rpy)
    x, y, z = (parent.xyz[i] + _row(r, i, child.xyz) for i in range(3))
    columns = [(c[0][j], c[1][j], c[2][j]) for j in range(3)]
    rows = tuple(tuple(_row(r, i, columns[j]) for j in range(3)) for i in range(3))
    return Pose((x, y, z), _rpy(rows))  # type: ignore[arg-type]


def _fmt(*values: float) -> str:
    """Format numbers for URDF attributes: 9 significant digits, no '-0'."""
    return ' '.join(f'{v + 0.0:.9g}' if abs(v) >= 1e-12 else '0' for v in values)


# ----------------------------------------------------------------------------- generator


def _lidar_args(data: dict[str, Any], models: dict[str, Any]) -> dict[str, str]:
    if not _bool(data, 'sensors.lidar.enabled'):
        return {'lidar_enabled': 'false'}
    model = _model(models, 'lidar', data, 'sensors.lidar.model')
    mount = _pose(data, 'sensors.lidar.mount')
    return {
        'lidar_enabled': 'true',
        'lidar_frame': _str(data, 'sensors.lidar.frame_id'),
        'lidar_xyz': _fmt(*mount.xyz),
        'lidar_rpy': _fmt(*mount.rpy),
        'lidar_visual_radius': _fmt(_float(models, f'{model}.visual.radius_m', positive=True)),
        'lidar_visual_length': _fmt(_float(models, f'{model}.visual.length_m', positive=True)),
        'lidar_visual_xyz': _fmt(*_vec3(models, f'{model}.visual.xyz')),
    }


def _camera_args(data: dict[str, Any], models: dict[str, Any]) -> dict[str, str]:
    if not _bool(data, 'sensors.depth_camera.enabled'):
        return {'camera_enabled': 'false'}
    model = _model(models, 'depth_camera', data, 'sensors.depth_camera.model')
    mount = _pose(data, 'sensors.depth_camera.mount')
    args = {
        'camera_enabled': 'true',
        'camera_prefix': _str(data, 'sensors.depth_camera.frame_prefix'),
        'camera_xyz': _fmt(*mount.xyz),
        'camera_rpy': _fmt(*mount.rpy),
        'camera_visual_size': _fmt(*_vec3(models, f'{model}.visual.size_m', positive=True)),
        'camera_visual_xyz': _fmt(*_vec3(models, f'{model}.visual.xyz')),
    }
    for frame in ('depth', 'color', 'imu'):
        pose = _pose(models, f'{model}.frames.{frame}')
        args[f'camera_{frame}_xyz'] = _fmt(*pose.xyz)
        args[f'camera_{frame}_rpy'] = _fmt(*pose.rpy)
    return args


def imu_pose(data: dict[str, Any], models: dict[str, Any]) -> Pose | None:
    """
    Return imu_link relative to base_link, or None when the profile has no IMU.

    An IMU inside another sensor (today the D435i) sits at that sensor's IMU point, so it moves
    with the camera mount; an IMU on its own board (ECU, a flight controller) needs
    `sensors.imu.mount`. Swapping the source is a profile change only.
    """
    source = _str(data, 'sensors.imu.source')
    plugin = plugins.find('imu', source)
    if plugin is None:
        raise _fail('sensors.imu.source', f'unknown IMU source {source!r}')
    if source == 'none':
        return None
    if plugin.housing is None:
        return _pose(data, 'sensors.imu.mount')
    if plugin.housing != 'depth_camera':
        raise _fail('sensors.imu.source', f'no geometry rule for an IMU inside {plugin.housing}')
    if not _bool(data, 'sensors.depth_camera.enabled'):
        raise _fail('sensors.depth_camera.enabled', f'must be true: the {source} IMU is inside it')
    model = _model(models, 'depth_camera', data, 'sensors.depth_camera.model')
    return compose(_pose(data, 'sensors.depth_camera.mount'), _pose(models, f'{model}.frames.imu'))


def geometry_args(data: dict[str, Any], models: dict[str, Any]) -> dict[str, str]:
    """
    Return the xacro arguments for frames and visuals only (`ros2_control` is 'false').

    `models` is the parsed params/sensor_models.yaml. Raises ConfigError naming the first field
    that is missing, TBD or not a number; use check_description() to list them all at once.
    """
    radius = _float(data, 'mechanics.wheel_radius_m', positive=True)
    body = _vec3(data, 'mechanics.body_size_m', positive=True)
    clearance = _float(data, 'mechanics.body_ground_clearance_m')
    if clearance < 0:
        raise _fail('mechanics.body_ground_clearance_m', f'must be >= 0, got {clearance}')
    compartment = _pose(data, 'compartment.mount')
    args = {
        # base_footprint -> base_link: base_link on the axle line (ADR-0010).
        'base_height': _fmt(radius),
        'wheel_radius': _fmt(radius),
        'wheel_width': _fmt(_float(data, 'mechanics.wheel_width_m', positive=True)),
        'wheel_x': _fmt(_float(data, 'mechanics.wheelbase_m', positive=True) / 2),
        'wheel_y': _fmt(_float(data, 'mechanics.track_width_m', positive=True) / 2),
        'body_size': _fmt(*body),
        # Box centre: its bottom is `clearance` above the floor, the floor is `radius` below.
        'body_xyz': _fmt(
            _float(data, 'mechanics.body_center_x_m'), 0.0, clearance + body[2] / 2 - radius
        ),
        'compartment_xyz': _fmt(*compartment.xyz),
        'compartment_rpy': _fmt(*compartment.rpy),
        'compartment_size': _fmt(*_vec3(data, 'compartment.size_m', positive=True)),
        'ros2_control': 'false',
    }
    for wheel in WHEELS:
        args[f'joint_{wheel}'] = _str(data, f'drive.wheel_joints.{wheel}')
    args.update(_lidar_args(data, models))
    args.update(_camera_args(data, models))
    imu = imu_pose(data, models)
    args['imu_enabled'] = 'false' if imu is None else 'true'
    if imu is not None:
        args['imu_frame'] = _str(data, 'sensors.imu.frame_id')
        args['imu_xyz'] = _fmt(*imu.xyz)
        args['imu_rpy'] = _fmt(*imu.rpy)
    return args


# --------------------------------------------------------------------------------- loading


def load_sensor_models(config_dir: Path | str | None = None) -> dict[str, Any]:
    return read_yaml(resolve_config_dir(config_dir) / SENSOR_MODELS)


def _raise_unless_describable(profile: Profile) -> None:
    report = check_description(profile)
    if not report.ok:
        raise ConfigError(f"profile '{profile.id}' cannot build the {_WHAT}", report)


def display_args(profile: Profile, models: dict[str, Any]) -> dict[str, str]:
    """
    Return xacro arguments for display.launch.py: every frame, no <ros2_control> block.

    The profile only has to describe its geometry (no mode is validated), so nothing built from
    these arguments may load hardware.
    """
    _raise_unless_describable(profile)
    return geometry_args(profile.data, models)


def description_args(
    config: ValidatedConfig, models: dict[str, Any] | None = None
) -> dict[str, str]:
    """
    Return xacro arguments for a launch that runs controllers: geometry + the drive plugin.

    Only a ValidatedConfig is accepted (load_validated/ensure_valid), like params.all_params.
    """
    if not isinstance(config, ValidatedConfig) or not config.report.ok:
        raise ConfigError('description_args() needs a ValidatedConfig (use load_validated)')
    profile = config.profile
    _raise_unless_describable(profile)
    if models is None:
        models = load_sensor_models(profile.chain[0].path.parent.parent)  # <config>/profiles/
    data = profile.data
    plugin = _str(data, 'drive.hardware_plugin')
    if plugins.find('drive', plugin) is None:
        raise _fail('drive.hardware_plugin', f'unknown drive plugin {plugin!r}')
    return {**geometry_args(data, models), 'ros2_control': 'true', 'hardware_plugin': plugin}


def check_description(profile: Profile) -> Report:
    """
    Report everything that stops the profile from producing a URDF, all at once.

    Schema errors, a draft profile (rule 3) and every missing or TBD field the description reads
    (modes.ROBOT_DESCRIPTION, plus `sensors.imu.mount` for an IMU on its own board).
    """
    report = Report()
    check_schema(PROFILE_SCHEMA, profile.data, report, profile.source_of)
    if profile.status == 'draft':
        report.error('profile.status', 'draft profiles cannot be launched (README rule 3)')
    data = profile.data
    paths: list[str] = []
    for need in modes.ROBOT_DESCRIPTION:
        if need.when is None or get(data, parse_path(need.when)) is True:
            paths.extend(need.paths)
    imu = plugins.find('imu', get(data, parse_path('sensors.imu.source')))
    if imu is not None and imu.housing is None and imu.name != 'none':
        paths.append('sensors.imu.mount')
    for dotted in paths:
        parts = parse_path(dotted)
        value = get(data, parts)
        if value is MISSING or value is None:
            report.error(dotted, f'is missing; the {_WHAT} needs it', profile.source_of(parts))
            continue
        for leaf in tbd_paths(value, parts):
            report.error(
                format_path(leaf),
                f'is TBD; the {_WHAT} needs it (measure it, Q-07, or use the sim profile)',
                profile.source_of(leaf),
                pending=True,
            )
    return report


def load_display_args(profile_id: str, config_dir: Path | str | None = None) -> dict[str, str]:
    """Load a profile for display; reject it with the full list of problems (see display_args)."""
    config = resolve_config_dir(config_dir)
    return display_args(load_profile(profile_id, config), load_sensor_models(config))
