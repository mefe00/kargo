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

#include "kargo_safety/system_state_machine.hpp"

#include <string>
#include <string_view>
#include <utility>

namespace kargo_safety {

namespace {

bool is_mission_requester(std::string_view requester) noexcept {
  return requester == "kargo_mission" || requester.starts_with("kargo_mission/") ||
         requester.starts_with("kargo_mission:");
}

std::string estop_reason(const RawSafetyCauses& causes, std::uint8_t safety_level) {
  if (causes.estop_hw) {
    return "estop_hw pressed";
  }
  if (causes.tilt_estop) {
    return "tilt threshold exceeded";
  }
  if (safety_level == static_cast<std::uint8_t>(SafetyLevel::kEstop)) {
    return "safety_state ESTOP";
  }
  return "estop triggered";
}

}  // namespace

bool SystemStateMachine::transition_to(SystemMode next, std::string reason, Nanoseconds now) {
  if (next == mode_) {
    return false;
  }
  previous_mode_ = mode_;
  mode_ = next;
  last_transition_ = now;
  reason_ = std::move(reason);
  return true;
}

bool SystemStateMachine::force_safe_stop(std::string reason, Nanoseconds now) {
  if (mode_ == SystemMode::kManual || mode_ == SystemMode::kAutonomous ||
      mode_ == SystemMode::kDegraded) {
    return transition_to(SystemMode::kIdle, std::move(reason), now);
  }
  return false;  // Keep BOOT, IDLE, and latched FAULT/ESTOP intact.
}

TransitionResult SystemStateMachine::mark_boot_complete(const RawSafetyCauses& causes,
                                                        std::uint8_t safety_level,
                                                        Nanoseconds now) {
  const auto before = mode_;
  update_causes(causes, safety_level, now);
  if (mode_ != SystemMode::kBoot) {
    return {false, mode_ != before, mode_, "not in BOOT mode"};
  }
  (void)transition_to(SystemMode::kIdle, "boot complete", now);
  return {true, mode_ != before, mode_, "transitioned to IDLE"};
}

bool SystemStateMachine::update_causes(const RawSafetyCauses& causes, std::uint8_t safety_level,
                                       Nanoseconds now) {
  const bool estop_now =
      causes.has_estop_cause() || safety_level == static_cast<std::uint8_t>(SafetyLevel::kEstop);
  if (estop_now) {
    return transition_to(SystemMode::kEstop, estop_reason(causes, safety_level), now);
  }
  if (mode_ == SystemMode::kEstop) {
    return false;  // Latched until explicit operator REQUEST_RESET (ADR-0012 S3).
  }

  if (causes.critical_fault) {
    return transition_to(SystemMode::kFault, "critical fault", now);
  }
  if (mode_ == SystemMode::kFault) {
    return false;  // Latched until explicit operator REQUEST_RESET.
  }

  // ADR-0012 S4: AUTONOMOUS <-> DEGRADED on non-critical fault; MANUAL stays MANUAL.
  const bool degraded_now =
      causes.degraded_fault || safety_level == static_cast<std::uint8_t>(SafetyLevel::kSlow);
  if (mode_ == SystemMode::kAutonomous && degraded_now) {
    return transition_to(SystemMode::kDegraded, "non-critical fault", now);
  }
  if (mode_ == SystemMode::kDegraded && !causes.degraded_fault &&
      safety_level == static_cast<std::uint8_t>(SafetyLevel::kOk)) {
    return transition_to(SystemMode::kAutonomous, "degraded condition cleared", now);
  }
  return false;
}

TransitionResult SystemStateMachine::handle_request(std::uint8_t request,
                                                    std::string_view requester,
                                                    const RawSafetyCauses& causes,
                                                    std::uint8_t safety_level, Nanoseconds now) {
  const auto before = mode_;
  // Always apply raw safety causes first so a stale transition cannot race an active ESTOP.
  update_causes(causes, safety_level, now);

  switch (request) {
    case static_cast<std::uint8_t>(ModeRequest::kIdle): {
      if (mode_ == SystemMode::kIdle) {
        return {true, mode_ != before, mode_, "already in IDLE"};
      }
      if (mode_ == SystemMode::kManual || mode_ == SystemMode::kAutonomous ||
          mode_ == SystemMode::kDegraded) {
        (void)transition_to(SystemMode::kIdle, "operator requested IDLE", now);
        return {true, mode_ != before, mode_, "transitioned to IDLE"};
      }
      return {false, mode_ != before, mode_,
              "cannot transition to IDLE from current mode (use RESET)"};
    }

    case static_cast<std::uint8_t>(ModeRequest::kManual): {
      if (mode_ == SystemMode::kManual) {
        return {true, mode_ != before, mode_, "already in MANUAL"};
      }
      if (mode_ == SystemMode::kIdle || mode_ == SystemMode::kAutonomous ||
          mode_ == SystemMode::kDegraded) {
        (void)transition_to(SystemMode::kManual, "operator requested MANUAL", now);
        return {true, mode_ != before, mode_, "transitioned to MANUAL"};
      }
      return {false, mode_ != before, mode_, "cannot enter MANUAL from current mode"};
    }

    case static_cast<std::uint8_t>(ModeRequest::kAutonomous): {
      if (mode_ == SystemMode::kAutonomous) {
        return {true, mode_ != before, mode_, "already in AUTONOMOUS"};
      }
      if (mode_ != SystemMode::kIdle && mode_ != SystemMode::kManual) {
        return {false, mode_ != before, mode_, "cannot enter AUTONOMOUS from current mode"};
      }
      if (causes.has_any_fault() || safety_level != static_cast<std::uint8_t>(SafetyLevel::kOk)) {
        return {false, mode_ != before, mode_, "safety state is not OK; AUTONOMOUS rejected"};
      }
      (void)transition_to(SystemMode::kAutonomous, "requested AUTONOMOUS", now);
      return {true, mode_ != before, mode_, "transitioned to AUTONOMOUS"};
    }

    case static_cast<std::uint8_t>(ModeRequest::kReset): {
      if (requester.empty() || is_mission_requester(requester)) {
        return {false, mode_ != before, mode_,
                "REQUEST_RESET rejected: operator requester required"};
      }
      if (mode_ != SystemMode::kFault && mode_ != SystemMode::kEstop) {
        return {false, mode_ != before, mode_, "REQUEST_RESET only valid from FAULT or ESTOP"};
      }
      if (causes.estop_hw) {
        return {false, mode_ != before, mode_, "ESTOP button still pressed"};
      }
      if (causes.tilt_estop) {
        return {false, mode_ != before, mode_, "tilt ESTOP condition still active"};
      }
      if (causes.critical_fault) {
        return {false, mode_ != before, mode_, "critical fault still active"};
      }
      if (safety_level == static_cast<std::uint8_t>(SafetyLevel::kEstop)) {
        return {false, mode_ != before, mode_, "safety_state LEVEL_ESTOP still active"};
      }
      (void)transition_to(SystemMode::kIdle, "operator reset", now);
      return {true, mode_ != before, mode_, "reset accepted; transitioned to IDLE"};
    }

    default:
      return {false, mode_ != before, mode_, "unknown mode request"};
  }
}

}  // namespace kargo_safety
