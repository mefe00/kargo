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

// Pure C++20 motion arbiter core (docs/05 §3, ADR-0004, ADR-0012).
// No ROS dependency, no dynamic memory allocation in callbacks/step, no exceptions on the hot path.
// Default-deny: unless SystemState and SafetyState are fresh and in their explicit allow-lists AND
// a selected command source is fresh, output is zero.

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <optional>
#include <string>
#include <string_view>

#include "kargo_common/topic_watchdog.hpp"

namespace kargo_safety {

using Nanoseconds = kargo_common::Nanoseconds;

// Numeric values mirror kargo_interfaces/msg/SystemState.msg.
enum class SystemMode : std::uint8_t {
  kBoot = 0,
  kIdle = 1,
  kManual = 2,
  kAutonomous = 3,
  kDegraded = 4,
  kFault = 5,
  kEstop = 6,
};

// Numeric values mirror kargo_interfaces/msg/SafetyState.msg.
enum class SafetyLevel : std::uint8_t {
  kUnknown = 0,
  kOk = 1,
  kSlow = 2,
  kStop = 3,
  kEstop = 4,
};

enum class CommandSource : std::uint8_t {
  kNone = 0,
  kTeleop = 1,
  kMission = 2,
  kNav = 3,
};

struct ArbiterConfig {
  double cmd_timeout_s{0.0};
  double state_timeout_s{0.0};
  double speed_limit_floor_mps{0.0};
  double heartbeat_hz{0.0};
  double max_linear_mps{0.0};
  double max_angular_rps{0.0};
  double max_linear_accel_mps2{0.0};
  double max_linear_decel_mps2{0.0};
  double max_angular_accel_rps2{0.0};
  double teleop_max_linear_mps{0.0};
  double degraded_max_linear_mps{0.0};
  // Optional site speed cap (+inf means no site cap configured).
  double site_max_linear_mps{std::numeric_limits<double>::infinity()};
};

// Returns std::nullopt when valid, or an error description (fail-closed: NaN/inf/<=0 rejected).
std::optional<std::string> validate(const ArbiterConfig& config);

struct ArbiterOutput {
  double linear_mps{0.0};
  double angular_rps{0.0};
  double effective_linear_cap_mps{0.0};
  double effective_angular_cap_rps{0.0};
  CommandSource active_source{CommandSource::kNone};
  std::uint32_t heartbeat{0};
  bool estop_active{false};
};

struct ArbiterCounters {
  std::uint64_t rejected_cmd{0};
  std::uint64_t rejected_state{0};
  std::uint64_t rejected_speed_limit{0};
};

class ArbiterCore {
 public:
  static constexpr std::size_t kMaxSpeedLimitSources = 16U;
  static constexpr std::size_t kMaxSourceNameLen = 63U;

  // Factory: returns std::nullopt on any invalid parameter (no silent defaults, docs/07 §3).
  static std::optional<ArbiterCore> create(const ArbiterConfig& config,
                                           std::string* error = nullptr);

  void on_command(CommandSource source, double linear_mps, double angular_rps, Nanoseconds stamp,
                  Nanoseconds now) noexcept;
  void on_system_state(std::uint8_t mode, Nanoseconds stamp, Nanoseconds now) noexcept;
  void on_safety_state(std::uint8_t level, double speed_limit_mps, Nanoseconds stamp,
                       Nanoseconds now) noexcept;
  void on_speed_limit(std::string_view source, double max_linear_speed_mps, Nanoseconds stamp,
                      Nanoseconds validity, Nanoseconds now) noexcept;

  // Evaluates one control tick at `now`, updates the internal ramp, increments heartbeat.
  ArbiterOutput step(Nanoseconds now) noexcept;

  // Resets ramp, watchdogs, states and speed limits to default-deny (used on deactivate/activate).
  void reset() noexcept;

  const ArbiterConfig& config() const noexcept { return config_; }
  const ArbiterCounters& counters() const noexcept { return counters_; }

 private:
  struct CommandSlot {
    double linear_mps{0.0};
    double angular_rps{0.0};
    Nanoseconds stamp{0};
    kargo_common::TopicWatchdog watchdog;
  };

  struct SpeedLimitSlot {
    std::array<char, kMaxSourceNameLen + 1U> source{};
    std::size_t source_len{0U};
    double limit_mps{0.0};
    Nanoseconds expires_at{0};
    bool active{false};
  };

  ArbiterCore(const ArbiterConfig& config, Nanoseconds cmd_timeout, Nanoseconds state_timeout,
              kargo_common::TopicWatchdog teleop_wd, kargo_common::TopicWatchdog mission_wd,
              kargo_common::TopicWatchdog nav_wd, kargo_common::TopicWatchdog system_wd,
              kargo_common::TopicWatchdog safety_wd) noexcept;

  CommandSlot* slot_for(CommandSource source) noexcept;
  bool command_fresh(const CommandSlot& slot, Nanoseconds now) const noexcept;
  static bool stamp_fresh(Nanoseconds now, Nanoseconds stamp, Nanoseconds timeout) noexcept;
  double compute_linear_cap(Nanoseconds now) noexcept;
  static double ramp_linear(double current, double target, double accel, double decel,
                            double dt_s) noexcept;
  static double ramp_angular(double current, double target, double max_accel, double dt_s) noexcept;

  ArbiterConfig config_;
  Nanoseconds cmd_timeout_;
  Nanoseconds state_timeout_;

  CommandSlot teleop_;
  CommandSlot mission_;
  CommandSlot nav_;

  std::uint8_t system_mode_{static_cast<std::uint8_t>(SystemMode::kBoot)};
  Nanoseconds system_stamp_{0};
  kargo_common::TopicWatchdog system_wd_;

  std::uint8_t safety_level_{static_cast<std::uint8_t>(SafetyLevel::kUnknown)};
  double safety_speed_limit_mps_{0.0};
  Nanoseconds safety_stamp_{0};
  kargo_common::TopicWatchdog safety_wd_;

  std::array<SpeedLimitSlot, kMaxSpeedLimitSources> speed_limits_{};

  double current_linear_{0.0};
  double current_angular_{0.0};
  std::optional<Nanoseconds> last_step_time_;
  std::uint32_t heartbeat_{0U};
  ArbiterCounters counters_{};
};

}  // namespace kargo_safety
