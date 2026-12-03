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

#include <rclcpp/rclcpp.hpp>
#include <sensor_msgs/msg/imu.hpp>
#include <string>
#include <string_view>

namespace kargo_drivers {

// Converts an IMU sample from optical axes (x right, y down, z forward — as published by
// realsense2_camera in camera_imu_optical_frame) to REP-103 body axes (x forward, y left, z up)
// in target_frame (ADR-0011). Preserves header.stamp and unknown (-1.0) covariance sentinels.
sensor_msgs::msg::Imu optical_to_rep103(const sensor_msgs::msg::Imu& in,
                                        std::string_view target_frame);

// Composable node that converts D435i optical-frame IMU samples into REP-103 imu_link samples
// inside sensors_container with zero-copy intra-process publishing and sensor_imu QoS.
class ImuOpticalToRep103 : public rclcpp::Node {
 public:
  explicit ImuOpticalToRep103(const rclcpp::NodeOptions& options = rclcpp::NodeOptions());

 private:
  void on_imu(const sensor_msgs::msg::Imu::ConstSharedPtr& msg);

  std::string source_frame_;
  std::string target_frame_;
  rclcpp::Publisher<sensor_msgs::msg::Imu>::SharedPtr pub_;
  rclcpp::Subscription<sensor_msgs::msg::Imu>::SharedPtr sub_;
};

}  // namespace kargo_drivers
