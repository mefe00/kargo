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

"""Hardware-free tests for sensors.launch.py against contracts/topics.yaml (T-016)."""

import importlib.util
import os
from pathlib import Path

from kargo_config import ConfigError
from launch_ros.actions import ComposableNodeContainer, Node
import pytest
import yaml

BRINGUP_DIR = Path(__file__).resolve().parents[1]
CONTRACTS_DIR = Path(
    os.environ.get('KARGO_CONTRACTS_DIR', Path(__file__).resolve().parents[4] / 'contracts')
)


def _load_sensors_launch():
    path = BRINGUP_DIR / 'launch' / 'sensors.launch.py'
    spec = importlib.util.spec_from_file_location('kargo_sensors_launch', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _unwrap(value):
    if isinstance(value, tuple) and len(value) == 1 and hasattr(value[0], 'text'):
        return value[0].text
    return value


def _unwrap_param(value):
    raw = _unwrap(value)
    return yaml.safe_load(raw) if isinstance(raw, str) else raw


def _component_params(component):
    return {_unwrap(k): _unwrap_param(v) for k, v in component.parameters[0].items()}


def _component_remaps(component):
    return {_unwrap(src): _unwrap(dst) for src, dst in component.remappings}


def _component_extra_args(component):
    return [
        {_unwrap(k): _unwrap_param(v) for k, v in arg.items()} for arg in component.extra_arguments
    ]


def _container_components(actions):
    containers = [a for a in actions if isinstance(a, ComposableNodeContainer)]
    assert len(containers) == 1
    return {
        c.node_name[0].text: c
        for c in containers[0]._ComposableNodeContainer__composable_node_descriptions
    }  # noqa: E501


def _standalone_nodes(actions):
    return [
        a for a in actions if isinstance(a, Node) and not isinstance(a, ComposableNodeContainer)
    ]


def test_dev_proto_v0_builds_camera_container_and_isolated_lidar_node():
    mod = _load_sensors_launch()
    actions = mod.sensor_actions('dev_proto_v0')

    by_name = _container_components(actions)
    assert set(by_name) == {'realsense2_camera', 'imu_optical_to_rep103'}

    cam = by_name['realsense2_camera']
    assert cam.package[0].text == 'realsense2_camera'
    assert cam.node_plugin[0].text == 'realsense2_camera::RealSenseNodeFactory'
    cam_params = _component_params(cam)
    assert cam_params['publish_tf'] is False
    assert cam_params['depth_qos'] == 'SENSOR_DATA'
    assert cam_params['color_qos'] == 'SENSOR_DATA'
    assert cam_params['imu_qos'] == 'SENSOR_DATA'
    assert cam_params['serial_no'] == '233622078523'

    imu = by_name['imu_optical_to_rep103']
    assert imu.package[0].text == 'kargo_drivers'
    assert imu.node_plugin[0].text == 'kargo_drivers::ImuOpticalToRep103'
    assert _component_params(imu)['source_frame'] == 'camera_imu_optical_frame'
    assert _component_params(imu)['target_frame'] == 'imu_link'
    assert _component_remaps(imu)['~/output'] == '/sensors/imu/data'

    for comp in by_name.values():
        assert _component_extra_args(comp) == [{'use_intra_process_comms': True}]

    nodes = _standalone_nodes(actions)
    assert len(nodes) == 1
    lidar = nodes[0]
    assert lidar._Node__package == 'rplidar_ros'
    assert lidar._Node__node_executable == 'rplidar_composition'
    lidar_params = {_unwrap(k): _unwrap_param(v) for k, v in lidar._Node__parameters[0].items()}
    assert lidar_params['serial_port'] == '/dev/kargo/lidar'
    assert lidar_params['frame_id'] == 'lidar_link'
    lidar_remaps = {_unwrap(src): _unwrap(dst) for src, dst in lidar._Node__remappings}
    assert lidar_remaps == {'scan': '/sensors/lidar/scan'}


def test_every_remapped_output_topic_matches_the_topic_contract():
    contract = yaml.safe_load((CONTRACTS_DIR / 'topics.yaml').read_text(encoding='utf-8'))
    contract_topics = {t['name'] for t in contract['topics']}
    mod = _load_sensors_launch()
    actions = mod.sensor_actions('dev_proto_v0')

    published = set()
    for comp in _container_components(actions).values():
        for src, dst in _component_remaps(comp).items():
            if src != '~/input':
                published.add(dst)
    for node in _standalone_nodes(actions):
        for _src, dst in node._Node__remappings:
            published.add(_unwrap(dst))

    expected = {
        '/sensors/lidar/scan',
        '/sensors/depth/image',
        '/sensors/depth/camera_info',
        '/sensors/color/image',
        '/sensors/color/camera_info',
        '/sensors/imu/data',
    }
    assert published == expected
    assert published <= contract_topics


def test_sim_profile_starts_no_hardware_sensor_nodes():
    mod = _load_sensors_launch()
    assert mod.sensor_actions('sim') == []


def test_sensor_toggles_isolate_lidar_or_camera():
    mod = _load_sensors_launch()
    only_cam = mod.sensor_actions('dev_proto_v0', enable_lidar=False)
    assert set(_container_components(only_cam)) == {'realsense2_camera', 'imu_optical_to_rep103'}
    assert _standalone_nodes(only_cam) == []

    only_lidar = mod.sensor_actions('dev_proto_v0', enable_depth_camera=False)
    assert not [a for a in only_lidar if isinstance(a, ComposableNodeContainer)]
    assert len(_standalone_nodes(only_lidar)) == 1


def test_draft_profile_is_refused():
    mod = _load_sensors_launch()
    with pytest.raises(ConfigError, match='draft'):
        mod.sensor_actions('ecu_v1')
