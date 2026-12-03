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

#include <kargo_interfaces/msg/safety_event.hpp>
#include <kargo_interfaces/msg/safety_state.hpp>
#include <kargo_interfaces/msg/system_state.hpp>
#include <kargo_interfaces/srv/set_system_mode.hpp>
#include <memory>
#include <mutex>
#include <optional>
#include <rclcpp/rclcpp.hpp>
#include <rclcpp_lifecycle/lifecycle_node.hpp>
#include <std_msgs/msg/bool.hpp>
#include <string>

#include "kargo_common/topic_watchdog.hpp"
#include "kargo_safety/system_state_machine.hpp"

namespace kargo_safety {

// System mode owner node (docs/05 §2, ADR-0012): serves /system/set_mode, publishes /system/state
// immediately on transitions and periodically at >= 2 Hz, validates /safety/state freshness
// (F-16/F-20), and emits /safety/events.
class SystemStateNode : public rclcpp_lifecycle::LifecycleNode {
 public:
  explicit SystemStateNode(const rclcpp::NodeOptions& options = rclcpp::NodeOptions());

  CallbackReturn on_configure(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_activate(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_deactivate(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_cleanup(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_shutdown(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_error(const rclcpp_lifecycle::State& previous_state) override;

 private:
  void on_estop_hw(const std_msgs::msg::Bool::ConstSharedPtr& msg);
  void on_safety_state(const kargo_interfaces::msg::SafetyState::ConstSharedPtr& msg);
  void on_set_mode(const std::shared_ptr<kargo_interfaces::srv::SetSystemMode::Request>& req,
                   const std::shared_ptr<kargo_interfaces::srv::SetSystemMode::Response>& res);
  std::uint8_t effective_safety_level_locked(Nanoseconds now_ns) const noexcept;
  void safe_stop_and_deactivate(const std::string& reason);
  void publish_state(const rclcpp::Time& stamp);
  void publish_event(const rclcpp::Time& stamp, std::uint8_t severity, const std::string& code,
                     bool active, const std::string& description);

  std::mutex mutex_;
  bool active_{false};
  SystemStateMachine fsm_;
  RawSafetyCauses causes_{};
  std::uint8_t safety_level_{static_cast<std::uint8_t>(SafetyLevel::kUnknown)};
  Nanoseconds safety_stamp_{0};
  Nanoseconds state_timeout_{0};
  std::optional<kargo_common::TopicWatchdog> safety_wd_;
  double publish_rate_hz_{2.0};

  rclcpp_lifecycle::LifecyclePublisher<kargo_interfaces::msg::SystemState>::SharedPtr state_pub_;
  rclcpp_lifecycle::LifecyclePublisher<kargo_interfaces::msg::SafetyEvent>::SharedPtr event_pub_;
  rclcpp::Subscription<std_msgs::msg::Bool>::SharedPtr estop_hw_sub_;
  rclcpp::Subscription<kargo_interfaces::msg::SafetyState>::SharedPtr safety_state_sub_;
  rclcpp::Service<kargo_interfaces::srv::SetSystemMode>::SharedPtr set_mode_srv_;
  rclcpp::TimerBase::SharedPtr timer_;
};

}  // namespace kargo_safety
