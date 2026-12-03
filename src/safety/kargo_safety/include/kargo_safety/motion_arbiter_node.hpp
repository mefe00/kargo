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

#include <geometry_msgs/msg/twist_stamped.hpp>
#include <kargo_interfaces/msg/safety_state.hpp>
#include <kargo_interfaces/msg/speed_limit_request.hpp>
#include <kargo_interfaces/msg/system_state.hpp>
#include <mutex>
#include <optional>
#include <rclcpp/rclcpp.hpp>
#include <rclcpp_lifecycle/lifecycle_node.hpp>
#include <std_msgs/msg/u_int32.hpp>

#include "kargo_safety/arbiter_core.hpp"

namespace kargo_safety {

// Single motion authority node (ADR-0004, ADR-0012): sole publisher to /platform/cmd_vel.
// All limits/timeouts are declared without defaults (T-004 K6): missing values fail configure.
class MotionArbiterNode : public rclcpp_lifecycle::LifecycleNode {
 public:
  explicit MotionArbiterNode(const rclcpp::NodeOptions& options = rclcpp::NodeOptions());

  CallbackReturn on_configure(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_activate(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_deactivate(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_cleanup(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_shutdown(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_error(const rclcpp_lifecycle::State& previous_state) override;

 private:
  void on_command(CommandSource source,
                  const geometry_msgs::msg::TwistStamped::ConstSharedPtr& msg);
  void on_system_state(const kargo_interfaces::msg::SystemState::ConstSharedPtr& msg);
  void on_safety_state(const kargo_interfaces::msg::SafetyState::ConstSharedPtr& msg);
  void on_speed_limit(const kargo_interfaces::msg::SpeedLimitRequest::ConstSharedPtr& msg);
  void on_timer();
  void publish_zero_and_stop();
  void release_resources();

  std::mutex mutex_;
  std::optional<ArbiterCore> core_;

  rclcpp_lifecycle::LifecyclePublisher<geometry_msgs::msg::TwistStamped>::SharedPtr cmd_vel_pub_;
  rclcpp_lifecycle::LifecyclePublisher<std_msgs::msg::UInt32>::SharedPtr heartbeat_pub_;

  rclcpp::Subscription<geometry_msgs::msg::TwistStamped>::SharedPtr teleop_sub_;
  rclcpp::Subscription<geometry_msgs::msg::TwistStamped>::SharedPtr mission_sub_;
  rclcpp::Subscription<geometry_msgs::msg::TwistStamped>::SharedPtr nav_sub_;
  rclcpp::Subscription<kargo_interfaces::msg::SystemState>::SharedPtr system_state_sub_;
  rclcpp::Subscription<kargo_interfaces::msg::SafetyState>::SharedPtr safety_state_sub_;
  rclcpp::Subscription<kargo_interfaces::msg::SpeedLimitRequest>::SharedPtr speed_limit_sub_;

  rclcpp::TimerBase::SharedPtr timer_;
};

}  // namespace kargo_safety
