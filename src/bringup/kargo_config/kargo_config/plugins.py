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
Plugin registry: which backends exist and what each one needs from the profile.

A *slot* is a place in the profile that names a plugin (e.g. `drive.hardware_plugin`). A slot is
active when its subsystem runs in the selected mode (and its `enabled` flag, if any, is true).
Only the active plugin's fields are required (profiles/README.md rule 6), so a sim profile may
inherit `compartment.lock.gpio_chip: TBD` from hardware and still be valid with `MockLock`.

Adding a backend: add a `Plugin(...)` entry below, list it in
contracts/plugin_interfaces.yaml, and give it a sim or mock counterpart.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from .context import Context, is_number
from .profile_schema import WHEELS

Clock = Literal['system', 'sim', 'any']


@dataclass(frozen=True)
class Slot:
    name: str
    selector: str  # dotted path of the field that names the plugin
    subsystem: str  # active when this subsystem runs (see modes.MODE_SUBSYSTEMS)
    enabled: str | None = None  # dotted path of a bool gate, e.g. sensors.lidar.enabled
    interface: str | None = None  # contracts/plugin_interfaces.yaml id, names checked in tests


@dataclass(frozen=True)
class Plugin:
    name: str
    slot: str
    needs: tuple[str, ...] = ()  # dotted paths that must be set (no TBD) while active
    clock: Clock = 'any'  # drive plugins: which clock the whole system must run on
    simulated: bool = False  # data comes from the simulator; no driver node parameters
    mock: bool = False  # stand-in that touches no real device (tests, sim)
    check: Callable[[Context], None] | None = None  # cross-field rules while active
    # IMU sources only: slot of the sensor whose housing holds this IMU. imu_link then takes the
    # pose of that sensor's IMU (sensor_models.yaml); otherwise sensors.imu.mount places it.
    housing: str | None = None

    @property
    def stand_in(self) -> bool:
        """Return True when the plugin does not drive or read real hardware."""
        return self.simulated or self.mock


SLOTS: tuple[Slot, ...] = (
    Slot('drive', 'drive.hardware_plugin', 'platform', interface='drive_hardware'),
    Slot('lidar', 'sensors.lidar.driver', 'sensors', enabled='sensors.lidar.enabled'),
    Slot(
        'depth_camera',
        'sensors.depth_camera.driver',
        'sensors',
        enabled='sensors.depth_camera.enabled',
    ),
    Slot('imu', 'sensors.imu.source', 'sensors'),
    Slot('estop_sense', 'safety.estop.sense', 'safety'),
    Slot(
        'detector',
        'perception.detector.backend',
        'navigation',
        enabled='perception.detector.enabled',
    ),
    Slot('lock', 'compartment.lock.backend', 'compartment', interface='lock_backend'),
    Slot(
        'lid_sensor',
        'compartment.lid_sensor.backend',
        'compartment',
        interface='lid_sensor_backend',
    ),
    Slot('keypad', 'hmi.keypad.backend', 'access'),
)


# ------------------------------------------------------------------------- cross-field rules


def _needs_mcu_link(ctx: Context) -> None:
    if not ctx.is_true('mcu_link.enabled'):
        ctx.error('mcu_link.enabled', 'must be true: the selected backend talks through the MCU')


def _check_hoverboard(ctx: Context) -> None:
    boards = ctx.get('drive.boards')
    if not isinstance(boards, list) or not boards:
        ctx.error('drive.boards', 'HoverboardUartSystem needs at least one board')
        return
    flashed = ctx.get('drive.firmware.flashed')
    if flashed is not True:
        ctx.error(
            'drive.firmware.flashed',
            f'is {flashed!r}, not true: boards do not run the configured firmware yet, so the '
            'protocol will not match (flash it first, T-010a)',
            pending=flashed is False,  # an explicit "not yet"; missing or malformed is a defect
        )
    for key in ('name', 'port'):
        values = [b.get(key) for b in boards if isinstance(b, dict)]
        duplicates = sorted({str(v) for v in values if values.count(v) > 1})
        if duplicates:
            ctx.error('drive.boards', f'duplicate board {key}: {", ".join(duplicates)}')
    wheels: list[str] = []
    for board in boards:
        if isinstance(board, dict) and isinstance(board.get('channel_map'), dict):
            wheels.extend(w for w in board['channel_map'].values() if isinstance(w, str))
    missing = [w for w in WHEELS if w not in wheels]
    repeated = sorted({w for w in wheels if wheels.count(w) > 1})
    if missing or repeated:
        ctx.error(
            'drive.boards',
            f'channel_map must drive each wheel exactly once (missing: {missing or "-"}, '
            f'repeated: {repeated or "-"})',
        )
    low_high = ctx.get('drive.firmware.command_range')
    if isinstance(low_high, list) and len(low_high) == 2 and all(map(is_number, low_high)):
        if not low_high[0] < 0 < low_high[1]:
            ctx.error('drive.firmware.command_range', 'must be [negative, positive]')


