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
Pure functions that turn a profile (and site) into ROS 2 node parameters.

Every value comes from the profile; a missing or TBD input raises ConfigError instead of
falling back to a default (T-004 review K6: a default would silently fill a missing safety
value). Doubles are emitted as float on purpose: rclcpp rejects an integer for a parameter
declared as double, so `max_linear_mps: 1` in YAML must not reach a node as int.

Parameter names were checked against the packages installed on the Jetson (2026-11-19):
diff_drive_controller 4.43.1, realsense2_camera 4.59.1, rplidar_ros 2.1.0.
"""

from __future__ import annotations

import math
from typing import Any

from . import modes, plugins
from .report import ConfigError, Report
from .tree import get, MISSING, parse_path, tbd_paths
from .validation import ValidatedConfig

# contracts/tf_tree.yaml: EKF owns odom -> base_footprint; diff_drive_controller must not
# publish that TF and reports odometry in the same frames.
ODOM_FRAME = 'odom'
BASE_FRAME = 'base_footprint'

# Controller instance names; launch (T-019) imports them from here so spawners and the
# generated YAML cannot drift apart. The drive controller name is the profile's
# `drive.controller`, which the schema limits to the types listed here.
CONTROLLER_TYPES = {'diff_drive_controller': 'diff_drive_controller/DiffDriveController'}
DIFF_DRIVE_CONTROLLER = 'diff_drive_controller'
JOINT_STATE_BROADCASTER = 'joint_state_broadcaster'

# realsense2_camera `unite_imu_method`: 0 none, 1 copy, 2 linear_interpolation.
_UNITE_IMU_METHOD = {'none': 0, 'copy': 1, 'linear_interpolation': 2}

# A params file key that applies to whichever node loads the file.
ANY_NODE = '/**'


def _fail(dotted: str, problem: str, purpose: str) -> ConfigError:
    report = Report()
    report.error(dotted, f'{problem}; needed to generate {purpose} parameters')
    return ConfigError(f'cannot generate {purpose} parameters', report)


def _require(data: dict[str, Any], dotted: str, purpose: str) -> Any:  # noqa: ANN401 (YAML value)
    value = get(data, parse_path(dotted))
    if value is MISSING or value is None or tbd_paths(value):
        raise _fail(dotted, 'is missing or TBD', purpose)
    return value


def _float(data: dict[str, Any], dotted: str, purpose: str) -> float:
    """Return a finite number as float; NaN would disable a timeout, bool is not a number."""
    value = _require(data, dotted, purpose)
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise _fail(dotted, f'must be a finite number, got {value!r}', purpose)
    return float(value)


def _int(data: dict[str, Any], dotted: str, purpose: str) -> int:
    value = _require(data, dotted, purpose)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _fail(dotted, f'must be an integer, got {value!r}', purpose)
    return value


def _bool(data: dict[str, Any], dotted: str, purpose: str) -> bool:
    value = _require(data, dotted, purpose)
    if not isinstance(value, bool):  # bool('false') is True
        raise _fail(dotted, f'must be true or false, got {value!r}', purpose)
    return value


def _use_sim_time(data: dict[str, Any], purpose: str) -> bool:
    return _bool(data, 'clock.use_sim_time', purpose)


# --------------------------------------------------------------------------- ros2_control


def diff_drive_controller_params(data: dict[str, Any]) -> dict[str, Any]:
    """Return diff_drive_controller parameters: two wheels per side (skid steer)."""
    what = DIFF_DRIVE_CONTROLLER
    joints = _require(data, 'drive.wheel_joints', what)
    max_linear = _float(data, 'limits.max_linear_mps', what)
    max_angular = _float(data, 'limits.max_angular_rps', what)
    radius_multiplier = _float(data, 'drive.odometry.wheel_radius_multiplier', what)
    return {
        'use_sim_time': _use_sim_time(data, what),
        'left_wheel_names': [joints['front_left'], joints['rear_left']],
        'right_wheel_names': [joints['front_right'], joints['rear_right']],
        'wheel_separation': _float(data, 'mechanics.track_width_m', what),
        'wheel_radius': _float(data, 'mechanics.wheel_radius_m', what),
        'wheel_separation_multiplier': _float(
            data, 'drive.odometry.wheel_separation_multiplier', what
        ),
        'left_wheel_radius_multiplier': radius_multiplier,
        'right_wheel_radius_multiplier': radius_multiplier,
        'odom_frame_id': ODOM_FRAME,
        'base_frame_id': BASE_FRAME,
        'enable_odom_tf': False,
        'publish_rate': _float(data, 'drive.control_rate_hz', what),
        # Second line of defence behind the arbiter (F-04): stop if commands stop arriving.
        'cmd_vel_timeout': _float(data, 'safety.cmd_timeout_s', what),
        # Velocity caps only. Acceleration ramps live in motion_arbiter alone (ADR-0004): a
        # second limiter here would also stretch the arbiter's stop ramp.
        'linear.x.max_velocity': max_linear,
        'linear.x.min_velocity': -max_linear,
        'angular.z.max_velocity': max_angular,
        'angular.z.min_velocity': -max_angular,
    }


def controllers_params(data: dict[str, Any]) -> dict[str, Any]:
    """Return a full controllers YAML document (controller_manager + controller sections)."""
    what = 'controller_manager'
    use_sim_time = _use_sim_time(data, what)
    rate = _int(data, 'drive.control_rate_hz', what)
    controller = _require(data, 'drive.controller', what)
    if controller != DIFF_DRIVE_CONTROLLER:
        raise ConfigError(f'no parameter generator for drive.controller {controller!r}')
    return {
        'controller_manager': {
            'ros__parameters': {
                'update_rate': rate,
                'use_sim_time': use_sim_time,
                controller: {'type': CONTROLLER_TYPES[controller]},
                JOINT_STATE_BROADCASTER: {'type': 'joint_state_broadcaster/JointStateBroadcaster'},
            }
        },
        controller: {'ros__parameters': diff_drive_controller_params(data)},
        JOINT_STATE_BROADCASTER: {'ros__parameters': {'use_sim_time': use_sim_time}},
    }


# -------------------------------------------------------------------------------- sensors


def _driver(data: dict[str, Any], sensor: str, slot: str) -> plugins.Plugin | None:
    """Return the sensor's driver plugin, or None when the sensor has no driver node to run."""
    if get(data, ('sensors', sensor, 'enabled')) is not True:
        return None
    name = _require(data, f'sensors.{sensor}.driver', sensor)
    plugin = plugins.find(slot, name)
    if plugin is None:
        raise ConfigError(f'unknown {slot} driver {name!r}')
    return None if plugin.simulated else plugin


