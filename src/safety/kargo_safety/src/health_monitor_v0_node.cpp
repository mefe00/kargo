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

#include "kargo_safety/health_monitor_v0_node.hpp"

#include <chrono>
#include <limits>

#include "kargo_common/param_validation.hpp"
#include "kargo_common/qos.hpp"
#include "kargo_common/units.hpp"
#include "rclcpp_components/register_node_macro.hpp"

namespace kargo_safety {

namespace {

constexpr double kMinPublishRateHz = 5.0;
constexpr double kDefaultPublishRateHz = 10.0;

}  // namespace

HealthMonitorV0Node::HealthMonitorV0Node(const rclcpp::NodeOptions& options)
    : rclcpp_lifecycle::LifecycleNode("health_monitor", options) {
  msg_.level = kargo_interfaces::msg::SafetyState::LEVEL_OK;
  // N1: 0.0 means "stop"; explicitly publish +inf when no cap is active.
  msg_.speed_limit = std::numeric_limits<float>::infinity();
}

HealthMonitorV0Node::CallbackReturn HealthMonitorV0Node::on_configure(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  if (!has_parameter("publish_rate_hz")) {
    declare_parameter<double>("publish_rate_hz", kDefaultPublishRateHz);
  }
  const double rate_hz = get_parameter("publish_rate_hz").as_double();
  if (auto err = kargo_common::params::require_in_range("publish_rate_hz", rate_hz,
                                                        kMinPublishRateHz, 50.0)) {
    RCLCPP_ERROR(get_logger(), "%s", err->c_str());
    return CallbackReturn::FAILURE;
  }

  const auto period = kargo_common::units::seconds_to_duration(1.0 / rate_hz);
  if (!period || *period <= std::chrono::nanoseconds::zero()) {
    return CallbackReturn::FAILURE;
  }

  pub_ = create_publisher<kargo_interfaces::msg::SafetyState>("/safety/state",
                                                              kargo_common::qos::state_latched());
  timer_ = rclcpp::create_timer(this, get_clock(), *period, [this]() { publish_ok(); });
  timer_->cancel();
  return CallbackReturn::SUCCESS;
}

HealthMonitorV0Node::CallbackReturn HealthMonitorV0Node::on_activate(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  if (pub_) {
    pub_->on_activate();
  }
  publish_ok();
  if (timer_) {
    timer_->reset();
  }
  return CallbackReturn::SUCCESS;
}

HealthMonitorV0Node::CallbackReturn HealthMonitorV0Node::on_deactivate(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  stop_and_deactivate();
  return CallbackReturn::SUCCESS;
}

HealthMonitorV0Node::CallbackReturn HealthMonitorV0Node::on_cleanup(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  if (timer_) {
    timer_->cancel();
  }
  timer_.reset();
  pub_.reset();
  return CallbackReturn::SUCCESS;
}

HealthMonitorV0Node::CallbackReturn HealthMonitorV0Node::on_shutdown(
    const rclcpp_lifecycle::State& previous_state) {
  stop_and_deactivate();
  on_cleanup(previous_state);
  return CallbackReturn::SUCCESS;
}

HealthMonitorV0Node::CallbackReturn HealthMonitorV0Node::on_error(
    const rclcpp_lifecycle::State& previous_state) {
  stop_and_deactivate();
  on_cleanup(previous_state);
  return CallbackReturn::SUCCESS;
}

void HealthMonitorV0Node::publish_ok() {
  if (!pub_ || !pub_->is_activated()) {
    return;
  }
  msg_.header.stamp = now();
  pub_->publish(msg_);
}

void HealthMonitorV0Node::stop_and_deactivate() {
  if (timer_) {
    timer_->cancel();
  }
  if (pub_ && pub_->is_activated()) {
    kargo_interfaces::msg::SafetyState stop_msg;
    stop_msg.header.stamp = now();
    stop_msg.level = kargo_interfaces::msg::SafetyState::LEVEL_STOP;
    stop_msg.speed_limit = 0.0F;
    stop_msg.triggers = {"health_monitor_inactive"};
    pub_->publish(stop_msg);
    pub_->on_deactivate();
  }
}

}  // namespace kargo_safety

RCLCPP_COMPONENTS_REGISTER_NODE(kargo_safety::HealthMonitorV0Node)
