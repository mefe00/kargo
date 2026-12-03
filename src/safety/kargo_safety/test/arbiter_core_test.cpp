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

#include <gtest/gtest.h>

#include <chrono>
#include <cmath>
#include <cstdint>
#include <limits>
#include <string>

namespace kargo_safety {
namespace {

using namespace std::chrono_literals;

constexpr double kTol = 1e-6;
constexpr double kInf = std::numeric_limits<double>::infinity();
constexpr double kNan = std::numeric_limits<double>::quiet_NaN();

ArbiterConfig default_config() {
  ArbiterConfig cfg;
  cfg.cmd_timeout_s = 0.25;
  cfg.state_timeout_s = 1.5;
  cfg.speed_limit_floor_mps = 0.15;
  cfg.heartbeat_hz = 50.0;
  cfg.max_linear_mps = 0.6;
  cfg.max_angular_rps = 1.0;
  cfg.max_linear_accel_mps2 = 0.5;
  cfg.max_linear_decel_mps2 = 1.0;
  cfg.max_angular_accel_rps2 = 1.5;
  cfg.teleop_max_linear_mps = 0.4;
  cfg.degraded_max_linear_mps = 0.3;
  cfg.site_max_linear_mps = 0.5;
  return cfg;
}

ArbiterCore make_arbiter(const ArbiterConfig& cfg = default_config()) {
  std::string err;
  auto core = ArbiterCore::create(cfg, &err);
  EXPECT_TRUE(core.has_value()) << err;
  return *core;
}

// Steps forward in 20 ms ticks (50 Hz) until `ticks` have elapsed, refreshing states & commands.
ArbiterOutput run_steady(ArbiterCore& core, SystemMode mode, SafetyLevel level, double safety_limit,
                         CommandSource src, double v_cmd, double w_cmd, Nanoseconds& t,
                         int ticks = 60) {
  ArbiterOutput out{};
  for (int i = 0; i < ticks; ++i) {
    t += 20ms;
    core.on_system_state(static_cast<std::uint8_t>(mode), t, t);
    core.on_safety_state(static_cast<std::uint8_t>(level), safety_limit, t, t);
    if (src != CommandSource::kNone) {
      core.on_command(src, v_cmd, w_cmd, t, t);
    }
    out = core.step(t);
  }
  return out;
}

TEST(ArbiterCoreTest, RejectsInvalidConfigurationFailClosed) {
  EXPECT_FALSE(ArbiterCore::create(ArbiterConfig{}).has_value());

  auto bad_decel = default_config();
  bad_decel.max_linear_decel_mps2 = 0.2;  // softer than accel 0.5
  EXPECT_FALSE(ArbiterCore::create(bad_decel).has_value());

  auto bad_floor = default_config();
  bad_floor.speed_limit_floor_mps = 0.35;  // above degraded 0.3
  EXPECT_FALSE(ArbiterCore::create(bad_floor).has_value());

  auto bad_nan = default_config();
  bad_nan.cmd_timeout_s = kNan;
  EXPECT_FALSE(ArbiterCore::create(bad_nan).has_value());

  auto bad_site = default_config();
  bad_site.site_max_linear_mps = -0.1;
  EXPECT_FALSE(ArbiterCore::create(bad_site).has_value());

  auto sub_ns = default_config();
  sub_ns.cmd_timeout_s = 1e-12;
  EXPECT_TRUE(validate(sub_ns).has_value());
  EXPECT_FALSE(ArbiterCore::create(sub_ns).has_value());
}

TEST(ArbiterCoreTest, DefaultDenyZeroVelocityAndHeartbeatWithoutInputs) {
  auto core = make_arbiter();
  Nanoseconds t = 1s;
  for (std::uint32_t i = 1; i <= 5; ++i) {
    t += 20ms;
    const auto out = core.step(t);
    EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
    EXPECT_DOUBLE_EQ(out.angular_rps, 0.0);
    EXPECT_EQ(out.active_source, CommandSource::kNone);
    EXPECT_EQ(out.heartbeat, i);
  }
}

TEST(ArbiterCoreTest, ManualModeAllowsOnlyTeleopUnderTeleopLimit) {
  auto core = make_arbiter();
  Nanoseconds t = 1s;

  // Mission and nav must be ignored in MANUAL.
  for (int i = 0; i < 30; ++i) {
    t += 20ms;
    core.on_system_state(static_cast<std::uint8_t>(SystemMode::kManual), t, t);
    core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
    core.on_command(CommandSource::kMission, 0.5, 0.5, t, t);
    core.on_command(CommandSource::kNav, 0.5, 0.5, t, t);
    const auto out = core.step(t);
    EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
    EXPECT_EQ(out.active_source, CommandSource::kNone);
  }

  // Teleop passes and is clamped to teleop_max_linear_mps (0.4), angular scaled proportionally.
  const auto out = run_steady(core, SystemMode::kManual, SafetyLevel::kOk, kInf,
                              CommandSource::kTeleop, 0.6, 1.0, t, 80);
  EXPECT_EQ(out.active_source, CommandSource::kTeleop);
  EXPECT_NEAR(out.linear_mps, 0.4, kTol);
  EXPECT_NEAR(out.angular_rps, 1.0 * (0.4 / 0.6), kTol);
}

TEST(ArbiterCoreTest, AutonomousPrioritizesMissionOverNavAndIgnoresTeleop) {
  auto core = make_arbiter();
  Nanoseconds t = 1s;

  // Teleop alone in AUTONOMOUS must NOT move the vehicle.
  auto out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf,
                        CommandSource::kTeleop, 0.4, 0.5, t, 30);
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_EQ(out.active_source, CommandSource::kNone);

