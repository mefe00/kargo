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

// Pure C++20 system state machine (docs/05 §2, ADR-0012).
// Single owner of the ESTOP/FAULT latch; explicit transition table; no ROS dependency.

#include <cstdint>
#include <string>
#include <string_view>

#include "kargo_safety/arbiter_core.hpp"

namespace kargo_safety {

// Numeric values mirror kargo_interfaces/srv/SetSystemMode.srv.
enum class ModeRequest : std::uint8_t {
  kUnknown = 0,
  kIdle = 1,
  kManual = 2,
  kAutonomous = 3,
  kReset = 4,
};

// Raw safety causes evaluated by system_state independently of SafetyState when handling
// REQUEST_RESET (ADR-0012 S3).
struct RawSafetyCauses {
  bool estop_hw{false};
  bool tilt_estop{false};
  bool critical_fault{false};
  bool degraded_fault{false};

  bool has_estop_cause() const noexcept { return estop_hw || tilt_estop; }
  bool has_blocking_reset_cause() const noexcept {
    return estop_hw || tilt_estop || critical_fault;
  }
  bool has_any_fault() const noexcept {
    return estop_hw || tilt_estop || critical_fault || degraded_fault;
  }
};

struct TransitionResult {
  bool accepted{false};
  bool changed{false};
  SystemMode mode{SystemMode::kBoot};
  std::string message;
};

class SystemStateMachine {
 public:
  SystemStateMachine() noexcept = default;

  SystemMode mode() const noexcept { return mode_; }
  SystemMode previous_mode() const noexcept { return previous_mode_; }
  Nanoseconds last_transition() const noexcept { return last_transition_; }
  const std::string& reason() const noexcept { return reason_; }

  // BOOT -> IDLE once startup self-checks pass (unless raw ESTOP/FAULT is active).
  TransitionResult mark_boot_complete(const RawSafetyCauses& causes, std::uint8_t safety_level,
                                      Nanoseconds now);

  // Applies safety-driven automatic transitions (ESTOP, FAULT, AUTONOMOUS <-> DEGRADED).
  // Returns true if the mode changed.
  bool update_causes(const RawSafetyCauses& causes, std::uint8_t safety_level, Nanoseconds now);

  // Applies an explicit SetSystemMode request against the transition table.
  TransitionResult handle_request(std::uint8_t request, std::string_view requester,
                                  const RawSafetyCauses& causes, std::uint8_t safety_level,
                                  Nanoseconds now);

  // Forces any moving mode back to IDLE (e.g. on lifecycle deactivate/error) without clearing
  // latched FAULT/ESTOP states. Returns true if the mode changed.
  bool force_safe_stop(std::string reason, Nanoseconds now);

 private:
  bool transition_to(SystemMode next, std::string reason, Nanoseconds now);

  SystemMode mode_{SystemMode::kBoot};
  SystemMode previous_mode_{SystemMode::kBoot};
  Nanoseconds last_transition_{0};
  std::string reason_;
};

}  // namespace kargo_safety