def lidar_params(data: dict[str, Any]) -> dict[str, Any] | None:
    """Return lidar driver parameters, or None if disabled or simulated."""
    plugin = _driver(data, 'lidar', 'lidar')
    if plugin is None:
        return None
    what = f'lidar ({plugin.name})'
    params: dict[str, Any] = {
        'use_sim_time': _use_sim_time(data, what),
        'serial_port': _require(data, 'sensors.lidar.port', what),
        'serial_baudrate': _int(data, 'sensors.lidar.baud', what),
        'frame_id': _require(data, 'sensors.lidar.frame_id', what),
    }
    if plugin.name == 'sllidar_ros2':
        # ASSUMPTION(T-005, verify in T-016): sllidar_ros2 shares rplidar_ros names plus
        # channel_type; it is not installed on the Jetson, so confirm before selecting it.
        params['channel_type'] = 'serial'
    return params


def depth_camera_params(data: dict[str, Any]) -> dict[str, Any] | None:
    """Return realsense2_camera parameters, or None if disabled or simulated."""
    plugin = _driver(data, 'depth_camera', 'depth_camera')
    if plugin is None:
        return None
    what = f'depth camera ({plugin.name})'
    depth = _require(data, 'sensors.depth_camera.depth', what)
    color = _require(data, 'sensors.depth_camera.color', what)
    imu = _require(data, 'sensors.depth_camera.imu', what)
    params: dict[str, Any] = {
        'use_sim_time': _use_sim_time(data, what),
        'camera_name': _require(data, 'sensors.depth_camera.frame_prefix', what),
        'publish_tf': _bool(data, 'sensors.depth_camera.publish_tf', what),
        'enable_depth': True,
        'depth_module.depth_profile': f'{depth["width"]}x{depth["height"]}x{depth["fps"]}',
        'depth_qos': 'SENSOR_DATA',
        'depth_info_qos': 'SENSOR_DATA',
        'enable_color': bool(color['enabled']),
        'pointcloud.enable': _bool(data, 'sensors.depth_camera.pointcloud', what),
        'enable_gyro': bool(imu['enabled']),
        'enable_accel': bool(imu['enabled']),
        'unite_imu_method': _UNITE_IMU_METHOD[imu['unite']],
        'imu_qos': 'SENSOR_DATA',
    }
    if color['enabled']:
        params['rgb_camera.color_profile'] = f'{color["width"]}x{color["height"]}x{color["fps"]}'
        params['color_qos'] = 'SENSOR_DATA'
        params['color_info_qos'] = 'SENSOR_DATA'
    serial = get(data, ('sensors', 'depth_camera', 'serial'))
    if isinstance(serial, str | int) and not tbd_paths(serial) and serial != 'none':
        params['serial_no'] = str(serial)  # optional: without it the first camera found is used
    return params