  // Nav works (capped to site_max_linear_mps = 0.5).
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   0.4, t, 80);
  EXPECT_EQ(out.active_source, CommandSource::kNav);
  EXPECT_NEAR(out.linear_mps, 0.5, kTol);

  // Mission overrides nav when both are fresh.
  for (int i = 0; i < 60; ++i) {
    t += 20ms;
    core.on_system_state(static_cast<std::uint8_t>(SystemMode::kAutonomous), t, t);
    core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
    core.on_command(CommandSource::kNav, 0.5, 0.0, t, t);
    core.on_command(CommandSource::kMission, 0.2, 0.1, t, t);
    out = core.step(t);
  }
  EXPECT_EQ(out.active_source, CommandSource::kMission);
  EXPECT_NEAR(out.linear_mps, 0.2, kTol);
}

TEST(ArbiterCoreTest, DegradedAllowsMissionOverNavNeverTeleopUnderDegradedCap) {
  auto core = make_arbiter();
  Nanoseconds t = 1s;

  // Teleop MUST NOT move vehicle in DEGRADED (ADR-0012 S4).
  auto out = run_steady(core, SystemMode::kDegraded, SafetyLevel::kOk, kInf, CommandSource::kTeleop,
                        0.3, 0.3, t, 40);
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_EQ(out.active_source, CommandSource::kNone);

  // Nav moves under degraded_max_linear_mps (0.3).
  out = run_steady(core, SystemMode::kDegraded, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   1.0, t, 80);
  EXPECT_EQ(out.active_source, CommandSource::kNav);
  EXPECT_NEAR(out.linear_mps, 0.3, kTol);
  EXPECT_NEAR(out.angular_rps, 1.0 * (0.3 / 0.6), kTol);

  // Mission overrides nav in DEGRADED too.
  for (int i = 0; i < 60; ++i) {
    t += 20ms;
    core.on_system_state(static_cast<std::uint8_t>(SystemMode::kDegraded), t, t);
    core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
    core.on_command(CommandSource::kNav, 0.3, 0.0, t, t);
    core.on_command(CommandSource::kMission, 0.15, 0.0, t, t);
    out = core.step(t);
  }
  EXPECT_EQ(out.active_source, CommandSource::kMission);
  EXPECT_NEAR(out.linear_mps, 0.15, kTol);
}

