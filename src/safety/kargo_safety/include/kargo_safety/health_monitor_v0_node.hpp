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

#include <kargo_interfaces/msg/safety_state.hpp>
#include <rclcpp/rclcpp.hpp>
#include <rclcpp_lifecycle/lifecycle_node.hpp>

namespace kargo_safety {

// health_monitor v0 (T-014): publishes fixed LEVEL_OK with speed_limit = +inf at 10 Hz on
// /safety/state. Replaced by full watchdog/diagnostics health_monitor v1 in T-018.
class HealthMonitorV0Node : public rclcpp_lifecycle::LifecycleNode {
 public:
  explicit HealthMonitorV0Node(const rclcpp::NodeOptions& options = rclcpp::NodeOptions());

  CallbackReturn on_configure(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_activate(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_deactivate(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_cleanup(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_shutdown(const rclcpp_lifecycle::State& previous_state) override;
  CallbackReturn on_error(const rclcpp_lifecycle::State& previous_state) override;

 private:
  void publish_ok();
  void stop_and_deactivate();

  rclcpp_lifecycle::LifecyclePublisher<kargo_interfaces::msg::SafetyState>::SharedPtr pub_;
  rclcpp::TimerBase::SharedPtr timer_;
  kargo_interfaces::msg::SafetyState msg_;
};

}  // namespace kargo_safety