def imu_adapter_params(data: dict[str, Any]) -> dict[str, Any] | None:
    """Return ImuOpticalToRep103 parameters for a real camera-housed IMU, or None (ADR-0011)."""
    if get(data, ('sensors', 'imu', 'source')) != 'depth_camera':
        return None
    if _driver(data, 'depth_camera', 'depth_camera') is None:
        return None
    what = 'imu_optical_to_rep103'
    prefix = _require(data, 'sensors.depth_camera.frame_prefix', what)
    target = _require(data, 'sensors.imu.frame_id', what)
    return {
        'use_sim_time': _use_sim_time(data, what),
        'source_frame': f'{prefix}_imu_optical_frame',
        'target_frame': str(target),
    }


# ----------------------------------------------------------------------------------- safety


def motion_arbiter_params(
    data: dict[str, Any], site: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Return motion_arbiter limits (docs/05 section 3). Site speed is added when given."""
    what = 'motion_arbiter'
    params: dict[str, Any] = {'use_sim_time': _use_sim_time(data, what)}
    for key in (
        'cmd_timeout_s',
        'state_timeout_s',
        'speed_limit_floor_mps',
        'heartbeat_hz',
        'degraded_max_linear_mps',
    ):
        params[key] = _float(data, f'safety.{key}', what)
    for key in (
        'max_linear_mps',
        'max_angular_rps',
        'max_linear_accel_mps2',
        'max_linear_decel_mps2',
        'max_angular_accel_rps2',
        'teleop_max_linear_mps',
    ):
        params[key] = _float(data, f'limits.{key}', what)
    if site is not None:
        params['site_max_linear_mps'] = _float(site, 'speed.default_max_mps', f'{what} (site)')
    return params


# ---------------------------------------------------------------------------------- bundle


def all_params(config: ValidatedConfig) -> dict[str, Any]:
    """
    Return every parameter document the validated configuration's mode needs.

    Only a ValidatedConfig is accepted (from load_validated/ensure_valid), so a launch file
    cannot generate parameters for a draft or rejected profile. Each value is a ROS 2
    params-file document; node-level documents use the `/**` key so the launch file decides
    the node name, the controllers document names its controllers.
    """
    if not isinstance(config, ValidatedConfig) or not config.report.ok:
        raise ConfigError('all_params() needs a ValidatedConfig (use load_validated)')
    profile, mode, site = config.profile, config.mode, config.site
    data = profile.data
    site_data = site.data if site is not None else None
    documents: dict[str, Any] = {
        'motion_arbiter': {ANY_NODE: {'ros__parameters': motion_arbiter_params(data, site_data)}},
    }
    if modes.needs_kinematics(mode):
        documents['controllers'] = controllers_params(data)
    for label, generate in (
        ('lidar', lidar_params),
        ('depth_camera', depth_camera_params),
        ('imu_adapter', imu_adapter_params),
    ):
        params = generate(data)
        if params is not None:
            documents[label] = {ANY_NODE: {'ros__parameters': params}}
    return documents


def health_monitor_params(data: dict[str, Any]) -> dict[str, Any]:
    """Build the ordered T-018 input policy. Never default unknown hardware thresholds."""
    from .description import imu_pose, SENSOR_MODELS
    from .loader import read_yaml, resolve_config_dir

    purpose = 'health_monitor'
    wd = _require(data, 'safety.watchdogs', purpose)
    topics = (
        '/sensors/lidar/scan',
        '/sensors/depth/image',
        '/sensors/imu/data',
        '/platform/odom/wheel',
        '/platform/motor_states',
        '/safety/estop_hw',
    )
    if set(wd) != set(topics):
        raise _fail('safety.watchdogs', 'unsupported or missing monitor input', purpose)
    params = {
        'use_sim_time': _use_sim_time(data, purpose),
        'timeouts': [float(wd[t]['timeout_s']) for t in topics],
        'recoveries': [float(wd[t]['recovery_s']) for t in topics],
        'reactions': [wd[t]['reaction'] for t in topics],
        'wheels': list(_require(data, 'drive.wheel_joints', purpose).values()),
    }
    for name in ('heartbeat_hz', 'tilt_estop_deg', 'degraded_max_linear_mps', 'cmd_timeout_s'):
        params[name] = _float(data, 'safety.' + name, purpose)
    for name in ('slow_c', 'stop_c', 'stall_current_a', 'stall_velocity_rps', 'stall_s'):
        params[name] = _float(data, 'safety.health.' + name, purpose)
    params['thermal_path'] = _require(data, 'safety.health.thermal_path', purpose)
    pose = imu_pose(data, read_yaml(resolve_config_dir(None) / SENSOR_MODELS))
    if pose is None:
        raise _fail('sensors.imu', 'missing mounting transform', purpose)
    params['imu_rpy'] = [float(v) for v in pose.rpy]
    return params