def _check_canfd(ctx: Context) -> None:
    nodes = ctx.get('drive.nodes')
    joints = ctx.get('drive.wheel_joints')
    if not isinstance(nodes, list) or not isinstance(joints, dict):
        return
    node_joints = [n.get('joint') for n in nodes if isinstance(n, dict)]
    if sorted(map(str, node_joints)) != sorted(map(str, joints.values())):
        ctx.error('drive.nodes', 'joints must match drive.wheel_joints one to one')
    ids = [n.get('node_id') for n in nodes if isinstance(n, dict)]
    if len(set(map(str, ids))) != len(ids):
        ctx.error('drive.nodes', 'node_id values must be unique')


def _check_realsense(ctx: Context) -> None:
    if ctx.get('sensors.depth_camera.publish_tf') is not False:
        ctx.error(
            'sensors.depth_camera.publish_tf',
            'must be false: the URDF is the only TF source (contracts/tf_tree.yaml)',
        )


def _check_imu_from_camera(ctx: Context) -> None:
    reason = f'must be true when sensors.imu.source is {ctx.get("sensors.imu.source")}'
    if not ctx.is_true('sensors.depth_camera.enabled'):
        ctx.error('sensors.depth_camera.enabled', reason)
    if not ctx.is_true('sensors.depth_camera.imu.enabled'):
        ctx.error('sensors.depth_camera.imu.enabled', reason)


def _check_gpio_lock(ctx: Context) -> None:
    pulse, max_on = ctx.get('compartment.lock.pulse_ms'), ctx.get('compartment.lock.max_on_ms')
    if is_number(pulse) and is_number(max_on) and pulse > max_on:
        ctx.error(
            'compartment.lock.pulse_ms',
            f'{pulse} exceeds max_on_ms {max_on} (solenoid thermal limit, F-11)',
        )


def _check_matrix_keypad(ctx: Context) -> None:
    rows, cols = ctx.get('hmi.keypad.row_lines'), ctx.get('hmi.keypad.col_lines')
    layout = ctx.get('hmi.keypad.layout')
    if not (isinstance(rows, list) and isinstance(cols, list) and isinstance(layout, list)):
        return
    if len(layout) != len(rows) or any(
        not isinstance(row, list) or len(row) != len(cols) for row in layout
    ):
        ctx.error(
            'hmi.keypad.layout',
            f'must be {len(rows)} rows x {len(cols)} columns to match row_lines/col_lines',
        )
    lines = [line for line in (*rows, *cols) if is_number(line)]
    if len(set(lines)) != len(lines):
        ctx.error('hmi.keypad', 'row_lines and col_lines must not share or repeat a line')


def _check_confirm_key(ctx: Context) -> None:
    key, layout = ctx.get('compartment.lid_sensor.confirm_key'), ctx.get('hmi.keypad.layout')
    if ctx.get('hmi.keypad.backend') != 'gpio_matrix_keypad' or not isinstance(layout, list):
        return
    keys = {k for row in layout if isinstance(row, list) for k in row}
    if isinstance(key, str) and key not in keys:
        ctx.error('compartment.lid_sensor.confirm_key', f'{key!r} is not on the keypad layout')


def _check_tensorrt(accelerators: tuple[str, ...]) -> Callable[[Context], None]:
    def check(ctx: Context) -> None:
        if not ctx.is_true('compute.cuda'):
            ctx.error('compute.cuda', 'must be true for a TensorRT detector backend')
        present = ctx.get('compute.accelerators')
        if not isinstance(present, list) or not set(accelerators) & set(present):
            ctx.error(
                'compute.accelerators',
                f'needs one of {list(accelerators)} for this detector backend',
            )

    return check


# ------------------------------------------------------------------------------- registry

_FIRMWARE = 'drive.firmware.'
# Every firmware field the codec (T-011) and health monitor (T-018) read; none may default.
_HOVERBOARD_FIRMWARE = (
    'variant',
    'flashed',
    'protocol',
    'serial_port_on_board',
    'control_type',
    'control_mode',
    'mixing',
    'command_range',
    'command_units_per_rad_s',
    'feedback_layout',
    'feedback_sign_vs_cmd',
    'feedback_units',
    'serial_timeout_ms',
    'inactivity_poweroff_min',
    'overtemp_poweroff_c',
)
_LOCK = 'compartment.lock.'
_LID = 'compartment.lid_sensor.'
_LIDAR = 'sensors.lidar.'
_CAMERA = 'sensors.depth_camera.'
_KEYPAD = 'hmi.keypad.'
_ESTOP = 'safety.estop.'
_DETECTOR = 'perception.detector.'

