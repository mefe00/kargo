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

#include "kargo_safety/system_state_node.hpp"

#include <algorithm>
#include <cstdint>
#include <string>

#include "kargo_common/param_validation.hpp"
#include "kargo_common/qos.hpp"
#include "kargo_common/units.hpp"
#include "rclcpp_components/register_node_macro.hpp"

namespace kargo_safety {

namespace {

constexpr double kMinPublishRateHz = 1.0;
constexpr double kDefaultPublishRateHz = 2.0;
constexpr double kDefaultStateTimeoutS = 1.5;

Nanoseconds stamp_to_ns(const builtin_interfaces::msg::Time& stamp) noexcept {
  return Nanoseconds(static_cast<std::int64_t>(stamp.sec) * 1'000'000'000LL +
                     static_cast<std::int64_t>(stamp.nanosec));
}

builtin_interfaces::msg::Time ns_to_time(Nanoseconds ns) noexcept {
  builtin_interfaces::msg::Time t;
  const std::int64_t total = ns.count();
  if (total <= 0) {
    return t;
  }
  t.sec = static_cast<std::int32_t>(total / 1'000'000'000LL);
  t.nanosec = static_cast<std::uint32_t>(total % 1'000'000'000LL);
  return t;
}

bool stamp_fresh(Nanoseconds now_ns, Nanoseconds stamp_ns, Nanoseconds timeout) noexcept {
  return now_ns >= Nanoseconds::zero() && stamp_ns > Nanoseconds::zero() && stamp_ns <= now_ns &&
         (now_ns - stamp_ns) <= timeout;
}

}  // namespace

SystemStateNode::SystemStateNode(const rclcpp::NodeOptions& options)
    : rclcpp_lifecycle::LifecycleNode("system_state", options) {}

SystemStateNode::CallbackReturn SystemStateNode::on_configure(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  if (!has_parameter("publish_rate_hz")) {
    declare_parameter<double>("publish_rate_hz", kDefaultPublishRateHz);
  }
  if (!has_parameter("state_timeout_s")) {
    declare_parameter<double>("state_timeout_s", kDefaultStateTimeoutS);
  }

  publish_rate_hz_ = get_parameter("publish_rate_hz").as_double();
  const double state_timeout_s = get_parameter("state_timeout_s").as_double();

  kargo_common::params::Errors errors;
  errors.add(kargo_common::params::require_in_range("publish_rate_hz", publish_rate_hz_,
                                                    kMinPublishRateHz, 50.0));
  errors.add(kargo_common::params::require_in_range("state_timeout_s", state_timeout_s, 0.1, 10.0));
  if (!errors.ok()) {
    RCLCPP_ERROR(get_logger(), "%s", errors.summary().c_str());
    return CallbackReturn::FAILURE;
  }

  const auto period = kargo_common::units::seconds_to_duration(1.0 / publish_rate_hz_);
  const auto timeout = kargo_common::units::seconds_to_duration(state_timeout_s);
  if (!period || *period <= Nanoseconds::zero() || !timeout || *timeout <= Nanoseconds::zero()) {
    return CallbackReturn::FAILURE;
  }
  auto wd = kargo_common::TopicWatchdog::create({*timeout, Nanoseconds::zero()});
  if (!wd) {
    return CallbackReturn::FAILURE;
  }

  {
    const std::scoped_lock lock(mutex_);
    state_timeout_ = *timeout;
    safety_wd_.emplace(*wd);
  }

  const auto state_qos = kargo_common::qos::state_latched();
  const auto events_qos = kargo_common::qos::events();

  state_pub_ = create_publisher<kargo_interfaces::msg::SystemState>("/system/state", state_qos);
  event_pub_ = create_publisher<kargo_interfaces::msg::SafetyEvent>("/safety/events", events_qos);

  estop_hw_sub_ = create_subscription<std_msgs::msg::Bool>(
      "/safety/estop_hw", state_qos,
      [this](const std_msgs::msg::Bool::ConstSharedPtr& msg) { on_estop_hw(msg); });
  safety_state_sub_ = create_subscription<kargo_interfaces::msg::SafetyState>(
      "/safety/state", state_qos,
      [this](const kargo_interfaces::msg::SafetyState::ConstSharedPtr& msg) {
        on_safety_state(msg);
      });

  set_mode_srv_ = create_service<kargo_interfaces::srv::SetSystemMode>(
      "/system/set_mode",
      [this](const std::shared_ptr<kargo_interfaces::srv::SetSystemMode::Request>& req,
             const std::shared_ptr<kargo_interfaces::srv::SetSystemMode::Response>& res) {
        on_set_mode(req, res);
      });

  timer_ = rclcpp::create_timer(this, get_clock(), *period, [this]() { publish_state(now()); });
  timer_->cancel();
  return CallbackReturn::SUCCESS;
}

SystemStateNode::CallbackReturn SystemStateNode::on_activate(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  if (state_pub_) {
    state_pub_->on_activate();
  }
  if (event_pub_) {
    event_pub_->on_activate();
  }

  rclcpp::Time stamp;
  {
    const std::scoped_lock lock(mutex_);
    active_ = true;
    stamp = now();
    const Nanoseconds now_ns(stamp.nanoseconds());
    const auto eff_level = effective_safety_level_locked(now_ns);
    fsm_.mark_boot_complete(causes_, eff_level, now_ns);
  }
  publish_state(stamp);
  if (timer_) {
    timer_->reset();
  }
  return CallbackReturn::SUCCESS;
}

SystemStateNode::CallbackReturn SystemStateNode::on_deactivate(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  safe_stop_and_deactivate("system_state deactivated");
  return CallbackReturn::SUCCESS;
}

SystemStateNode::CallbackReturn SystemStateNode::on_cleanup(
    const rclcpp_lifecycle::State& /*previous_state*/) {
  if (timer_) {
    timer_->cancel();
  }
  timer_.reset();
  set_mode_srv_.reset();
  estop_hw_sub_.reset();
  safety_state_sub_.reset();
  state_pub_.reset();
  event_pub_.reset();
  const std::scoped_lock lock(mutex_);
  active_ = false;
  fsm_ = SystemStateMachine();
  causes_ = RawSafetyCauses{};
  safety_level_ = static_cast<std::uint8_t>(SafetyLevel::kUnknown);
  safety_stamp_ = Nanoseconds::zero();
  safety_wd_.reset();
  return CallbackReturn::SUCCESS;
}

SystemStateNode::CallbackReturn SystemStateNode::on_shutdown(
    const rclcpp_lifecycle::State& previous_state) {
  safe_stop_and_deactivate("system_state shutdown");
  on_cleanup(previous_state);
  return CallbackReturn::SUCCESS;
}

SystemStateNode::CallbackReturn SystemStateNode::on_error(
    const rclcpp_lifecycle::State& previous_state) {
  safe_stop_and_deactivate("system_state lifecycle error");
  on_cleanup(previous_state);
  return CallbackReturn::SUCCESS;
}

std::uint8_t SystemStateNode::effective_safety_level_locked(Nanoseconds now_ns) const noexcept {
  if (!safety_wd_ || !safety_wd_->healthy(now_ns) ||
      !stamp_fresh(now_ns, safety_stamp_, state_timeout_)) {
    return static_cast<std::uint8_t>(SafetyLevel::kUnknown);
  }
  return safety_level_;
}

void SystemStateNode::safe_stop_and_deactivate(const std::string& reason) {
  if (timer_) {
    timer_->cancel();
  }
  rclcpp::Time stamp;
  {
    const std::scoped_lock lock(mutex_);
    active_ = false;
    stamp = now();
    (void)fsm_.force_safe_stop(reason, Nanoseconds(stamp.nanoseconds()));
  }
  // Publish IDLE (or preserved FAULT/ESTOP) once before deactivating so arbiter stops immediately.
  publish_state(stamp);
  if (state_pub_ && state_pub_->is_activated()) {
    state_pub_->on_deactivate();
  }
  if (event_pub_ && event_pub_->is_activated()) {
    event_pub_->on_deactivate();
  }
}

void SystemStateNode::on_estop_hw(const std_msgs::msg::Bool::ConstSharedPtr& msg) {
  rclcpp::Time stamp;
  bool changed = false;
  SystemMode new_mode = SystemMode::kBoot;
  std::string reason;
  {
    const std::scoped_lock lock(mutex_);
    stamp = now();
    const Nanoseconds now_ns(stamp.nanoseconds());
    causes_.estop_hw = msg->data;
    changed = fsm_.update_causes(causes_, effective_safety_level_locked(now_ns), now_ns);
    new_mode = fsm_.mode();
    reason = fsm_.reason();
  }
  if (changed) {
    publish_state(stamp);
    if (new_mode == SystemMode::kEstop) {
      publish_event(stamp, kargo_interfaces::msg::SafetyEvent::SEVERITY_CRITICAL, "F-12", true,
                    reason);
    }
  }
}

void SystemStateNode::on_safety_state(
    const kargo_interfaces::msg::SafetyState::ConstSharedPtr& msg) {
  rclcpp::Time stamp;
  bool changed = false;
  SystemMode new_mode = SystemMode::kBoot;
  std::string reason;
  {
    const std::scoped_lock lock(mutex_);
    stamp = now();
    const Nanoseconds now_ns(stamp.nanoseconds());
    const Nanoseconds msg_stamp = stamp_to_ns(msg->header.stamp);
    const bool fresh = stamp_fresh(now_ns, msg_stamp, state_timeout_);
    using Safety = kargo_interfaces::msg::SafetyState;
    const bool critical =
        std::any_of(msg->triggers.begin(), msg->triggers.end(),
                    [](const auto& trigger) { return trigger.starts_with("fault:"); });
    const bool emergency = msg->level == Safety::LEVEL_ESTOP;
    if (!fresh || msg_stamp <= safety_stamp_) {
      // Out-of-order reports may only strengthen an existing inhibition.
      if (!emergency && !critical) {
        return;
      }
      causes_.critical_fault |= critical;
      if (emergency || safety_level_ != Safety::LEVEL_ESTOP) {
        safety_level_ = emergency ? Safety::LEVEL_ESTOP : Safety::LEVEL_STOP;
      }
      safety_stamp_ = std::max(safety_stamp_, now_ns);
    } else {
      safety_level_ = msg->level;
      safety_stamp_ = msg_stamp;
      causes_.critical_fault = critical;
    }
    if (safety_wd_) {
      safety_wd_->on_message(now_ns);
    }
    changed = fsm_.update_causes(causes_, effective_safety_level_locked(now_ns), now_ns);
    new_mode = fsm_.mode();
    reason = fsm_.reason();
  }
  if (changed) {
    publish_state(stamp);
    if (new_mode == SystemMode::kEstop) {
      publish_event(stamp, kargo_interfaces::msg::SafetyEvent::SEVERITY_CRITICAL, "estop", true,
                    reason);
    } else if (new_mode == SystemMode::kFault) {
      publish_event(stamp, kargo_interfaces::msg::SafetyEvent::SEVERITY_ERROR, "fault", true,
                    reason);
    } else if (new_mode == SystemMode::kDegraded) {
      publish_event(stamp, kargo_interfaces::msg::SafetyEvent::SEVERITY_WARNING, "degraded", true,
                    reason);
    }
  }
}

void SystemStateNode::on_set_mode(
    const std::shared_ptr<kargo_interfaces::srv::SetSystemMode::Request>& req,
    const std::shared_ptr<kargo_interfaces::srv::SetSystemMode::Response>& res) {
  rclcpp::Time stamp;
  TransitionResult result;
  SystemMode prev_mode = SystemMode::kBoot;
  {
    const std::scoped_lock lock(mutex_);
    stamp = now();
    if (!active_) {
      res->accepted = false;
      res->mode = static_cast<std::uint8_t>(fsm_.mode());
      res->message = "system_state node is inactive";
      return;
    }
    const Nanoseconds now_ns(stamp.nanoseconds());
    prev_mode = fsm_.mode();
    result = fsm_.handle_request(req->request, req->requester, causes_,
                                 effective_safety_level_locked(now_ns), now_ns);
  }
  res->accepted = result.accepted;
  res->mode = static_cast<std::uint8_t>(result.mode);
  res->message = result.message;

  if (result.changed) {
    publish_state(stamp);
    if (req->request == kargo_interfaces::srv::SetSystemMode::Request::REQUEST_RESET) {
      const std::string code = (prev_mode == SystemMode::kFault) ? "fault_reset" : "estop_reset";
      publish_event(stamp, kargo_interfaces::msg::SafetyEvent::SEVERITY_INFO, code, false,
                    "operator reset by " + req->requester);
    }
  } else if (!result.accepted &&
             req->request == kargo_interfaces::srv::SetSystemMode::Request::REQUEST_RESET) {
    publish_event(stamp, kargo_interfaces::msg::SafetyEvent::SEVERITY_WARNING, "reset_rejected",
                  true, result.message + " (requester=" + req->requester + ")");
  }
}

void SystemStateNode::publish_state(const rclcpp::Time& stamp) {
  if (!state_pub_ || !state_pub_->is_activated()) {
    return;
  }
  kargo_interfaces::msg::SystemState msg;
  msg.header.stamp = stamp;
  {
    const std::scoped_lock lock(mutex_);
    msg.mode = static_cast<std::uint8_t>(fsm_.mode());
    msg.previous_mode = static_cast<std::uint8_t>(fsm_.previous_mode());
    msg.last_transition = ns_to_time(fsm_.last_transition());
    msg.reason = fsm_.reason();
  }
  state_pub_->publish(msg);
}

void SystemStateNode::publish_event(const rclcpp::Time& stamp, std::uint8_t severity,
                                    const std::string& code, bool active,
                                    const std::string& description) {
  if (!event_pub_ || !event_pub_->is_activated()) {
    return;
  }
  kargo_interfaces::msg::SafetyEvent ev;
  ev.header.stamp = stamp;
  ev.source = "kargo_safety/system_state";
  ev.code = code;
  ev.severity = severity;
  ev.active = active;
  ev.description = description;
  event_pub_->publish(ev);
}

}  // namespace kargo_safety

RCLCPP_COMPONENTS_REGISTER_NODE(kargo_safety::SystemStateNode)