TEST(ArbiterCoreTest, ExhaustiveModeAndLevelSweepAllowListOnly) {
  // Sweep every uint8 value 0..255 for mode and safety level (T-003 review requirement).
  for (int m = 0; m <= 255; ++m) {
    auto core = make_arbiter();
    Nanoseconds t = 1s;
    const bool mode_allowed = (m == 2 || m == 3 || m == 4);
    const CommandSource src = (m == 2) ? CommandSource::kTeleop : CommandSource::kNav;
    ArbiterOutput out{};
    for (int i = 0; i < 15; ++i) {
      t += 20ms;
      core.on_system_state(static_cast<std::uint8_t>(m), t, t);
      core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
      core.on_command(src, 0.3, 0.2, t, t);
      out = core.step(t);
    }
    if (mode_allowed) {
      EXPECT_GT(out.linear_mps, 0.0) << "mode=" << m;
    } else {
      EXPECT_DOUBLE_EQ(out.linear_mps, 0.0) << "mode=" << m;
      EXPECT_DOUBLE_EQ(out.angular_rps, 0.0) << "mode=" << m;
    }
  }

  for (int lv = 0; lv <= 255; ++lv) {
    auto core = make_arbiter();
    Nanoseconds t = 1s;
    const bool level_allowed = (lv == 1 || lv == 2);
    ArbiterOutput out{};
    for (int i = 0; i < 15; ++i) {
      t += 20ms;
      core.on_system_state(static_cast<std::uint8_t>(SystemMode::kManual), t, t);
      core.on_safety_state(static_cast<std::uint8_t>(lv), 0.3, t, t);
      core.on_command(CommandSource::kTeleop, 0.3, 0.2, t, t);
      out = core.step(t);
    }
    if (level_allowed) {
      EXPECT_GT(out.linear_mps, 0.0) << "level=" << lv;
    } else {
      EXPECT_DOUBLE_EQ(out.linear_mps, 0.0) << "level=" << lv;
      EXPECT_DOUBLE_EQ(out.angular_rps, 0.0) << "level=" << lv;
    }
  }
}

TEST(ArbiterCoreTest, SafetyStateSpeedLimitNanNegativeZeroAndInfInSlowStopVehicle) {
  // N1: default 0.0 stops; NaN or <0 stops; +inf in SLOW stops; +inf in OK allows motion.
  for (const auto& [level, limit, should_move] : std::vector<std::tuple<SafetyLevel, double, bool>>{
           {SafetyLevel::kOk, 0.0, false},
           {SafetyLevel::kOk, -0.2, false},
           {SafetyLevel::kOk, kNan, false},
           {SafetyLevel::kOk, kInf, true},
           {SafetyLevel::kOk, 0.25, true},
           {SafetyLevel::kSlow, kInf, false},
           {SafetyLevel::kSlow, kNan, false},
           {SafetyLevel::kSlow, -0.1, false},
           {SafetyLevel::kSlow, 0.0, false},
           {SafetyLevel::kSlow, 0.25, true},
       }) {
    auto core = make_arbiter();
    Nanoseconds t = 1s;
    const auto out = run_steady(core, SystemMode::kManual, level, limit, CommandSource::kTeleop,
                                0.4, 0.5, t, 30);
    if (should_move) {
      EXPECT_GT(out.linear_mps, 0.0);
    } else {
      EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
      EXPECT_DOUBLE_EQ(out.angular_rps, 0.0);
    }
  }
}

TEST(ArbiterCoreTest, StaleAndFutureCommandOrStateRejectedF04F16F20) {
  auto core = make_arbiter();
  Nanoseconds t = 10s;
  // Spin up to 0.4 m/s in MANUAL.
  auto out = run_steady(core, SystemMode::kManual, SafetyLevel::kOk, kInf, CommandSource::kTeleop,
                        0.4, 0.3, t, 60);
  ASSERT_NEAR(out.linear_mps, 0.4, kTol);

  // Future-stamped command is rejected (F-16).
  t += 20ms;
  core.on_command(CommandSource::kTeleop, 0.4, 0.0, t + 100ms, t);
  EXPECT_EQ(core.counters().rejected_cmd, 1U);

  // Zero-stamped and NaN commands are rejected.
  core.on_command(CommandSource::kTeleop, 0.4, 0.0, Nanoseconds::zero(), t);
  core.on_command(CommandSource::kTeleop, kNan, 0.0, t, t);
  EXPECT_EQ(core.counters().rejected_cmd, 3U);

  // Stop sending commands (F-04): after > 0.25 s, arbiter ramps smoothly to 0.
  for (int i = 0; i < 40; ++i) {
    t += 20ms;
    core.on_system_state(static_cast<std::uint8_t>(SystemMode::kManual), t, t);
    core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
    out = core.step(t);
  }
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_EQ(out.active_source, CommandSource::kNone);

  // Spin up again, then let SystemState go stale > 1.5 s (F-20) and test future state stamp.
  out = run_steady(core, SystemMode::kManual, SafetyLevel::kOk, kInf, CommandSource::kTeleop, 0.4,
                   0.0, t, 60);
  ASSERT_NEAR(out.linear_mps, 0.4, kTol);
  core.on_system_state(static_cast<std::uint8_t>(SystemMode::kManual), t + 500ms, t);
  EXPECT_EQ(core.counters().rejected_state, 1U);

  for (int i = 0; i < 110; ++i) {
    t += 20ms;  // 2.2 s > state_timeout_s (1.5 s)
    core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
    core.on_command(CommandSource::kTeleop, 0.4, 0.0, t, t);
    out = core.step(t);
  }
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_EQ(out.active_source, CommandSource::kNone);
}

