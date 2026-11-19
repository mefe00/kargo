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

#include "kargo_common/units.hpp"

#include <gtest/gtest.h>

#include <chrono>
#include <limits>
#include <numbers>

namespace {

using namespace kargo_common::units;
using namespace std::chrono_literals;

// The conversions are constexpr, so they work in compile-time limits. Floating-point results are
// compared with a tolerance, never with ==.
static_assert(rpm_to_rad_per_s(60.0) > 6.2831 && rpm_to_rad_per_s(60.0) < 6.2832);
static_assert(deg_to_rad(180.0) > 3.14159 && deg_to_rad(180.0) < 3.14160);

TEST(Units, RpmAndRadPerSecond) {
  EXPECT_DOUBLE_EQ(rpm_to_rad_per_s(60.0), 2.0 * std::numbers::pi);  // 1 rev/s
  EXPECT_DOUBLE_EQ(rpm_to_rad_per_s(-30.0), -std::numbers::pi);
  EXPECT_DOUBLE_EQ(rad_per_s_to_rpm(std::numbers::pi), 30.0);
  for (const double rpm : {0.0, 1.0, 123.4, -987.6, 1000.0}) {
    EXPECT_NEAR(rad_per_s_to_rpm(rpm_to_rad_per_s(rpm)), rpm, 1e-9);
  }
}

TEST(Units, DegreesAndRadians) {
  EXPECT_DOUBLE_EQ(deg_to_rad(90.0), std::numbers::pi / 2.0);
  EXPECT_DOUBLE_EQ(rad_to_deg(std::numbers::pi), 180.0);
  EXPECT_NEAR(rad_to_deg(deg_to_rad(25.0)), 25.0, 1e-12);  // e.g. tilt_estop_deg
}

TEST(Units, SecondsToDuration) {
  EXPECT_EQ(seconds_to_duration(0.5), 500ms);
  EXPECT_EQ(seconds_to_duration(0.25), 250ms);
  EXPECT_EQ(seconds_to_duration(1e-9), 1ns);
  EXPECT_EQ(seconds_to_duration(0.0), 0ns);
  EXPECT_EQ(seconds_to_duration(-0.25), -250ms);  // sign kept; range checks are the caller's job
}

TEST(Units, SecondsToDurationRejectsNonFiniteAndOverflow) {
  EXPECT_FALSE(seconds_to_duration(std::numeric_limits<double>::quiet_NaN()));
  EXPECT_FALSE(seconds_to_duration(std::numeric_limits<double>::infinity()));
  EXPECT_FALSE(seconds_to_duration(-std::numeric_limits<double>::infinity()));
  EXPECT_FALSE(seconds_to_duration(1e10));  // 1e19 ns does not fit in int64
  EXPECT_TRUE(seconds_to_duration(9e9));    // 9e18 ns still fits
}

}  // namespace
