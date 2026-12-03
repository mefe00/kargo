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

#include "kargo_safety/motion_arbiter_node.hpp"

#include <chrono>
#include <cstdint>
#include <limits>
#include <string>

#include "kargo_common/qos.hpp"
#include "kargo_common/units.hpp"
#include "rclcpp_components/register_node_macro.hpp"

namespace kargo_safety {

namespace {

constexpr const char* kBaseLinkFrame = "base_link";

Nanoseconds stamp_to_ns(const builtin_interfaces::msg::Time& stamp) noexcept {
  return Nanoseconds(static_cast<std::int64_t>(stamp.sec) * 1'000'000'000LL +
                     static_cast<std::int64_t>(stamp.nanosec));
}

Nanoseconds duration_to_ns(const builtin_interfaces::msg::Duration& dur) noexcept {
  return Nanoseconds(static_cast<std::int64_t>(dur.sec) * 1'000'000'000LL +
                     static_cast<std::int64_t>(dur.nanosec));
}

bool declare_required_double(rclcpp_lifecycle::LifecycleNode& node, const char* name, double& out) {
  try {
    if (!node.has_parameter(name)) {
      node.declare_parameter(name, rclcpp::PARAMETER_DOUBLE);
    }
    if (!node.get_parameter(name, out)) {
      RCLCPP_ERROR(node.get_logger(), "Required safety parameter '%s' is missing", name);
      return false;
    }
    return true;
  } catch (const rclcpp::exceptions::InvalidParameterTypeException& ex) {
    RCLCPP_ERROR(node.get_logger(), "Invalid type for parameter '%s': %s", name, ex.what());
    return false;
  }
}

geometry_msgs::msg::TwistStamped make_cmd_msg(const rclcpp::Time& stamp, double linear_mps,
                                              double angular_rps) {
  geometry_msgs::msg::TwistStamped msg;
  msg.header.stamp = stamp;
  msg.header.frame_id = kBaseLinkFrame;
  msg.twist.linear.x = linear_mps;
  msg.twist.angular.z = angular_rps;
  return msg;
}

}  // namespace

MotionArbiterNode::MotionArbiterNode(const rclcpp::NodeOptions& options)
    : rclcpp_lifecycle::LifecycleNode("motion_arbiter", options) {}

MotionArbiterNode::CallbackReturn MotionArbiterNode::on_configure(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  ArbiterConfig config;
  bool ok = true;
  ok = declare_required_double(*this, "cmd_timeout_s", config.cmd_timeout_s) && ok;
  ok = declare_required_double(*this, "state_timeout_s", config.state_timeout_s) && ok;
  ok = declare_required_double(*this, "speed_limit_floor_mps", config.speed_limit_floor_mps) && ok;
  ok = declare_required_double(*this, "heartbeat_hz", config.heartbeat_hz) && ok;
  ok = declare_required_double(*this, "max_linear_mps", config.max_linear_mps) && ok;
  ok = declare_required_double(*this, "max_angular_rps", config.max_angular_rps) && ok;
  ok = declare_required_double(*this, "max_linear_accel_mps2", config.max_linear_accel_mps2) && ok;
  ok = declare_required_double(*this, "max_linear_decel_mps2", config.max_linear_decel_mps2) && ok;
  ok =
      declare_required_double(*this, "max_angular_accel_rps2", config.max_angular_accel_rps2) && ok;
  ok = declare_required_double(*this, "teleop_max_linear_mps", config.teleop_max_linear_mps) && ok;
  ok = declare_required_double(*this, "degraded_max_linear_mps", config.degraded_max_linear_mps) &&
       ok;

  try {
    if (!has_parameter("site_max_linear_mps")) {
      declare_parameter("site_max_linear_mps", rclcpp::PARAMETER_DOUBLE);
    }
    double site_max = std::numeric_limits<double>::infinity();
    if (get_parameter("site_max_linear_mps", site_max)) {
      config.site_max_linear_mps = site_max;
    }
  } catch (const rclcpp::exceptions::InvalidParameterTypeException& ex) {
    RCLCPP_ERROR(get_logger(), "Invalid type for parameter 'site_max_linear_mps': %s", ex.what());
    ok = false;
  }

  if (!ok) {
    return CallbackReturn::FAILURE;
  }

  std::string error;
  auto core = ArbiterCore::create(config, &error);
  if (!core) {
    RCLCPP_ERROR(get_logger(), "Invalid motion_arbiter configuration: %s", error.c_str());
    return CallbackReturn::FAILURE;
  }

  const auto period = kargo_common::units::seconds_to_duration(1.0 / config.heartbeat_hz);
  if (!period || *period <= Nanoseconds::zero()) {
    RCLCPP_ERROR(get_logger(), "Invalid heartbeat_hz period");
    return CallbackReturn::FAILURE;
  }

  const auto cmd_qos = kargo_common::qos::command();
  const auto state_qos = kargo_common::qos::state_latched();
  const auto events_qos = kargo_common::qos::events();

  auto cmd_pub = create_publisher<geometry_msgs::msg::TwistStamped>("/platform/cmd_vel", cmd_qos);
  auto hb_pub = create_publisher<std_msgs::msg::UInt32>("/safety/heartbeat", cmd_qos);

  {
    const std::scoped_lock lock(mutex_);
    core_.emplace(*core);
    cmd_vel_pub_ = cmd_pub;
    heartbeat_pub_ = hb_pub;
  }

  teleop_sub_ = create_subscription<geometry_msgs::msg::TwistStamped>(
      "/cmd_vel/teleop", cmd_qos,
      [this](const geometry_msgs::msg::TwistStamped::ConstSharedPtr& msg) {
        on_command(CommandSource::kTeleop, msg);
      });
  mission_sub_ = create_subscription<geometry_msgs::msg::TwistStamped>(
      "/cmd_vel/mission", cmd_qos,
      [this](const geometry_msgs::msg::TwistStamped::ConstSharedPtr& msg) {
        on_command(CommandSource::kMission, msg);
      });
  nav_sub_ = create_subscription<geometry_msgs::msg::TwistStamped>(
      "/cmd_vel/nav", cmd_qos, [this](const geometry_msgs::msg::TwistStamped::ConstSharedPtr& msg) {
        on_command(CommandSource::kNav, msg);
      });

  system_state_sub_ = create_subscription<kargo_interfaces::msg::SystemState>(
      "/system/state", state_qos,
      [this](const kargo_interfaces::msg::SystemState::ConstSharedPtr& msg) {
        on_system_state(msg);
      });
  safety_state_sub_ = create_subscription<kargo_interfaces::msg::SafetyState>(
      "/safety/state", state_qos,
      [this](const kargo_interfaces::msg::SafetyState::ConstSharedPtr& msg) {
        on_safety_state(msg);
      });
  speed_limit_sub_ = create_subscription<kargo_interfaces::msg::SpeedLimitRequest>(
      "/safety/speed_limit", events_qos,
      [this](const kargo_interfaces::msg::SpeedLimitRequest::ConstSharedPtr& msg) {
        on_speed_limit(msg);
      });

  timer_ = rclcpp::create_timer(this, get_clock(), *period, [this]() { on_timer(); });
  timer_->cancel();
  return CallbackReturn::SUCCESS;
}

MotionArbiterNode::CallbackReturn MotionArbiterNode::on_activate(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  {
    const std::scoped_lock lock(mutex_);
    if (core_) {
      core_->reset();
    }
    if (cmd_vel_pub_) {
      cmd_vel_pub_->on_activate();
    }
    if (heartbeat_pub_) {
      heartbeat_pub_->on_activate();
    }
  }
  if (timer_) {
    timer_->reset();
  }
  return CallbackReturn::SUCCESS;
}

MotionArbiterNode::CallbackReturn MotionArbiterNode::on_deactivate(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  publish_zero_and_stop();
  return CallbackReturn::SUCCESS;
}

MotionArbiterNode::CallbackReturn MotionArbiterNode::on_cleanup(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  release_resources();
  return CallbackReturn::SUCCESS;
}

MotionArbiterNode::CallbackReturn MotionArbiterNode::on_shutdown(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  publish_zero_and_stop();
  release_resources();
  return CallbackReturn::SUCCESS;
}

MotionArbiterNode::CallbackReturn MotionArbiterNode::on_error(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  publish_zero_and_stop();
  release_resources();
  return CallbackReturn::SUCCESS;
}

void MotionArbiterNode::on_command(CommandSource source,
                                   const geometry_msgs::msg::TwistStamped::ConstSharedPtr& msg) {
  const std::scoped_lock lock(mutex_);
  if (!core_) {
    return;
  }
  const Nanoseconds now_ns(now().nanoseconds());
  core_->on_command(source, msg->twist.linear.x, msg->twist.angular.z,
                    stamp_to_ns(msg->header.stamp), now_ns);
}

void MotionArbiterNode::on_system_state(
    const kargo_interfaces::msg::SystemState::ConstSharedPtr& msg) {
  // N6: copy only scalar mode and timestamp (never strings).
  const std::scoped_lock lock(mutex_);
  if (!core_) {
    return;
  }
  const Nanoseconds now_ns(now().nanoseconds());
  core_->on_system_state(msg->mode, stamp_to_ns(msg->header.stamp), now_ns);
}

void MotionArbiterNode::on_safety_state(
    const kargo_interfaces::msg::SafetyState::ConstSharedPtr& msg) {
  // N6: copy only scalar level, speed_limit and timestamp (never triggers string[]).
  const std::scoped_lock lock(mutex_);
  if (!core_) {
    return;
  }
  const Nanoseconds now_ns(now().nanoseconds());
  core_->on_safety_state(msg->level, static_cast<double>(msg->speed_limit),
                         stamp_to_ns(msg->header.stamp), now_ns);
}

void MotionArbiterNode::on_speed_limit(
    const kargo_interfaces::msg::SpeedLimitRequest::ConstSharedPtr& msg) {
  // N6: pass string_view into fixed-capacity buffer (no allocation).
  const std::scoped_lock lock(mutex_);
  if (!core_) {
    return;
  }
  const Nanoseconds now_ns(now().nanoseconds());
  core_->on_speed_limit(msg->source, static_cast<double>(msg->max_linear_speed),
                        stamp_to_ns(msg->header.stamp), duration_to_ns(msg->validity), now_ns);
}

void MotionArbiterNode::on_timer() {
  rclcpp::Time now_time;
  ArbiterOutput out{};
  rclcpp_lifecycle::LifecyclePublisher<geometry_msgs::msg::TwistStamped>::SharedPtr cmd_pub;
  rclcpp_lifecycle::LifecyclePublisher<std_msgs::msg::UInt32>::SharedPtr hb_pub;
  {
    const std::scoped_lock lock(mutex_);
    if (!core_) {
      return;
    }
    now_time = now();
    out = core_->step(Nanoseconds(now_time.nanoseconds()));
    cmd_pub = cmd_vel_pub_;
    hb_pub = heartbeat_pub_;
  }

  // Stamp output with arbiter's own clock (never forward source stamp).
  const auto cmd_msg = make_cmd_msg(now_time, out.linear_mps, out.angular_rps);
  std_msgs::msg::UInt32 hb_msg;
  hb_msg.data = out.heartbeat;

  if (cmd_pub && cmd_pub->is_activated()) {
    cmd_pub->publish(cmd_msg);
  }
  if (hb_pub && hb_pub->is_activated()) {
    hb_pub->publish(hb_msg);
  }
}

void MotionArbiterNode::publish_zero_and_stop() {
  if (timer_) {
    timer_->cancel();
  }
  const std::scoped_lock lock(mutex_);
  if (core_) {
    core_->reset();
  }
  if (cmd_vel_pub_ && cmd_vel_pub_->is_activated()) {
    cmd_vel_pub_->publish(make_cmd_msg(now(), 0.0, 0.0));
    cmd_vel_pub_->on_deactivate();
  }
  if (heartbeat_pub_ && heartbeat_pub_->is_activated()) {
    heartbeat_pub_->on_deactivate();
  }
}

void MotionArbiterNode::release_resources() {
  if (timer_) {
    timer_->cancel();
  }
  timer_.reset();
  teleop_sub_.reset();
  mission_sub_.reset();
  nav_sub_.reset();
  system_state_sub_.reset();
  safety_state_sub_.reset();
  speed_limit_sub_.reset();
  const std::scoped_lock lock(mutex_);
  cmd_vel_pub_.reset();
  heartbeat_pub_.reset();
  core_.reset();
}

}  // namespace kargo_safety

RCLCPP_COMPONENTS_REGISTER_NODE(kargo_safety::MotionArbiterNode)