TEST(ArbiterCoreTest, SpeedLimitRequestFloorExpiryCancelAndInvalidHandling) {
  auto core = make_arbiter();
  Nanoseconds t = 10s;

  // Invalid requests: empty source, validity <= 0, zero stamp, future stamp -> dropped & counted.
  core.on_speed_limit("", 0.2, t, 1s, t);
  core.on_speed_limit("semantic_speed", 0.2, t, Nanoseconds::zero(), t);
  core.on_speed_limit("semantic_speed", 0.2, t, -100ms, t);
  core.on_speed_limit("semantic_speed", 0.2, Nanoseconds::zero(), 1s, t);
  core.on_speed_limit("semantic_speed", 0.2, t + 100ms, 1s, t);
  EXPECT_EQ(core.counters().rejected_speed_limit, 5U);

  // Valid request at 0.25 m/s caps AUTONOMOUS (site 0.5 -> 0.25).
  core.on_speed_limit("semantic_speed", 0.25, t, 5s, t);
  auto out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav,
                        0.6, 1.0, t, 60);
  EXPECT_NEAR(out.linear_mps, 0.25, kTol);
  EXPECT_NEAR(out.angular_rps, 1.0 * (0.25 / 0.6), kTol);

  // Request below floor (0.0), negative, or NaN clamps to speed_limit_floor_mps (0.15) — NEVER 0!
  core.on_speed_limit("zone_slow", 0.0, t, 5s, t);
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   0.0, t, 40);
  EXPECT_NEAR(out.linear_mps, 0.15, kTol);

  core.on_speed_limit("zone_slow", kNan, t, 5s, t);
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   0.0, t, 20);
  EXPECT_NEAR(out.linear_mps, 0.15, kTol);

  // Early cancel with +inf restores semantic_speed (0.25), then cancelling both restores 0.5.
  core.on_speed_limit("zone_slow", kInf, t, 5s, t);
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   0.0, t, 40);
  EXPECT_NEAR(out.linear_mps, 0.25, kTol);

  core.on_speed_limit("semantic_speed", kInf, t, 5s, t);
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   0.0, t, 60);
  EXPECT_NEAR(out.linear_mps, 0.5, kTol);

  // Overflowing fixed-capacity source table rejects gracefully without allocation.
  const auto before_overflow = core.counters().rejected_speed_limit;
  for (std::size_t i = 0; i < ArbiterCore::kMaxSpeedLimitSources + 2U; ++i) {
    core.on_speed_limit("src_" + std::to_string(i), 0.3, t, 5s, t);
  }
  EXPECT_EQ(core.counters().rejected_speed_limit, before_overflow + 2U);
}