PLUGINS: tuple[Plugin, ...] = (
    # drive (ros2_control SystemInterface)
    Plugin(
        'kargo_hardware/HoverboardUartSystem',
        'drive',
        needs=('drive.boards', *(_FIRMWARE + k for k in _HOVERBOARD_FIRMWARE)),
        clock='system',
        check=_check_hoverboard,
    ),
    Plugin(
        'kargo_hardware/CanFdMotorSystem',
        'drive',
        needs=('drive.bus', 'drive.nodes', 'drive.protocol'),
        clock='system',
        check=_check_canfd,
    ),
    Plugin('gz_ros2_control/GazeboSimSystem', 'drive', clock='sim', simulated=True),
    Plugin('mock_components/GenericSystem', 'drive', clock='any', simulated=True),
    # lidar (node level; T-016 picks the real driver)
    Plugin('rplidar_ros', 'lidar', needs=tuple(_LIDAR + k for k in ('port', 'baud', 'frame_id'))),
    Plugin('sllidar_ros2', 'lidar', needs=tuple(_LIDAR + k for k in ('port', 'baud', 'frame_id'))),
    Plugin('gazebo_gpu_lidar', 'lidar', needs=(_LIDAR + 'frame_id',), simulated=True),
    # depth camera
    Plugin(
        'realsense2_camera',
        'depth_camera',
        needs=tuple(
            _CAMERA + k
            for k in ('frame_prefix', 'publish_tf', 'depth', 'color', 'imu', 'pointcloud')
        ),
        check=_check_realsense,
    ),
    Plugin(
        'gazebo_rgbd_camera', 'depth_camera', needs=(_CAMERA + 'frame_prefix',), simulated=True
    ),
    # IMU source
    # IMU source: an MVP choice, swapped by profile alone (D435i today, ECU on the final vehicle).
    Plugin(
        'depth_camera',
        'imu',
        needs=('sensors.imu.frame_id',),
        check=_check_imu_from_camera,
        housing='depth_camera',
    ),
    # The sim twin's IMU sits where the real D435i IMU sits.
    Plugin(
        'gazebo_imu',
        'imu',
        needs=('sensors.imu.frame_id',),
        check=_check_imu_from_camera,
        simulated=True,
        housing='depth_camera',
    ),
    Plugin(
        'ecu',
        'imu',
        needs=('sensors.imu.frame_id', 'sensors.imu.mount'),
        check=_needs_mcu_link,
    ),
    Plugin('none', 'imu'),
    # E-stop sensing (the power cut itself is hardware, independent of software)
    Plugin(
        'jetson_gpio',
        'estop_sense',
        needs=tuple(_ESTOP + k for k in ('sense_gpio_chip', 'sense_line', 'sense_active_low')),
    ),
    Plugin('ecu', 'estop_sense', check=_needs_mcu_link),
    Plugin('none', 'estop_sense'),
    # object detector
    Plugin(
        'tensorrt_gpu',
        'detector',
        needs=(_DETECTOR + 'model', _DETECTOR + 'rate_hz'),
        check=_check_tensorrt(('gpu',)),
    ),
    Plugin(
        'tensorrt_dla',
        'detector',
        needs=(_DETECTOR + 'model', _DETECTOR + 'rate_hz'),
        check=_check_tensorrt(('dla0', 'dla1')),
    ),
    Plugin('onnx_cpu', 'detector', needs=(_DETECTOR + 'model', _DETECTOR + 'rate_hz')),
    Plugin('mock', 'detector', needs=(_DETECTOR + 'rate_hz',), mock=True),  # advisory only
    # compartment lock
    Plugin(
        'kargo_drivers/JetsonGpioLock',
        'lock',
        needs=tuple(
            _LOCK + k for k in ('gpio_chip', 'line', 'active_high', 'pulse_ms', 'max_on_ms')
        ),
        check=_check_gpio_lock,
    ),
    Plugin('kargo_drivers/EcuLinkLock', 'lock', check=_needs_mcu_link),
    Plugin('kargo_drivers/MockLock', 'lock', mock=True),
    # lid sensor
    Plugin(
        'kargo_drivers/AssumedClosed',
        'lid_sensor',
        needs=(_LID + 'confirm_key',),
        check=_check_confirm_key,
    ),
    Plugin(
        'kargo_drivers/JetsonGpioLidSensor',
        'lid_sensor',
        needs=tuple(_LID + k for k in ('gpio_chip', 'line', 'active_low')),
    ),
    Plugin('kargo_drivers/EcuLinkLidSensor', 'lid_sensor', check=_needs_mcu_link),
    Plugin('kargo_drivers/MockLidSensor', 'lid_sensor', mock=True),
    # keypad
    Plugin(
        'gpio_matrix_keypad',
        'keypad',
        needs=tuple(
            _KEYPAD + k
            for k in ('gpio_chip', 'row_lines', 'col_lines', 'layout', 'scan_hz', 'debounce_ms')
        ),
        check=_check_matrix_keypad,
    ),
    Plugin('keypad_injector', 'keypad', simulated=True),
    Plugin('ecu_link', 'keypad', check=_needs_mcu_link),
)


def find(slot: str, name: object) -> Plugin | None:
    for plugin in PLUGINS:
        if plugin.slot == slot and plugin.name == name:
            return plugin
    return None


def names(slot: str) -> list[str]:
    return [p.name for p in PLUGINS if p.slot == slot]


def slot(name: str) -> Slot:
    return next(s for s in SLOTS if s.name == name)
