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

#include "kargo_drivers/imu_optical_to_rep103.hpp"

#include <array>
#include <cstddef>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>

#include "kargo_common/param_validation.hpp"
#include "kargo_common/qos.hpp"
#include "rclcpp_components/register_node_macro.hpp"

namespace kargo_drivers {

namespace {

// Rotation R_{body <- optical}: x_body = z_opt, y_body = -x_opt, z_body = -y_opt.
constexpr std::array<std::size_t, 3> kOptIndex = {2U, 0U, 1U};
constexpr std::array<double, 3> kOptSign = {1.0, -1.0, -1.0};

// Unit quaternion q_{optical <- body} matching R_{body <- optical}^T (URDF optical rpy -pi/2 0
// -pi/2). Post-multiplying q_{world <- optical} by this yields q_{world <- body}.
constexpr double kQOptFromBodyW = 0.5;
constexpr double kQOptFromBodyX = 0.5;
constexpr double kQOptFromBodyY = -0.5;
constexpr double kQOptFromBodyZ = 0.5;

constexpr int kWarnThrottleMs = 5000;

std::array<double, 9> rotate_covariance(const std::array<double, 9>& cov) {
  if (cov[0] < 0.0) {
    return cov;  // REP-145 sentinel (-1.0): covariance / orientation unavailable.
  }
  std::array<double, 9> out{};
  for (std::size_t r = 0; r < 3; ++r) {
    for (std::size_t c = 0; c < 3; ++c) {
      out[r * 3U + c] = kOptSign[r] * kOptSign[c] * cov[kOptIndex[r] * 3U + kOptIndex[c]];
    }
  }
  return out;
}

}  // namespace

sensor_msgs::msg::Imu optical_to_rep103(const sensor_msgs::msg::Imu& in,
                                        std::string_view target_frame) {
  sensor_msgs::msg::Imu out;
  out.header.stamp = in.header.stamp;
  out.header.frame_id = std::string(target_frame);

  out.linear_acceleration.x = in.linear_acceleration.z;
  out.linear_acceleration.y = -in.linear_acceleration.x;
  out.linear_acceleration.z = -in.linear_acceleration.y;
  out.linear_acceleration_covariance = rotate_covariance(in.linear_acceleration_covariance);

  out.angular_velocity.x = in.angular_velocity.z;
  out.angular_velocity.y = -in.angular_velocity.x;
  out.angular_velocity.z = -in.angular_velocity.y;
  out.angular_velocity_covariance = rotate_covariance(in.angular_velocity_covariance);

  out.orientation_covariance = rotate_covariance(in.orientation_covariance);
  if (in.orientation_covariance[0] < 0.0) {
    out.orientation = in.orientation;
  } else {
    const auto& q = in.orientation;
    out.orientation.w =
        q.w * kQOptFromBodyW - q.x * kQOptFromBodyX - q.y * kQOptFromBodyY - q.z * kQOptFromBodyZ;
    out.orientation.x =
        q.w * kQOptFromBodyX + q.x * kQOptFromBodyW + q.y * kQOptFromBodyZ - q.z * kQOptFromBodyY;
    out.orientation.y =
        q.w * kQOptFromBodyY - q.x * kQOptFromBodyZ + q.y * kQOptFromBodyW + q.z * kQOptFromBodyX;
    out.orientation.z =
        q.w * kQOptFromBodyZ + q.x * kQOptFromBodyY - q.y * kQOptFromBodyX + q.z * kQOptFromBodyW;
  }
  return out;
}

ImuOpticalToRep103::ImuOpticalToRep103(const rclcpp::NodeOptions& options)
    : rclcpp::Node("imu_optical_to_rep103", options) {
  // Both frame names must come from the vehicle profile; empty strings are rejected (no defaults).
  source_frame_ = declare_parameter<std::string>("source_frame", "");
  target_frame_ = declare_parameter<std::string>("target_frame", "");

  kargo_common::params::Errors errors;
  errors.add(kargo_common::params::require_non_empty("source_frame", source_frame_));
  errors.add(kargo_common::params::require_non_empty("target_frame", target_frame_));
  if (!errors.ok()) {
    throw std::invalid_argument("ImuOpticalToRep103 invalid parameters: " + errors.summary());
  }

  const auto qos = kargo_common::qos::sensor_imu();
  pub_ = create_publisher<sensor_msgs::msg::Imu>("~/output", qos);
  sub_ = create_subscription<sensor_msgs::msg::Imu>(
      "~/input", qos, [this](const sensor_msgs::msg::Imu::ConstSharedPtr& msg) { on_imu(msg); });
}

void ImuOpticalToRep103::on_imu(const sensor_msgs::msg::Imu::ConstSharedPtr& msg) {
  if (msg->header.frame_id != source_frame_) {
    RCLCPP_WARN_THROTTLE(get_logger(), *get_clock(), kWarnThrottleMs,
                         "Dropping IMU message: expected frame_id '%s', got '%s'",
                         source_frame_.c_str(), msg->header.frame_id.c_str());
    return;
  }
  auto out = std::make_unique<sensor_msgs::msg::Imu>(optical_to_rep103(*msg, target_frame_));
  pub_->publish(std::move(out));
}

}  // namespace kargo_drivers

RCLCPP_COMPONENTS_REGISTER_NODE(kargo_drivers::ImuOpticalToRep103)
