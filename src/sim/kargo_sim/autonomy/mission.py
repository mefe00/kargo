#!/usr/bin/env python3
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

"""Exercise a real station action with Gazebo joint feedback in an isolated DDS domain."""

import math
import os
from pathlib import Path
import time

from campus_map import save
from geometry_msgs.msg import PoseWithCovarianceStamped, TwistStamped
from kargo_common_py.qos import command, default_qos, sensor_imu, state_latched
from kargo_config import load_profile
from kargo_interfaces.action import GoToStation
from kargo_interfaces.msg import MotorState, MotorStateArray, SafetyState, SystemState
from kargo_interfaces.srv import SetSystemMode
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState, GetState
from nav_msgs.msg import OccupancyGrid, Odometry
import numpy as np
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.parameter import Parameter
from sensor_msgs.msg import Imu, JointState
from slam_toolbox.srv import SerializePoseGraph
from std_msgs.msg import Bool


class Trial(Node):
    def __init__(self) -> None:
        super().__init__(
            'campus_trial', parameter_overrides=[Parameter('use_sim_time', value=True)]
        )
        self.folder = Path(os.environ['KARGO_RUN_DIR'])
        self.wheels = set(load_profile('sim').data['drive']['wheel_joints'].values())
        self.motors = self.create_publisher(
            MotorStateArray, '/sim_autonomy/motor_states', default_qos()
        )
        self.button = self.create_publisher(Bool, '/sim_autonomy/estop_hw', state_latched())
        self.create_timer(0.1, lambda: self.button.publish(Bool(data=False)))
        self.create_subscription(JointState, '/joint_states', self.joints, 10)
        self.last = {}
        self.max_angle = 0.0
        self.pitch = load_profile('sim').data['sensors']['depth_camera']['mount']['rpy'][1]
        self.create_subscription(Imu, '/sensors/imu/data', self.attitude, sensor_imu())
        self.create_subscription(SafetyState, '/safety/state', self.event, state_latched())
        self.next_print = 0.0
        self.action = ActionClient(self, GoToStation, '/navigation/go_to_station')
        self.mode = self.create_client(SetSystemMode, '/system/set_mode')
        for key, typ, topic, q in [
            ('safety', SafetyState, '/safety/state', state_latched()),
            ('system', SystemState, '/system/state', state_latched()),
            ('pose', PoseWithCovarianceStamped, '/amcl_pose', state_latched()),
            ('wheel', Odometry, '/platform/odom/wheel', 10),
            ('ekf', Odometry, '/estimation/odom/local', 10),
            ('drive', TwistStamped, '/sim_autonomy/drive', command()),
            ('nav', TwistStamped, '/cmd_vel/nav', command()),
            ('map', OccupancyGrid, '/sim_autonomy/observed_map', state_latched()),
        ]:
            self.create_subscription(typ, topic, lambda m, k=key: self.last.update({k: m}), q)

    def attitude(self, m: Imu) -> None:
        a = m.linear_acceleration
        n = math.hypot(a.x, a.y, a.z)
        if not n:
            return
        value = (-math.sin(self.pitch) * a.x + math.cos(self.pitch) * a.z) / n
        angle = math.degrees(math.acos(min(1, max(-1, value))))
        if angle > self.max_angle:
            self.max_angle = angle
            if angle > 10:
                print('PEAK', angle, a, m.orientation)

    def event(self, m: SafetyState) -> None:
        if m.level == SafetyState.LEVEL_ESTOP:
            print('ESTOP', m.triggers, self.summary())

    def joints(self, msg: JointState) -> None:
        if len(msg.name) != len(msg.velocity):
            return
        data = MotorStateArray(header=msg.header)
        for name, v in zip(msg.name, msg.velocity, strict=True):
            if name in self.wheels:
                data.motors.append(
                    MotorState(
                        name=name,
                        velocity=v,
                        last_feedback=msg.header.stamp,
                        feedback_valid=True,
                        current=0.0,
                        temperature=25.0,
                    )
                )
        self.motors.publish(data)

    def summary(self) -> str:
        fields = []
        for k, m in self.last.items():
            if k in ('pose', 'ekf'):
                p = m.pose.pose.position
                fields.append(f'{k}=({p.x:.2f},{p.y:.2f})')
            if k in ('nav', 'drive'):
                fields.append(f'{k}=({m.twist.linear.x:.2f},{m.twist.angular.z:.2f})')
            if k == 'safety':
                fields.append(f'health={m.level} {m.triggers}')
            if k == 'system':
                fields.append(f'mode={m.mode}')
            if k == 'map':
                fields.append(f'map={m.info.width}x{m.info.height}')
        return ' '.join(fields)

    def until(self, check: object, seconds: float, stage: str) -> None:
        deadline = time.monotonic() + seconds
        while not check():
            if time.monotonic() >= deadline:
                raise TimeoutError(stage + ' ' + self.summary())
            rclpy.spin_once(self, timeout_sec=0.05)
            if time.monotonic() > self.next_print:
                print('TRIAL', stage, self.summary())
                self.next_print = time.monotonic() + 3

    def call(self, client: object, req: object) -> object:
        if not client.wait_for_service(timeout_sec=10.0):
            raise RuntimeError(client.srv_name)
        f = client.call_async(req)
        self.until(f.done, 8.0, client.srv_name)
        return f.result()

    def set_mode(self, mode: int) -> None:
        result = self.call(
            self.mode, SetSystemMode.Request(request=mode, requester='campus_trial')
        )
        if not result.accepted:
            raise RuntimeError(result.message)

    def run(self) -> None:
        self.until(
            lambda: 'ekf' in self.last and self.get_clock().now().nanoseconds > 0, 35, 'boot'
        )
        for name in ('slam_toolbox', 'system_state', 'motion_arbiter'):
            client = self.create_client(ChangeState, '/' + name + '/change_state')
            for transition in (Transition.TRANSITION_CONFIGURE, Transition.TRANSITION_ACTIVATE):
                if not self.call(
                    client, ChangeState.Request(transition=Transition(id=transition))
                ).success:
                    raise RuntimeError(name)
        self.until(
            lambda: all(k in self.last for k in ('pose', 'drive', 'safety', 'system', 'map'))
            and self.last['safety'].level == SafetyState.LEVEL_OK
            and self.action.server_is_ready(),
            35,
            'ready',
        )
        state = self.create_client(GetState, '/bt_navigator/get_state')
        self.until(
            lambda: self.call(state, GetState.Request()).current_state.label == 'active',
            24,
            'Nav2 activation',
        )
        stable = None

        def ready() -> bool:
            nonlocal stable
            if self.last['system'].mode in (SystemState.MODE_FAULT, SystemState.MODE_ESTOP):
                raise RuntimeError('Safety latch active')
            stamp = self.last['safety'].header.stamp
            age = self.get_clock().now().nanoseconds - (stamp.sec * 1000000000 + stamp.nanosec)
            if self.last['safety'].level != SafetyState.LEVEL_OK or not 0 <= age <= 250000000:
                stable = None
                return False
            now = self.get_clock().now().nanoseconds
            if stable is None:
                stable = now
            return now - stable > 500000000

        self.until(ready, 20, 'healthy inputs')
        self.set_mode(SetSystemMode.Request.REQUEST_AUTONOMOUS)
        try:
            future = self.action.send_goal_async(GoToStation.Goal(station_id='dropoff_a'))
            self.until(future.done, 5, 'station request')
            handle = future.result()
            if not handle.accepted:
                raise RuntimeError('Station rejected')
            result = handle.get_result_async()
            try:
                self.until(
                    lambda: result.done()
                    or self.last['system'].mode
                    in (SystemState.MODE_FAULT, SystemState.MODE_ESTOP),
                    98,
                    'en route',
                )
                if not result.done():
                    self.until(handle.cancel_goal_async().done, 4, 'cancel')
                    raise RuntimeError('Fault or emergency stop: ' + self.summary())
            except TimeoutError:
                self.until(handle.cancel_goal_async().done, 4, 'cancel')
                raise
            print('RESULT', result.result().result, self.summary())
            if result.result().result.outcome != GoToStation.Result.OUTCOME_ARRIVED:
                raise RuntimeError('Station failed')
        finally:
            if self.last['system'].mode in (
                SystemState.MODE_AUTONOMOUS,
                SystemState.MODE_DEGRADED,
            ):
                self.set_mode(SetSystemMode.Request.REQUEST_IDLE)
        stopped_after = self.get_clock().now().nanoseconds

        def stopped() -> bool:
            if 'wheel' not in self.last or self.last['system'].mode != SystemState.MODE_IDLE:
                return False
            for key in ('drive', 'wheel'):
                msg = self.last[key]
                t = msg.header.stamp.sec * 1000000000 + msg.header.stamp.nanosec
                if (
                    t <= stopped_after
                    or not 0 <= self.get_clock().now().nanoseconds - t <= 250000000
                ):
                    return False
            drive = self.last['drive'].twist
            wheel = self.last['wheel'].twist.twist
            return (
                drive.linear.x == drive.angular.z == 0.0
                and abs(wheel.linear.x) < 0.02
                and abs(wheel.angular.z) < 0.02
            )

        self.until(stopped, 5, 'idle')
        print('ARRIVED', self.summary())

    def save_map(self) -> None:
        m = self.last.get('map')
        if m is None:
            raise RuntimeError('No SLAM map')
        data = np.array(m.data).reshape(m.info.height, m.info.width)
        image = np.where(data < 0, 205, np.where(data >= 65, 0, 254))
        origin = m.info.origin.position
        folder = self.folder / 'observed'
        save(folder, image, float(m.info.resolution), [float(origin.x), float(origin.y), 0.0])
        client = self.create_client(SerializePoseGraph, '/slam_toolbox/serialize_map')
        res = self.call(client, SerializePoseGraph.Request(filename=str(folder / 'campus')))
        print('GRAPH', res.result, 'cells', np.sum(data >= 0))
        if res.result != 0:
            raise RuntimeError('SLAM serialization failed')


def main() -> None:
    if os.getenv('KARGO_SIM_AUTONOMY') != '1' or os.getenv('ROS_DOMAIN_ID') != '89':
        raise RuntimeError('Simulation only')
    rclpy.init()
    node = Trial()
    try:
        try:
            node.run()
        finally:
            node.save_map()
        (node.folder / 'success').write_text(node.summary())
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
