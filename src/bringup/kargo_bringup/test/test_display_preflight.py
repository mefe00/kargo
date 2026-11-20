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
The display never becomes a second TF/joint source (T-006 safety review, Ö-2).

running_conflicts() is the launch-time preflight of display.launch.py; wheel_spin_demo leaves
when it sees another /joint_states publisher.
"""

import importlib.util
from pathlib import Path
import subprocess
import time

from ament_index_python.packages import get_package_prefix, get_package_share_directory
import pytest
import rclpy
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import JointState
from std_msgs.msg import String

LAUNCH_FILE = Path(get_package_share_directory('kargo_bringup')) / 'launch' / 'display.launch.py'
DEMO = (
    Path(get_package_prefix('kargo_description')) / 'lib' / 'kargo_description' / 'wheel_spin_demo'
)


def _load_display():
    spec = importlib.util.spec_from_file_location('display_launch', LAUNCH_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


display = _load_display()


@pytest.fixture
def node():
    context = rclpy.Context()
    rclpy.init(args=[], context=context)
    ros_node = rclpy.create_node('preflight_test_publisher', context=context)
    yield ros_node
    ros_node.destroy_node()
    rclpy.shutdown(context=context)


def test_running_robot_state_publisher_is_a_conflict(node):
    latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    node.create_publisher(String, '/robot_description', latched)
    found = display.running_conflicts()
    assert any('/robot_description' in item for item in found), found


def test_ignored_topic_neither_conflicts_nor_ends_the_wait(node):
    node.create_publisher(JointState, '/joint_states', 10)
    start = time.monotonic()
    found = display.running_conflicts(wait_s=2.0, ignore=('/joint_states',))
    assert found == []
    assert time.monotonic() - start >= 2.0  # still looked for the rest of the stack


def test_wheel_spin_demo_leaves_when_another_joint_publisher_appears(node):
    node.create_publisher(JointState, '/joint_states', 10)
    demo = subprocess.Popen(
        [str(DEMO), '--ros-args', '-p', 'joints:=[wheel_a, wheel_b]'],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        output, _ = demo.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        demo.kill()
        pytest.fail('wheel_spin_demo kept publishing next to another /joint_states publisher')
    assert demo.returncode == 1, output
    assert 'other /joint_states publisher' in output