TEST(ArbiterCoreTest, BrakingRampIsSteeperThanAccelerationAndEstopIsImmediateZero) {
  auto core = make_arbiter();
  Nanoseconds t = 1s;

  // Prime first step at 0.
  core.on_system_state(static_cast<std::uint8_t>(SystemMode::kAutonomous), t, t);
  core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
  core.on_command(CommandSource::kNav, 0.5, 0.0, t, t);
  (void)core.step(t);

  // 100 ms acceleration at 0.5 m/s^2 -> +0.05 m/s.
  t += 100ms;
  core.on_system_state(static_cast<std::uint8_t>(SystemMode::kAutonomous), t, t);
  core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
  core.on_command(CommandSource::kNav, 0.5, 0.0, t, t);
  const auto after_accel = core.step(t);
  EXPECT_NEAR(after_accel.linear_mps, 0.05, kTol);

  // Reach 0.4 m/s then command 0.0: 100 ms braking at 1.0 m/s^2 -> -0.10 m/s (2x steeper).
  (void)run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.4,
                   0.0, t, 60);
  t += 100ms;
  core.on_system_state(static_cast<std::uint8_t>(SystemMode::kAutonomous), t, t);
  core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
  core.on_command(CommandSource::kNav, 0.0, 0.0, t, t);
  const auto after_brake = core.step(t);
  EXPECT_NEAR(after_brake.linear_mps, 0.3, kTol);

  // ESTOP forces immediate 0.0 regardless of current velocity.
  t += 20ms;
  core.on_system_state(static_cast<std::uint8_t>(SystemMode::kEstop), t, t);
  core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
  core.on_command(CommandSource::kNav, 0.4, 0.5, t, t);
  const auto after_estop = core.step(t);
  EXPECT_TRUE(after_estop.estop_active);
  EXPECT_DOUBLE_EQ(after_estop.linear_mps, 0.0);
  EXPECT_DOUBLE_EQ(after_estop.angular_rps, 0.0);
}

TEST(ArbiterCoreTest, SafetyStateStaleMissingAndFutureEstopFailClosed) {
  auto core = make_arbiter();
  Nanoseconds t = 10s;

  // SystemState fresh, SafetyState never received -> zero (F-20).
  for (int i = 0; i < 10; ++i) {
    t += 20ms;
    core.on_system_state(static_cast<std::uint8_t>(SystemMode::kManual), t, t);
    core.on_command(CommandSource::kTeleop, 0.3, 0.2, t, t);
    EXPECT_DOUBLE_EQ(core.step(t).linear_mps, 0.0);
  }

  // Spin up with both fresh, then let SafetyState go stale > 1.5 s (F-20).
  auto out = run_steady(core, SystemMode::kManual, SafetyLevel::kOk, kInf, CommandSource::kTeleop,
                        0.4, 0.0, t, 60);
  ASSERT_NEAR(out.linear_mps, 0.4, kTol);

  // Zero-stamped and future-stamped OK SafetyState are rejected.
  core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, Nanoseconds::zero(), t);
  core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t + 100ms, t);
  EXPECT_EQ(core.counters().rejected_state, 2U);

  for (int i = 0; i < 110; ++i) {
    t += 20ms;  // 2.2 s > state_timeout_s (1.5 s)
    core.on_system_state(static_cast<std::uint8_t>(SystemMode::kManual), t, t);
    core.on_command(CommandSource::kTeleop, 0.4, 0.0, t, t);
    out = core.step(t);
  }
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);

  // Spin up again, then inject future-stamped LEVEL_ESTOP -> MUST still stop immediately!
  out = run_steady(core, SystemMode::kManual, SafetyLevel::kOk, kInf, CommandSource::kTeleop, 0.4,
                   0.3, t, 60);
  ASSERT_NEAR(out.linear_mps, 0.4, kTol);
  t += 20ms;
  core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kEstop), 0.0, t + 50ms, t);
  out = core.step(t);
  EXPECT_TRUE(out.estop_active);
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_DOUBLE_EQ(out.angular_rps, 0.0);

  // Also verify SafetyLevel::kEstop (fresh) and future-stamped SystemMode::kEstop stop immediately.
  core.reset();
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.4,
                   0.3, t, 60);
  ASSERT_NEAR(out.linear_mps, 0.4, kTol);
  t += 20ms;
  core.on_system_state(static_cast<std::uint8_t>(SystemMode::kEstop), t + 50ms, t);
  out = core.step(t);
  EXPECT_TRUE(out.estop_active);
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_DOUBLE_EQ(out.angular_rps, 0.0);
}

