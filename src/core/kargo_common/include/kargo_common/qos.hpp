// Copyright 2026 Mehmet Efe Öten
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

#pragma once

// QoS presets from contracts/qos_profiles.yaml (docs/04 §4). Code uses only these functions;
// test/qos_test.cpp compares every preset with the YAML, so a contract change without a code
// change fails the build. Deadline/liveliness are deliberately unused: freshness is checked in
// the application (timestamps + TopicWatchdog).

#include <rclcpp/qos.hpp>

namespace kargo_common::qos {

// Camera, depth image, point cloud: newest frame only, no queueing delay.
inline rclcpp::QoS sensor_image() {
  return rclcpp::QoS(rclcpp::KeepLast(1)).best_effort().durability_volatile();
}

// Lidar scans, detections: survive short bursts without piling up.
inline rclcpp::QoS sensor_scan() {
  return rclcpp::QoS(rclcpp::KeepLast(5)).best_effort().durability_volatile();
}

// IMU, GNSS, range sensors: small high-rate messages, short buffer.
inline rclcpp::QoS sensor_imu() {
  return rclcpp::QoS(rclcpp::KeepLast(10)).best_effort().durability_volatile();
}

// Velocity commands: never lost, never queued (freshness is checked by stamp in the arbiter).
inline rclcpp::QoS command() {
  return rclcpp::QoS(rclcpp::KeepLast(1)).reliable().durability_volatile();
}

// States, maps, static info: a late subscriber gets the last value immediately.
inline rclcpp::QoS state_latched() {
  return rclcpp::QoS(rclcpp::KeepLast(1)).reliable().transient_local();
}

// Key presses, credential entries, safety events: must not be lost.
inline rclcpp::QoS events() {
  return rclcpp::QoS(rclcpp::KeepLast(50)).reliable().durability_volatile();
}

// ROS default when nothing special is needed.
inline rclcpp::QoS default_qos() {
  return rclcpp::QoS(rclcpp::KeepLast(10)).reliable().durability_volatile();
}

}  // namespace kargo_common::qos
