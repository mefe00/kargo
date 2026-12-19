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
Shape of a vehicle profile (profiles/README.md).

Only types and physical sanity (e.g. a radius is > 0) live here. Which fields a mode needs is in
`modes.py`; which fields a plugin needs is in `plugins.py`; tunable safety bounds are in
`params/validation_policy.yaml`.
"""

from __future__ import annotations

from .schema import Bool, Map, Node, Num, Scalar, Seq, Str

ID_PATTERN = r'[a-z0-9][a-z0-9_]*'
FRAME_PATTERN = r'[a-z][a-z0-9_]*'
DEVICE_PATTERN = r'/dev/\S+'
TOPIC_PATTERN = r'(/[A-Za-z][A-Za-z0-9_]*)+'

STATUSES = ('active', 'draft', 'deprecated')
WHEELS = ('front_left', 'front_right', 'rear_left', 'rear_right')
CHANNELS = ('L', 'R')
WATCHDOG_REACTIONS = ('degraded', 'stop', 'fault')  # mildest first; see modes.REACTION_RANK
# planned_* = ordered/designed but not installed yet (blocks every ground mode, E-1).
ESTOP_HARDWARE = ('mushroom_button_power_cut', 'planned_mushroom_power_cut', 'none')
ACCELERATORS = ('gpu', 'vic', 'nvdec', 'nvenc', 'dla0', 'dla1', 'pva')

POSITIVE = Num(gt=0)
NON_NEGATIVE = Num(ge=0)
POSITIVE_INT = Num(integer=True, gt=0)
GPIO_LINE = Num(integer=True, ge=0)
FRAME = Str(pattern=FRAME_PATTERN)
DEVICE = Str(pattern=DEVICE_PATTERN)
VEC3 = Seq(Num(), min_len=3, max_len=3)
SIZE3 = Seq(POSITIVE, min_len=3, max_len=3)  # box [x, y, z] in metres
# Pose relative to base_link (contracts/tf_tree.yaml mount_reference, ADR-0010): xyz in metres,
# rpy in radians (fixed-axis roll, pitch, yaw as in URDF). Measuring: z = height above floor
# minus mechanics.wheel_radius_m, because base_link sits on the axle line.
MOUNT = Map({'xyz': VEC3, 'rpy': VEC3}, required=('xyz', 'rpy'))
RESOLUTION = Map({'width': POSITIVE_INT, 'height': POSITIVE_INT, 'fps': POSITIVE_INT})


def _per_channel(node: Node) -> Map:
    return Map(dict.fromkeys(CHANNELS, node), required=CHANNELS)


_DRIVE = Map(
    {
        'hardware_plugin': Str(),
        'controller': Str(choices=('diff_drive_controller',)),  # see params.CONTROLLER_TYPES
        'control_rate_hz': POSITIVE_INT,
        'wheel_joints': Map(
            {wheel: Str(pattern=FRAME_PATTERN) for wheel in WHEELS}, required=WHEELS
        ),
        # HoverboardUartSystem
        'boards': Seq(
            Map(
                {
                    'name': Str(pattern=ID_PATTERN),
                    'port': DEVICE,
                    'baud': POSITIVE_INT,
                    'channel_map': _per_channel(Str(choices=WHEELS)),
                    'invert': _per_channel(Bool()),
                },
                required=('name', 'port', 'baud', 'channel_map', 'invert'),
            )
        ),
        'firmware': Map(
            {
                'variant': Str(),
                'flashed': Bool(),
                'protocol': Str(),
                'serial_port_on_board': Str(),
                'control_type': Str(choices=('foc', 'sin', 'com')),
                'control_mode': Str(choices=('vlt', 'spd', 'trq')),
                'mixing': Str(),
                'command_range': Seq(Num(integer=True), min_len=2, max_len=2),
                'command_units_per_rad_s': POSITIVE,
                'feedback_layout': Str(choices=('v7_24', 'v7_odom_28')),
                'feedback_sign_vs_cmd': _per_channel(Num(integer=True, choices=(-1, 1))),
                'feedback_units': Map(values=Str()),
                'serial_timeout_ms': POSITIVE,
                'inactivity_poweroff_min': NON_NEGATIVE,
                'overtemp_poweroff_c': POSITIVE,
            }
        ),
        # CanFdMotorSystem
        'bus': Map(
            {'interface': Str(), 'bitrate_nominal': POSITIVE_INT, 'bitrate_data': POSITIVE_INT}
        ),
        'nodes': Seq(
            Map(
                {'joint': Str(pattern=FRAME_PATTERN), 'node_id': Num(integer=True, ge=0)},
                required=('joint', 'node_id'),
            )
        ),
        'protocol': Str(),
        'odometry': Map(
            {'wheel_separation_multiplier': POSITIVE, 'wheel_radius_multiplier': POSITIVE}
        ),
    }
)

_LIDAR = Map(
    {
        'enabled': Bool(),
        'model': Str(),
        'revision': Scalar(),
        'driver': Str(),
        'port': DEVICE,
        'baud': POSITIVE_INT,
        'frame_id': FRAME,
        'mount': MOUNT,
        'range_m': Map({'min': NON_NEGATIVE, 'max': POSITIVE}, required=('min', 'max')),
        'scan_hz': POSITIVE,
        'environment': Str(),
    }
)

_DEPTH_CAMERA = Map(
    {
        'enabled': Bool(),
        'model': Str(),
        'driver': Str(),
        'serial': Scalar(),
        'frame_prefix': FRAME,
        'publish_tf': Bool(),
        'mount': MOUNT,
        'depth': RESOLUTION,
        'color': Map(
            {'enabled': Bool(), 'width': POSITIVE_INT, 'height': POSITIVE_INT, 'fps': POSITIVE_INT}
        ),
        'pointcloud': Bool(),
        'imu': Map(
            {'enabled': Bool(), 'unite': Str(choices=('none', 'copy', 'linear_interpolation'))}
        ),
    }
)

_SENSORS = Map(
    {
        'lidar': _LIDAR,
        'depth_camera': _DEPTH_CAMERA,
        # mount: only for an IMU on its own board (ecu, ...); an IMU inside another sensor
        # takes that sensor's pose (plugins.Plugin.housing).
        'imu': Map({'source': Str(), 'frame_id': FRAME, 'mount': MOUNT}),
        'gnss': Map({'enabled': Bool(), 'model': Str(), 'corrections': Str()}),
        'range_sensors': Seq(
            Map({'name': Str(pattern=ID_PATTERN), 'type': Str()}, required=('name', 'type'))
        ),
        'environment_sensor': Map({'enabled': Bool(), 'source': Str()}),
    }
)

_SAFETY = Map(
    {
        'estop': Map(
            {
                # Allow-list: an empty or invented value must not slip past the E-1 rule.
                'hardware': Str(choices=ESTOP_HARDWARE),
                'sense': Str(),
                'sense_gpio_chip': Str(),
                'sense_line': GPIO_LINE,
                'sense_active_low': Bool(),
            },
            strict=True,
        ),
        'cmd_timeout_s': POSITIVE,
        'state_timeout_s': POSITIVE,
        'speed_limit_floor_mps': POSITIVE,
        'heartbeat_hz': POSITIVE,
        # T-004 review K5: recovery_s is required, never an implicit 0.
        'watchdogs': Map(
            values=Map(
                {
                    'timeout_s': POSITIVE,
                    'recovery_s': NON_NEGATIVE,
                    'reaction': Str(choices=WATCHDOG_REACTIONS),
                },
                required=('timeout_s', 'recovery_s', 'reaction'),
                strict=True,
            ),
            key_pattern=TOPIC_PATTERN,
        ),
        'degraded_max_linear_mps': POSITIVE,
        'health': Map(
            {
                'slow_c': POSITIVE,
                'stop_c': POSITIVE,
                'stall_s': POSITIVE,
                'stall_current_a': POSITIVE,
                'stall_velocity_rps': POSITIVE,
                'thermal_path': Str(),
            },
            strict=True,
        ),
        'tilt_estop_deg': Num(gt=0, le=90),
    },
    strict=True,
)

PROFILE_SCHEMA = Map(
    {
        'profile': Map(
            {
                'id': Str(tbd=False, pattern=ID_PATTERN),
                'description': Str(),
                'status': Str(tbd=False, choices=STATUSES),
            },
            required=('id', 'status'),
        ),
        # T-004 review K9: hardware profiles must run on the system clock.
        'clock': Map({'use_sim_time': Bool()}, required=('use_sim_time',), strict=True),
        'compute': Map(
            {
                'module': Str(),
                'devkit': Str(),
                'jetpack': Str(),
                'power_mode': Str(),
                'accelerators': Seq(Str(choices=ACCELERATORS)),
                'cuda': Bool(),
            }
        ),
        'mechanics': Map(
            {
                'drive_type': Str(choices=('skid_steer_4wd', 'diff_drive')),
                'wheel_radius_m': POSITIVE,
                'track_width_m': POSITIVE,
                'wheelbase_m': POSITIVE,
                'wheel_width_m': POSITIVE,
                # Chassis box (URDF visual): [length, width, height], centred on base_link in y,
                # its centre body_center_x_m ahead of base_link, its bottom
                # body_ground_clearance_m above the floor (ADR-0010).
                'body_size_m': SIZE3,
                'body_center_x_m': Num(),
                'body_ground_clearance_m': NON_NEGATIVE,
                'mass_kg': POSITIVE,
                'max_payload_kg': NON_NEGATIVE,
                'footprint_m': Seq(Seq(Num(), min_len=2, max_len=2), min_len=3),
            }
        ),
        'limits': Map(
            {
                'max_linear_mps': POSITIVE,
                'max_angular_rps': POSITIVE,
                'max_linear_accel_mps2': POSITIVE,
                'max_linear_decel_mps2': POSITIVE,
                'max_angular_accel_rps2': POSITIVE,
                'teleop_max_linear_mps': POSITIVE,
            },
            strict=True,
        ),
        'drive': _DRIVE,
        'sensors': _SENSORS,
        'perception': Map(
            {
                'detector': Map(
                    {'enabled': Bool(), 'backend': Str(), 'model': Str(), 'rate_hz': POSITIVE}
                ),
            }
        ),
        'compartment': Map(
            {
                'mount': MOUNT,  # compartment_link = centre of the cargo space
                'size_m': SIZE3,  # inner cargo space [length, width, height]
                'lock': Map(
                    {
                        'backend': Str(),
                        'gpio_chip': Str(),
                        'line': GPIO_LINE,
                        'active_high': Bool(),
                        'pulse_ms': POSITIVE,
                        'max_on_ms': POSITIVE,
                    }
                ),
                'lid_sensor': Map(
                    {
                        'backend': Str(),
                        'confirm_key': Str(),
                        'gpio_chip': Str(),
                        'line': GPIO_LINE,
                        'active_low': Bool(),
                    }
                ),
            }
        ),
        'access': Map(
            {
                'providers': Seq(Str()),
                'pin_length': POSITIVE_INT,
                'max_failed_attempts': POSITIVE_INT,
                'lockout_s': NON_NEGATIVE,
            }
        ),
        'hmi': Map(
            {
                'keypad': Map(
                    {
                        'backend': Str(),
                        'gpio_chip': Str(),
                        'row_lines': Seq(GPIO_LINE, min_len=1),
                        'col_lines': Seq(GPIO_LINE, min_len=1),
                        'layout': Seq(Seq(Str(), min_len=1), min_len=1),
                        'scan_hz': POSITIVE,
                        'debounce_ms': NON_NEGATIVE,
                    }
                ),
                'display': Map({'backend': Str()}),
                'buzzer': Map({'backend': Str()}),
            }
        ),
        'safety': _SAFETY,
        'mcu_link': Map(
            {
                'enabled': Bool(),
                'mcu': Str(),
                'transport': Str(choices=('usb_cdc', 'uart', 'spi', 'udp')),
                'heartbeat_timeout_ms': POSITIVE,
            }
        ),
        'connectivity': Map(
            {
                'wifi': Bool(),
                'lte': Bool(),
                'remote_monitoring': Str(),
                'fleet_link': Str(),
            }
        ),
    },
    required=('profile',),
)
