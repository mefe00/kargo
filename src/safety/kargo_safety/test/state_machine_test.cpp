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

#include <gtest/gtest.h>

#include <chrono>
#include <cstdint>

#include "kargo_safety/system_state_machine.hpp"

namespace kargo_safety {
namespace {

using namespace std::chrono_literals;

constexpr std::uint8_t kOk = static_cast<std::uint8_t>(SafetyLevel::kOk);
constexpr std::uint8_t kSlow = static_cast<std::uint8_t>(SafetyLevel::kSlow);
constexpr std::uint8_t kStop = static_cast<std::uint8_t>(SafetyLevel::kStop);
constexpr std::uint8_t kSafetyEstop = static_cast<std::uint8_t>(SafetyLevel::kEstop);

constexpr std::uint8_t kReqIdle = static_cast<std::uint8_t>(ModeRequest::kIdle);
constexpr std::uint8_t kReqManual = static_cast<std::uint8_t>(ModeRequest::kManual);
constexpr std::uint8_t kReqAuto = static_cast<std::uint8_t>(ModeRequest::kAutonomous);
constexpr std::uint8_t kReqReset = static_cast<std::uint8_t>(ModeRequest::kReset);

TEST(SystemStateMachineTest, StartsInBootRejectsRequestsUntilBootComplete) {
  SystemStateMachine fsm;
  EXPECT_EQ(fsm.mode(), SystemMode::kBoot);

  const RawSafetyCauses clean{};
  for (std::uint8_t req : {kReqIdle, kReqManual, kReqAuto, kReqReset}) {
    const auto r = fsm.handle_request(req, "operator", clean, kOk, 1s);
    EXPECT_FALSE(r.accepted);
    EXPECT_EQ(fsm.mode(), SystemMode::kBoot);
  }

  const auto boot = fsm.mark_boot_complete(clean, kOk, 2s);
  EXPECT_TRUE(boot.accepted);
  EXPECT_TRUE(boot.changed);
  EXPECT_EQ(fsm.mode(), SystemMode::kIdle);
  EXPECT_EQ(fsm.previous_mode(), SystemMode::kBoot);
}

TEST(SystemStateMachineTest, NormalOperatingTransitionsAndDegradedPolicyS4) {
  SystemStateMachine fsm;
  RawSafetyCauses causes{};
  ASSERT_TRUE(fsm.mark_boot_complete(causes, kOk, 1s).accepted);

  // IDLE -> MANUAL -> AUTONOMOUS -> DEGRADED -> AUTONOMOUS -> IDLE
  EXPECT_TRUE(fsm.handle_request(kReqManual, "operator", causes, kOk, 2s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kManual);

  // ADR-0012 S4: non-critical fault (LEVEL_SLOW) keeps MANUAL in MANUAL.
  EXPECT_FALSE(fsm.update_causes(causes, kSlow, 3s));
  EXPECT_EQ(fsm.mode(), SystemMode::kManual);

  // Cannot enter AUTONOMOUS while safety level is not OK.
  EXPECT_FALSE(fsm.handle_request(kReqAuto, "operator", causes, kSlow, 4s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kManual);

  // Once OK, MANUAL -> AUTONOMOUS succeeds.
  EXPECT_TRUE(fsm.handle_request(kReqAuto, "operator", causes, kOk, 5s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kAutonomous);

  // Non-critical fault during AUTONOMOUS -> DEGRADED, recovers when OK.
  EXPECT_TRUE(fsm.update_causes(causes, kSlow, 6s));
  EXPECT_EQ(fsm.mode(), SystemMode::kDegraded);
  EXPECT_TRUE(fsm.update_causes(causes, kOk, 7s));
  EXPECT_EQ(fsm.mode(), SystemMode::kAutonomous);

  // AUTONOMOUS -> IDLE.
  EXPECT_TRUE(fsm.handle_request(kReqIdle, "operator", causes, kOk, 8s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kIdle);
}

TEST(SystemStateMachineTest, EstopIsLatchedAndResetChecksRawCausesAndRequesterS3) {
  SystemStateMachine fsm;
  RawSafetyCauses causes{};
  ASSERT_TRUE(fsm.mark_boot_complete(causes, kOk, 1s).accepted);
  ASSERT_TRUE(fsm.handle_request(kReqAuto, "operator", causes, kOk, 2s).accepted);

  // Hardware E-stop triggers latched ESTOP.
  causes.estop_hw = true;
  EXPECT_TRUE(fsm.update_causes(causes, kSafetyEstop, 3s));
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);

  // Even when SafetyState returns to OK while estop_hw is still pressed, stays ESTOP & reset fails.
  EXPECT_FALSE(fsm.update_causes(causes, kOk, 4s));
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);
  EXPECT_FALSE(fsm.handle_request(kReqReset, "operator", causes, kOk, 5s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);

  // Direct transition to IDLE/MANUAL/AUTONOMOUS from ESTOP is always rejected.
  causes.estop_hw = false;
  EXPECT_FALSE(fsm.update_causes(causes, kOk, 6s));  // Still latched!
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);
  for (std::uint8_t req : {kReqIdle, kReqManual, kReqAuto}) {
    EXPECT_FALSE(fsm.handle_request(req, "operator", causes, kOk, 7s).accepted);
    EXPECT_EQ(fsm.mode(), SystemMode::kEstop);
  }

  // kargo_mission and empty requester are rejected for REQUEST_RESET (S3).
  EXPECT_FALSE(fsm.handle_request(kReqReset, "kargo_mission", causes, kOk, 8s).accepted);
  EXPECT_FALSE(fsm.handle_request(kReqReset, "kargo_mission/fsm", causes, kOk, 9s).accepted);
  EXPECT_FALSE(fsm.handle_request(kReqReset, "", causes, kOk, 10s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);

  // Operator RESET succeeds once raw causes are gone (even if SafetyState is STOP) -> IDLE.
  const auto reset = fsm.handle_request(kReqReset, "foxglove", causes, kStop, 11s);
  EXPECT_TRUE(reset.accepted);
  EXPECT_TRUE(reset.changed);
  EXPECT_EQ(fsm.mode(), SystemMode::kIdle);
  EXPECT_EQ(fsm.previous_mode(), SystemMode::kEstop);
}

TEST(SystemStateMachineTest, FaultLatchAndInvalidRequestsSweep) {
  SystemStateMachine fsm;
  RawSafetyCauses causes{};
  ASSERT_TRUE(fsm.mark_boot_complete(causes, kOk, 1s).accepted);

  causes.critical_fault = true;
  EXPECT_TRUE(fsm.update_causes(causes, kStop, 2s));
  EXPECT_EQ(fsm.mode(), SystemMode::kFault);

  // Reset blocked while critical_fault active, succeeds once cleared.
  EXPECT_FALSE(fsm.handle_request(kReqReset, "cli", causes, kOk, 3s).accepted);
  causes.critical_fault = false;
  EXPECT_FALSE(fsm.update_causes(causes, kOk, 4s));  // Latched in FAULT.
  EXPECT_TRUE(fsm.handle_request(kReqReset, "cli", causes, kOk, 5s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kIdle);

  // Unknown request values (0 and 5..255) are always rejected.
  for (int req = 0; req <= 255; ++req) {
    if (req >= 1 && req <= 4) {
      continue;
    }
    const auto r = fsm.handle_request(static_cast<std::uint8_t>(req), "cli", causes, kOk, 6s);
    EXPECT_FALSE(r.accepted) << "req=" << req;
  }
}

TEST(SystemStateMachineTest, ActiveSafetyEstopTiltAndDegradedTransitions) {
  // Boot while estop_hw is pressed -> ESTOP (changed=true), NOT IDLE.
  SystemStateMachine boot_fsm;
  RawSafetyCauses estop_boot{};
  estop_boot.estop_hw = true;
  const auto boot_res = boot_fsm.mark_boot_complete(estop_boot, kOk, 1s);
  EXPECT_FALSE(boot_res.accepted);
  EXPECT_TRUE(boot_res.changed);
  EXPECT_EQ(boot_fsm.mode(), SystemMode::kEstop);

  // Active SafetyLevel::kEstop blocks REQUEST_RESET even when estop_hw is false (KRITIK-1).
  SystemStateMachine fsm;
  RawSafetyCauses causes{};
  ASSERT_TRUE(fsm.mark_boot_complete(causes, kOk, 1s).accepted);
  EXPECT_TRUE(fsm.update_causes(causes, kSafetyEstop, 2s));
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);
  EXPECT_FALSE(fsm.handle_request(kReqReset, "operator", causes, kSafetyEstop, 3s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);
  // Once SafetyLevel clears to OK, operator reset succeeds.
  EXPECT_TRUE(fsm.handle_request(kReqReset, "operator", causes, kOk, 4s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kIdle);

  // Tilt ESTOP blocks reset until tilt clears; critical_fault does not downgrade ESTOP to FAULT.
  causes.tilt_estop = true;
  EXPECT_TRUE(fsm.update_causes(causes, kOk, 5s));
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);
  causes.critical_fault = true;
  EXPECT_FALSE(fsm.update_causes(causes, kOk, 6s));
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);
  EXPECT_FALSE(fsm.handle_request(kReqReset, "operator", causes, kOk, 7s).accepted);
  causes.tilt_estop = false;
  causes.critical_fault = false;
  EXPECT_TRUE(fsm.handle_request(kReqReset, "operator", causes, kOk, 8s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kIdle);

  // FAULT escalates to ESTOP.
  causes.critical_fault = true;
  EXPECT_TRUE(fsm.update_causes(causes, kOk, 9s));
  EXPECT_EQ(fsm.mode(), SystemMode::kFault);
  causes.estop_hw = true;
  EXPECT_TRUE(fsm.update_causes(causes, kSafetyEstop, 10s));
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);
  // force_safe_stop never clears ESTOP latch.
  EXPECT_FALSE(fsm.force_safe_stop("deactivated", 11s));
  EXPECT_EQ(fsm.mode(), SystemMode::kEstop);

  causes.estop_hw = false;
  causes.critical_fault = false;
  ASSERT_TRUE(fsm.handle_request(kReqReset, "operator", causes, kOk, 12s).accepted);

  // REQUEST_RESET rejected in IDLE, MANUAL, AUTONOMOUS, DEGRADED.
  EXPECT_FALSE(fsm.handle_request(kReqReset, "operator", causes, kOk, 13s).accepted);
  ASSERT_TRUE(fsm.handle_request(kReqAuto, "operator", causes, kOk, 14s).accepted);
  EXPECT_FALSE(fsm.handle_request(kReqReset, "operator", causes, kOk, 15s).accepted);
  ASSERT_TRUE(fsm.update_causes(causes, kSlow, 16s));
  EXPECT_EQ(fsm.mode(), SystemMode::kDegraded);
  EXPECT_FALSE(fsm.handle_request(kReqAuto, "operator", causes, kSlow, 17s).accepted);
  EXPECT_FALSE(fsm.handle_request(kReqReset, "operator", causes, kSlow, 18s).accepted);
  EXPECT_TRUE(fsm.handle_request(kReqManual, "operator", causes, kSlow, 19s).accepted);
  EXPECT_EQ(fsm.mode(), SystemMode::kManual);
  EXPECT_TRUE(fsm.force_safe_stop("deactivated", 20s));
  EXPECT_EQ(fsm.mode(), SystemMode::kIdle);
}

}  // namespace
}  // namespace kargo_safety
