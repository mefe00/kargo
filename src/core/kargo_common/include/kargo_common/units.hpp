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

// Unit conversions used at the boundaries (docs/07 §4, src/platform/CLAUDE.md): ROS is always SI
// (rad/s, m, s); device units such as rpm appear only in codecs. No ROS dependency.

#include <chrono>
#include <cmath>
#include <cstdint>
#include <limits>
#include <numbers>
#include <optional>

namespace kargo_common::units {

inline constexpr double kRadPerRev = 2.0 * std::numbers::pi;
inline constexpr double kSecondsPerMinute = 60.0;
inline constexpr double kDegPerRad = 180.0 / std::numbers::pi;

constexpr double rpm_to_rad_per_s(double rpm) noexcept {
  return rpm * kRadPerRev / kSecondsPerMinute;
}

constexpr double rad_per_s_to_rpm(double rad_per_s) noexcept {
  return rad_per_s * kSecondsPerMinute / kRadPerRev;
}

constexpr double deg_to_rad(double deg) noexcept {
  return deg / kDegPerRad;
}

constexpr double rad_to_deg(double rad) noexcept {
  return rad * kDegPerRad;
}

// Seconds as a double (e.g. a profile value like `timeout_s`) to a chrono duration, rounded to
// the nearest nanosecond. NaN, infinity or a value outside the int64 nanosecond range yields
// std::nullopt; the sign is kept, so range checks stay with the caller (param_validation.hpp).
inline std::optional<std::chrono::nanoseconds> seconds_to_duration(double seconds) noexcept {
  if (!std::isfinite(seconds)) {
    return std::nullopt;
  }
  const double ns = seconds * 1e9;
  // 2^63 is exactly representable as a double; values at or beyond it do not fit in int64.
  constexpr double kLimit = 9223372036854775808.0;
  if (ns >= kLimit || ns < -kLimit) {
    return std::nullopt;
  }
  return std::chrono::nanoseconds(std::llround(ns));
}

}  // namespace kargo_common::units