TEST(ArbiterCoreTest, SpeedLimitExpiryOverflowAndNeverRaisesSafetySlowCap) {
  auto core = make_arbiter();
  Nanoseconds t = 20s;

  // Natural expiry: 1 s validity expires at t + 1s.
  core.on_speed_limit("semantic_speed", 0.2, t, 1s, t);
  auto out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav,
                        0.6, 0.0, t, 30);  // +600 ms: still active
  EXPECT_NEAR(out.linear_mps, 0.2, kTol);

  // Invalid request from same source preserves its existing valid 0.2 m/s request.
  core.on_speed_limit("semantic_speed", 0.5, Nanoseconds::zero(), 5s, t);
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   0.0, t, 10);  // +800 ms total: still 0.2
  EXPECT_NEAR(out.linear_mps, 0.2, kTol);

  // Advance past 1 s expiry -> cap returns to site limit (0.5 m/s).
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   0.0, t, 50);  // +1800 ms total
  EXPECT_NEAR(out.linear_mps, 0.5, kTol);

  // Negative and -inf requests clamp to floor (0.15); already-expired and overflow are rejected.
  const auto before_rej = core.counters().rejected_speed_limit;
  core.on_speed_limit("old", 0.2, t - 2s, 1s, t);  // expires_at <= now
  core.on_speed_limit("ovf", 0.2, t, Nanoseconds(std::numeric_limits<std::int64_t>::max()), t);
  EXPECT_EQ(core.counters().rejected_speed_limit, before_rej + 2U);

  core.on_speed_limit("neg", -std::numeric_limits<double>::infinity(), t, 5s, t);
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav, 0.6,
                   0.0, t, 40);
  EXPECT_NEAR(out.linear_mps, 0.15, kTol);

  // When SafetyState::kSlow caps below floor (0.10 < 0.15), SpeedLimitRequest never raises it.
  out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kSlow, 0.10, CommandSource::kNav,
                   0.6, 0.0, t, 40);
  EXPECT_NEAR(out.linear_mps, 0.10, kTol);
}

TEST(ArbiterCoreTest, ReverseSignFlipAngularRampClockJumpNoSiteAndReset) {
  auto cfg = default_config();
  cfg.site_max_linear_mps = kInf;  // no site cap -> profile max_linear_mps = 0.6
  auto core = make_arbiter(cfg);
  Nanoseconds t = 10s;

  auto out = run_steady(core, SystemMode::kAutonomous, SafetyLevel::kOk, kInf, CommandSource::kNav,
                        0.6, 0.9, t, 80);
  EXPECT_NEAR(out.linear_mps, 0.6, kTol);
  EXPECT_NEAR(out.angular_rps, 0.9, kTol);

  // Reset clears ramp and state: next tick with no inputs must output exact 0.0!
  core.reset();
  t += 20ms;
  out = core.step(t);
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_DOUBLE_EQ(out.angular_rps, 0.0);

  // Reverse motion and sign reversal: +0.08 -> -0.5 in 100 ms brakes to 0.0 (never jumps past 0).
  (void)run_steady(core, SystemMode::kManual, SafetyLevel::kOk, kInf, CommandSource::kTeleop, 0.08,
                   0.0, t, 20);
  t += 100ms;
  core.on_system_state(static_cast<std::uint8_t>(SystemMode::kManual), t, t);
  core.on_safety_state(static_cast<std::uint8_t>(SafetyLevel::kOk), kInf, t, t);
  core.on_command(CommandSource::kTeleop, -0.4, -0.5, t, t);
  out = core.step(t);
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_NEAR(out.angular_rps, -0.15, kTol);  // 1.5 rad/s^2 * 0.1 s

  // Reach reverse -0.3 m/s, then clock jumps backwards -> immediate zero.
  out = run_steady(core, SystemMode::kManual, SafetyLevel::kOk, kInf, CommandSource::kTeleop, -0.3,
                   0.0, t, 50);
  ASSERT_NEAR(out.linear_mps, -0.3, kTol);
  out = core.step(t - 50ms);
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
  EXPECT_DOUBLE_EQ(out.angular_rps, 0.0);

  // Negative now -> zero.
  out = core.step(-10ms);
  EXPECT_DOUBLE_EQ(out.linear_mps, 0.0);
}

}  // namespace
}  // namespace kargo_safety
