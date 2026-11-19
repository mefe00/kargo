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

// Topic watchdog core: decides from message arrival times whether a data stream is healthy.
// Pure C++ with no ROS dependency; time is injected so tests can drive it with a fake clock.
// The ROS wrapper lives in topic_watchdog_ros.hpp.
//
// Semantics (docs/05 failure matrix, F-01/F-02):
//   - kWaitingFirst: nothing received yet (or the clock jumped back): unhealthy.
//   - kRecovering:   data is arriving but does not yet span `recovery` without a gap: unhealthy.
//                    The first data after start-up goes through the same recovery window.
//   - kOk:           healthy.
//   - kTimedOut:     silence longer than `timeout`: unhealthy until a full recovery window.
// "Without a gap" means no two consecutive messages further apart than `timeout`; a gap equal to
// `timeout` is still fine. Recovery is measured on the data itself (first to last message of the
// streak), so silence never counts towards it.
//
// For decisions always ask healthy(now): it checks freshness at `now` even if nobody called
// update(). state() is only the state at the last on_message()/update() call (diagnostics).
// Times must be >= 0 (ROS and steady clocks are); a negative time resets the watchdog and is
// ignored, which also keeps every time difference free of integer overflow.
// The watchdog measures arrival time. Whether a message's header stamp is fresh is a separate
// check done by its consumer (F-16).

#include <chrono>
#include <cstdint>
#include <format>
#include <optional>
#include <string>

#include "kargo_common/units.hpp"

namespace kargo_common {

// Time since an arbitrary epoch (ROS time, steady clock or a test clock); only differences matter.
using Nanoseconds = std::chrono::nanoseconds;

enum class WatchdogState : std::uint8_t {
  kWaitingFirst,
  kRecovering,
  kOk,
  kTimedOut,
};

inline const char* to_string(WatchdogState state) noexcept {
  switch (state) {
    case WatchdogState::kWaitingFirst:
      return "waiting_first";
    case WatchdogState::kRecovering:
      return "recovering";
    case WatchdogState::kOk:
      return "ok";
    case WatchdogState::kTimedOut:
      return "timed_out";
  }
  return "unknown";
}

struct WatchdogConfig {
  Nanoseconds timeout{0};   // longest allowed silence; must be > 0
  Nanoseconds recovery{0};  // span of gap-free data needed before kOk; must be >= 0
};

// Returns an error message for an invalid configuration, std::nullopt when it is valid.
// Upper bounds (e.g. a timeout so long it disables the watchdog) belong to the profile validator.
inline std::optional<std::string> validate(const WatchdogConfig& config) {
  if (config.timeout <= Nanoseconds::zero()) {
    return std::format("watchdog timeout must be > 0 (got {} ns)", config.timeout.count());
  }
  if (config.recovery < Nanoseconds::zero()) {
    return std::format("watchdog recovery must be >= 0 (got {} ns)", config.recovery.count());
  }
  return std::nullopt;
}

class TopicWatchdog {
 public:
  // The only way to build a watchdog: an invalid configuration yields std::nullopt and, if
  // `error` is given, the reason. No exceptions (docs/07 §3).
  static std::optional<TopicWatchdog> create(const WatchdogConfig& config,
                                             std::string* error = nullptr) {
    if (auto problem = validate(config)) {
      if (error != nullptr) {
        *error = *problem;
      }
      return std::nullopt;
    }
    return TopicWatchdog(config);
  }

  // Convenience for parameters given in seconds (e.g. profile `timeout_s`). NaN, infinite or
  // out-of-range values are rejected like any other invalid configuration.
  static std::optional<TopicWatchdog> from_seconds(double timeout_s, double recovery_s,
                                                   std::string* error = nullptr) {
    const auto timeout = units::seconds_to_duration(timeout_s);
    const auto recovery = units::seconds_to_duration(recovery_s);
    if (!timeout || !recovery) {
      if (error != nullptr) {
        *error = std::format("watchdog seconds must be finite (timeout_s={}, recovery_s={})",
                             timeout_s, recovery_s);
      }
      return std::nullopt;
    }
    return create(WatchdogConfig{*timeout, *recovery}, error);
  }

  // Record that a message arrived at `now`.
  void on_message(Nanoseconds now) noexcept {
    if (!accept_time(now)) {
      return;
    }
    if (!last_message_ || now - *last_message_ > config_.timeout) {
      if (state_ == WatchdogState::kOk || state_ == WatchdogState::kRecovering) {
        ++timeout_count_;  // the silence ended before update() noticed it
      }
      streak_start_ = now;  // a new gap-free streak starts with this message
      state_ = WatchdogState::kRecovering;
    }
    last_message_ = now;
    promote_if_recovered();
  }

  // Evaluate the state at `now`; call periodically (e.g. from the owner's timer).
  WatchdogState update(Nanoseconds now) noexcept {
    if (!accept_time(now) || !last_message_) {
      return state_;
    }
    if (now - *last_message_ > config_.timeout) {
      if (state_ != WatchdogState::kTimedOut) {
        ++timeout_count_;
      }
      state_ = WatchdogState::kTimedOut;
      return state_;
    }
    promote_if_recovered();
    return state_;
  }

  // The decision to use: kOk at the last evaluation AND the last message is still fresh at `now`.
  // A silent stream is unhealthy here even if update() was never called.
  bool healthy(Nanoseconds now) const noexcept {
    return state_ == WatchdogState::kOk && last_message_.has_value() && now >= *last_message_ &&
           !clock_jumped_back(now) && now - *last_message_ <= config_.timeout;
  }

  // Forget the stream (state back to kWaitingFirst). The timeout counter is kept for diagnostics.
  void reset() noexcept {
    state_ = WatchdogState::kWaitingFirst;
    last_message_.reset();
    latest_time_.reset();
    streak_start_ = Nanoseconds::zero();
  }

  // State at the last on_message()/update() call; for decisions use healthy(now).
  WatchdogState state() const noexcept { return state_; }
  // Time since the last message; std::nullopt if nothing was received or `now` is before it.
  std::optional<Nanoseconds> age(Nanoseconds now) const noexcept {
    if (!last_message_ || now < *last_message_) {
      return std::nullopt;
    }
    return now - *last_message_;
  }
  // How many times the stream went silent (entries into kTimedOut, or gaps seen by on_message).
  std::uint32_t timeout_count() const noexcept { return timeout_count_; }
  const WatchdogConfig& config() const noexcept { return config_; }

 private:
  explicit TopicWatchdog(const WatchdogConfig& config) noexcept : config_(config) {}

  // Rejects negative times and resets on a clock jump back; false means "ignore this call".
  bool accept_time(Nanoseconds now) noexcept {
    if (now < Nanoseconds::zero()) {
      reset();
      return false;
    }
    if (clock_jumped_back(now)) {
      reset();
    }
    latest_time_ = now;
    return true;
  }

  bool clock_jumped_back(Nanoseconds now) const noexcept {
    return latest_time_.has_value() && now < *latest_time_;
  }

  void promote_if_recovered() noexcept {
    if (state_ == WatchdogState::kRecovering && last_message_ &&
        *last_message_ - streak_start_ >= config_.recovery) {
      state_ = WatchdogState::kOk;
    }
  }

  WatchdogConfig config_;
  WatchdogState state_{WatchdogState::kWaitingFirst};
  std::optional<Nanoseconds> last_message_;
  std::optional<Nanoseconds> latest_time_;  // newest time seen by either call (clock-jump check)
  Nanoseconds streak_start_{0};
  std::uint32_t timeout_count_{0};
};

}  // namespace kargo_common
