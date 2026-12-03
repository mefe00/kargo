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

#include "kargo_safety/arbiter_core.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <format>
#include <limits>
#include <optional>
#include <string>
#include <string_view>

#include "kargo_common/param_validation.hpp"
#include "kargo_common/units.hpp"

namespace kargo_safety {

namespace {

constexpr double kMaxStepDtSeconds = 1.0;

bool is_allowed_moving_mode(std::uint8_t mode) noexcept {
  return mode == static_cast<std::uint8_t>(SystemMode::kManual) ||
         mode == static_cast<std::uint8_t>(SystemMode::kAutonomous) ||
         mode == static_cast<std::uint8_t>(SystemMode::kDegraded);
}

bool is_allowed_safety_level(std::uint8_t level) noexcept {
  return level == static_cast<std::uint8_t>(SafetyLevel::kOk) ||
         level == static_cast<std::uint8_t>(SafetyLevel::kSlow);
}

// Strict minimum that treats any NaN as 0.0 (most restrictive) instead of ignoring it like fmin.
double strict_min(double a, double b) noexcept {
  if (std::isnan(a) || std::isnan(b)) {
    return 0.0;
  }
  return (a < b) ? a : b;
}

}  // namespace

std::optional<std::string> validate(const ArbiterConfig& config) {
  kargo_common::params::Errors errors;
  errors.add(kargo_common::params::require_positive("cmd_timeout_s", config.cmd_timeout_s));
  errors.add(kargo_common::params::require_positive("state_timeout_s", config.state_timeout_s));
  errors.add(kargo_common::params::require_positive("speed_limit_floor_mps",
                                                    config.speed_limit_floor_mps));
  errors.add(kargo_common::params::require_positive("heartbeat_hz", config.heartbeat_hz));
  errors.add(kargo_common::params::require_positive("max_linear_mps", config.max_linear_mps));
  errors.add(kargo_common::params::require_positive("max_angular_rps", config.max_angular_rps));
  errors.add(kargo_common::params::require_positive("max_linear_accel_mps2",
                                                    config.max_linear_accel_mps2));
  errors.add(kargo_common::params::require_positive("max_linear_decel_mps2",
                                                    config.max_linear_decel_mps2));
  errors.add(kargo_common::params::require_positive("max_angular_accel_rps2",
                                                    config.max_angular_accel_rps2));
  errors.add(kargo_common::params::require_positive("teleop_max_linear_mps",
                                                    config.teleop_max_linear_mps));
  errors.add(kargo_common::params::require_positive("degraded_max_linear_mps",
                                                    config.degraded_max_linear_mps));

  const bool site_is_pos_inf =
      std::isinf(config.site_max_linear_mps) && config.site_max_linear_mps > 0.0;
  if (!site_is_pos_inf) {
    errors.add(
        kargo_common::params::require_positive("site_max_linear_mps", config.site_max_linear_mps));
  }

  if (errors.ok()) {
    if (config.max_linear_decel_mps2 < config.max_linear_accel_mps2) {
      errors.add(std::format("max_linear_decel_mps2 ({}) must be >= max_linear_accel_mps2 ({})",
                             config.max_linear_decel_mps2, config.max_linear_accel_mps2));
    }
    if (config.degraded_max_linear_mps > config.max_linear_mps) {
      errors.add(std::format("degraded_max_linear_mps ({}) exceeds max_linear_mps ({})",
                             config.degraded_max_linear_mps, config.max_linear_mps));
    }
    if (config.teleop_max_linear_mps > config.max_linear_mps) {
      errors.add(std::format("teleop_max_linear_mps ({}) exceeds max_linear_mps ({})",
                             config.teleop_max_linear_mps, config.max_linear_mps));
    }
    if (config.speed_limit_floor_mps > config.degraded_max_linear_mps) {
      errors.add(std::format("speed_limit_floor_mps ({}) exceeds degraded_max_linear_mps ({})",
                             config.speed_limit_floor_mps, config.degraded_max_linear_mps));
    }
    const auto cmd_dur = kargo_common::units::seconds_to_duration(config.cmd_timeout_s);
    const auto state_dur = kargo_common::units::seconds_to_duration(config.state_timeout_s);
    const auto hb_dur = kargo_common::units::seconds_to_duration(1.0 / config.heartbeat_hz);
    if (!cmd_dur || *cmd_dur <= Nanoseconds::zero() || !state_dur ||
        *state_dur <= Nanoseconds::zero() || !hb_dur || *hb_dur <= Nanoseconds::zero()) {
      errors.add("timeout and heartbeat period values must be >= 1 ns");
    }
  }

  if (!errors.ok()) {
    return errors.summary();
  }
  return std::nullopt;
}

std::optional<ArbiterCore> ArbiterCore::create(const ArbiterConfig& config, std::string* error) {
  if (auto problem = validate(config)) {
    if (error != nullptr) {
      *error = *problem;
    }
    return std::nullopt;
  }

  const auto cmd_timeout = kargo_common::units::seconds_to_duration(config.cmd_timeout_s);
  const auto state_timeout = kargo_common::units::seconds_to_duration(config.state_timeout_s);
  if (!cmd_timeout || !state_timeout) {
    if (error != nullptr) {
      *error = "timeout values cannot be converted to nanoseconds";
    }
    return std::nullopt;
  }

  auto teleop_wd = kargo_common::TopicWatchdog::create({*cmd_timeout, Nanoseconds::zero()}, error);
  auto mission_wd = kargo_common::TopicWatchdog::create({*cmd_timeout, Nanoseconds::zero()}, error);
  auto nav_wd = kargo_common::TopicWatchdog::create({*cmd_timeout, Nanoseconds::zero()}, error);
  auto system_wd =
      kargo_common::TopicWatchdog::create({*state_timeout, Nanoseconds::zero()}, error);
  auto safety_wd =
      kargo_common::TopicWatchdog::create({*state_timeout, Nanoseconds::zero()}, error);
  if (!teleop_wd || !mission_wd || !nav_wd || !system_wd || !safety_wd) {
    return std::nullopt;
  }

  return ArbiterCore(config, *cmd_timeout, *state_timeout, *teleop_wd, *mission_wd, *nav_wd,
                     *system_wd, *safety_wd);
}

ArbiterCore::ArbiterCore(const ArbiterConfig& config, Nanoseconds cmd_timeout,
                         Nanoseconds state_timeout, kargo_common::TopicWatchdog teleop_wd,
                         kargo_common::TopicWatchdog mission_wd, kargo_common::TopicWatchdog nav_wd,
                         kargo_common::TopicWatchdog system_wd,
                         kargo_common::TopicWatchdog safety_wd) noexcept
    : config_(config),
      cmd_timeout_(cmd_timeout),
      state_timeout_(state_timeout),
      teleop_{0.0, 0.0, Nanoseconds::zero(), teleop_wd},
      mission_{0.0, 0.0, Nanoseconds::zero(), mission_wd},
      nav_{0.0, 0.0, Nanoseconds::zero(), nav_wd},
      system_wd_(system_wd),
      safety_wd_(safety_wd) {}

void ArbiterCore::reset() noexcept {
  teleop_.linear_mps = 0.0;
  teleop_.angular_rps = 0.0;
  teleop_.stamp = Nanoseconds::zero();
  teleop_.watchdog.reset();

  mission_.linear_mps = 0.0;
  mission_.angular_rps = 0.0;
  mission_.stamp = Nanoseconds::zero();
  mission_.watchdog.reset();

  nav_.linear_mps = 0.0;
  nav_.angular_rps = 0.0;
  nav_.stamp = Nanoseconds::zero();
  nav_.watchdog.reset();

  system_mode_ = static_cast<std::uint8_t>(SystemMode::kBoot);
  system_stamp_ = Nanoseconds::zero();
  system_wd_.reset();

  safety_level_ = static_cast<std::uint8_t>(SafetyLevel::kUnknown);
  safety_speed_limit_mps_ = 0.0;
  safety_stamp_ = Nanoseconds::zero();
  safety_wd_.reset();

  for (auto& slot : speed_limits_) {
    slot.active = false;
  }

  current_linear_ = 0.0;
  current_angular_ = 0.0;
  last_step_time_.reset();
}

ArbiterCore::CommandSlot* ArbiterCore::slot_for(CommandSource source) noexcept {
  switch (source) {
    case CommandSource::kTeleop:
      return &teleop_;
    case CommandSource::kMission:
      return &mission_;
    case CommandSource::kNav:
      return &nav_;
    case CommandSource::kNone:
      return nullptr;
  }
  return nullptr;
}

bool ArbiterCore::stamp_fresh(Nanoseconds now, Nanoseconds stamp, Nanoseconds timeout) noexcept {
  if (now < Nanoseconds::zero() || stamp <= Nanoseconds::zero() || stamp > now) {
    return false;
  }
  return (now - stamp) <= timeout;
}

bool ArbiterCore::command_fresh(const CommandSlot& slot, Nanoseconds now) const noexcept {
  return slot.watchdog.healthy(now) && stamp_fresh(now, slot.stamp, cmd_timeout_);
}

void ArbiterCore::on_command(CommandSource source, double linear_mps, double angular_rps,
                             Nanoseconds stamp, Nanoseconds now) noexcept {
  auto* slot = slot_for(source);
  if (slot == nullptr || !std::isfinite(linear_mps) || !std::isfinite(angular_rps) ||
      !stamp_fresh(now, stamp, cmd_timeout_)) {
    ++counters_.rejected_cmd;
    return;
  }
  slot->linear_mps = linear_mps;
  slot->angular_rps = angular_rps;
  slot->stamp = stamp;
  slot->watchdog.on_message(now);
}

void ArbiterCore::on_system_state(std::uint8_t mode, Nanoseconds stamp, Nanoseconds now) noexcept {
  if (!stamp_fresh(now, stamp, state_timeout_)) {
    ++counters_.rejected_state;
    // Fail-closed: a clock-skewed ESTOP must still immediately revoke any prior motion permission.
    if (mode == static_cast<std::uint8_t>(SystemMode::kEstop) && now > Nanoseconds::zero()) {
      system_mode_ = mode;
      system_stamp_ = now;
      system_wd_.on_message(now);
      current_linear_ = 0.0;
      current_angular_ = 0.0;
    }
    return;
  }
  system_mode_ = mode;
  system_stamp_ = stamp;
  system_wd_.on_message(now);
}

void ArbiterCore::on_safety_state(std::uint8_t level, double speed_limit_mps, Nanoseconds stamp,
                                  Nanoseconds now) noexcept {
  if (!stamp_fresh(now, stamp, state_timeout_)) {
    ++counters_.rejected_state;
    // Fail-closed: a clock-skewed LEVEL_ESTOP must still immediately stop motion.
    if (level == static_cast<std::uint8_t>(SafetyLevel::kEstop) && now > Nanoseconds::zero()) {
      safety_level_ = level;
      safety_speed_limit_mps_ = 0.0;
      safety_stamp_ = now;
      safety_wd_.on_message(now);
      current_linear_ = 0.0;
      current_angular_ = 0.0;
    }
    return;
  }
  safety_level_ = level;
  safety_speed_limit_mps_ = speed_limit_mps;
  safety_stamp_ = stamp;
  safety_wd_.on_message(now);
}

void ArbiterCore::on_speed_limit(std::string_view source, double max_linear_speed_mps,
                                 Nanoseconds stamp, Nanoseconds validity,
                                 Nanoseconds now) noexcept {
  if (source.empty() || source.size() > kMaxSourceNameLen || now < Nanoseconds::zero() ||
      stamp <= Nanoseconds::zero() || stamp > now || validity <= Nanoseconds::zero()) {
    ++counters_.rejected_speed_limit;
    return;
  }
  if (validity.count() > std::numeric_limits<Nanoseconds::rep>::max() - stamp.count()) {
    ++counters_.rejected_speed_limit;
    return;
  }
  const Nanoseconds expires_at = stamp + validity;
  if (expires_at <= now) {
    ++counters_.rejected_speed_limit;
    return;
  }

  // Locate existing slot or reclaim an expired/free slot without allocating.
  SpeedLimitSlot* target = nullptr;
  for (auto& slot : speed_limits_) {
    if (slot.active && slot.source_len == source.size() &&
        std::memcmp(slot.source.data(), source.data(), source.size()) == 0) {
      target = &slot;
      break;
    }
  }
  if (target == nullptr) {
    for (auto& slot : speed_limits_) {
      if (!slot.active || slot.expires_at <= now) {
        slot.active = false;
        target = &slot;
        break;
      }
    }
  }
  if (target == nullptr) {
    ++counters_.rejected_speed_limit;
    return;
  }

  // +inf explicitly cancels this source's active cap.
  if (std::isinf(max_linear_speed_mps) && max_linear_speed_mps > 0.0) {
    target->active = false;
    return;
  }

  // NaN, negative, or below-floor values clamp to the positive floor (never stop via speed_limit).
  double clamped = config_.speed_limit_floor_mps;
  if (std::isfinite(max_linear_speed_mps) &&
      max_linear_speed_mps >= config_.speed_limit_floor_mps) {
    clamped = max_linear_speed_mps;
  }

  std::memcpy(target->source.data(), source.data(), source.size());
  target->source[source.size()] = '\0';
  target->source_len = source.size();
  target->limit_mps = clamped;
  target->expires_at = expires_at;
  target->active = true;
}

double ArbiterCore::compute_linear_cap(Nanoseconds now) noexcept {
  double cap = config_.max_linear_mps;
  if (std::isfinite(config_.site_max_linear_mps)) {
    cap = strict_min(cap, config_.site_max_linear_mps);
  }

  if (system_mode_ == static_cast<std::uint8_t>(SystemMode::kManual)) {
    cap = strict_min(cap, config_.teleop_max_linear_mps);
  } else if (system_mode_ == static_cast<std::uint8_t>(SystemMode::kDegraded)) {
    cap = strict_min(cap, config_.degraded_max_linear_mps);
  }

  // N1: SafetyState.speed_limit applies at every allowed level; NaN / <0 / non-finite in SLOW -> 0.
  if (std::isnan(safety_speed_limit_mps_) || safety_speed_limit_mps_ < 0.0) {
    return 0.0;
  }
  if (safety_level_ == static_cast<std::uint8_t>(SafetyLevel::kSlow)) {
    if (!std::isfinite(safety_speed_limit_mps_)) {
      return 0.0;
    }
    cap = strict_min(cap, safety_speed_limit_mps_);
  } else if (std::isfinite(safety_speed_limit_mps_)) {
    cap = strict_min(cap, safety_speed_limit_mps_);
  }

  // Active SpeedLimitRequest entries can lower the cap down to speed_limit_floor_mps, never to 0.
  if (cap > config_.speed_limit_floor_mps) {
    for (auto& slot : speed_limits_) {
      if (!slot.active) {
        continue;
      }
      if (slot.expires_at <= now) {
        slot.active = false;
        continue;
      }
      const double request_cap = std::max(slot.limit_mps, config_.speed_limit_floor_mps);
      cap = strict_min(cap, request_cap);
    }
  }

  return (std::isfinite(cap) && cap > 0.0) ? cap : 0.0;
}

double ArbiterCore::ramp_linear(double current, double target, double accel, double decel,
                                double dt_s) noexcept {
  if (!std::isfinite(current) || !std::isfinite(target)) {
    return 0.0;
  }
  if (dt_s <= 0.0) {
    return current;
  }
  const bool braking_pos = (current > 0.0 && target < current);
  const bool braking_neg = (current < 0.0 && target > current);
  if (braking_pos) {
    const double next = std::max(target, current - decel * dt_s);
    return (target < 0.0 && next < 0.0) ? 0.0 : next;
  }
  if (braking_neg) {
    const double next = std::min(target, current + decel * dt_s);
    return (target > 0.0 && next > 0.0) ? 0.0 : next;
  }
  const double step = accel * dt_s;
  return (target > current) ? std::min(target, current + step) : std::max(target, current - step);
}

double ArbiterCore::ramp_angular(double current, double target, double max_accel,
                                 double dt_s) noexcept {
  if (!std::isfinite(current) || !std::isfinite(target)) {
    return 0.0;
  }
  if (dt_s <= 0.0) {
    return current;
  }
  const double step = max_accel * dt_s;
  return (target > current) ? std::min(target, current + step) : std::max(target, current - step);
}

ArbiterOutput ArbiterCore::step(Nanoseconds now) noexcept {
  ++heartbeat_;
  ArbiterOutput out{};
  out.heartbeat = heartbeat_;

  if (now < Nanoseconds::zero()) {
    current_linear_ = 0.0;
    current_angular_ = 0.0;
    last_step_time_.reset();
    return out;
  }

  double dt_s = 0.0;
  if (last_step_time_) {
    if (now < *last_step_time_) {
      // Clock jumped backwards: fail-safe immediate stop and reset step reference.
      current_linear_ = 0.0;
      current_angular_ = 0.0;
      last_step_time_ = now;
      return out;
    }
    dt_s =
        std::min(std::chrono::duration<double>(now - *last_step_time_).count(), kMaxStepDtSeconds);
  }
  last_step_time_ = now;

  // Check state freshness (F-20) via both TopicWatchdog::healthy(now) and header stamp.
  const bool sys_fresh = system_wd_.healthy(now) && stamp_fresh(now, system_stamp_, state_timeout_);
  const bool safety_fresh =
      safety_wd_.healthy(now) && stamp_fresh(now, safety_stamp_, state_timeout_);

  const bool estop =
      (sys_fresh && system_mode_ == static_cast<std::uint8_t>(SystemMode::kEstop)) ||
      (safety_fresh && safety_level_ == static_cast<std::uint8_t>(SafetyLevel::kEstop));
  out.estop_active = estop;
  if (estop) {
    current_linear_ = 0.0;
    current_angular_ = 0.0;
    return out;
  }

  double target_linear = 0.0;
  double target_angular = 0.0;

  if (sys_fresh && safety_fresh && is_allowed_moving_mode(system_mode_) &&
      is_allowed_safety_level(safety_level_)) {
    const double v_cap = compute_linear_cap(now);
    const double w_cap = std::clamp(config_.max_angular_rps * (v_cap / config_.max_linear_mps), 0.0,
                                    config_.max_angular_rps);
    out.effective_linear_cap_mps = v_cap;
    out.effective_angular_cap_rps = w_cap;

    const CommandSlot* chosen = nullptr;
    CommandSource chosen_id = CommandSource::kNone;

    if (system_mode_ == static_cast<std::uint8_t>(SystemMode::kManual)) {
      if (command_fresh(teleop_, now)) {
        chosen = &teleop_;
        chosen_id = CommandSource::kTeleop;
      }
    } else {
      // AUTONOMOUS and DEGRADED: mission > nav, teleop NEVER (ADR-0012 S4).
      if (command_fresh(mission_, now)) {
        chosen = &mission_;
        chosen_id = CommandSource::kMission;
      } else if (command_fresh(nav_, now)) {
        chosen = &nav_;
        chosen_id = CommandSource::kNav;
      }
    }

    if (chosen != nullptr && v_cap > 0.0) {
      target_linear = std::clamp(chosen->linear_mps, -v_cap, v_cap);
      target_angular = std::clamp(chosen->angular_rps, -w_cap, w_cap);
      out.active_source = chosen_id;
    }
  }

  current_linear_ = ramp_linear(current_linear_, target_linear, config_.max_linear_accel_mps2,
                                config_.max_linear_decel_mps2, dt_s);
  current_angular_ =
      ramp_angular(current_angular_, target_angular, config_.max_angular_accel_rps2, dt_s);

  if (!std::isfinite(current_linear_) || !std::isfinite(current_angular_)) {
    current_linear_ = 0.0;
    current_angular_ = 0.0;
  }

  out.linear_mps = current_linear_;
  out.angular_rps = current_angular_;
  return out;
}

}  // namespace kargo_safety
