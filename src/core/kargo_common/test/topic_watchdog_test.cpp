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

// TopicWatchdog core with a fake clock: no ROS, no sleeping, fully deterministic.

#include "kargo_common/topic_watchdog.hpp"

#include <gtest/gtest.h>

#include <chrono>
#include <limits>
#include <string>

namespace {

using kargo_common::Nanoseconds;
using kargo_common::TopicWatchdog;
using kargo_common::WatchdogConfig;
using kargo_common::WatchdogState;
using namespace std::chrono_literals;

// F-01 style values: 0.5 s silence times out, 2 s of gap-free data recovers.
TopicWatchdog make_watchdog(Nanoseconds timeout = 500ms, Nanoseconds recovery = 2s) {
  auto watchdog = TopicWatchdog::create(WatchdogConfig{timeout, recovery});
  EXPECT_TRUE(watchdog.has_value());
  return *watchdog;
}

// Messages every `period` in [from, to], calling update() after each one like a real owner.
void feed(TopicWatchdog& watchdog, Nanoseconds from, Nanoseconds to, Nanoseconds period) {
  for (Nanoseconds t = from; t <= to; t += period) {
    watchdog.on_message(t);
    watchdog.update(t);
  }
}

TEST(TopicWatchdogConfig, RejectsInvalidValues) {
  std::string error;
  EXPECT_FALSE(TopicWatchdog::create(WatchdogConfig{0ms, 0ms}, &error));
  EXPECT_NE(error.find("timeout"), std::string::npos);
  EXPECT_FALSE(TopicWatchdog::create(WatchdogConfig{-1ms, 0ms}));
  EXPECT_FALSE(TopicWatchdog::create(WatchdogConfig{500ms, -1ms}, &error));
  EXPECT_NE(error.find("recovery"), std::string::npos);
  EXPECT_TRUE(TopicWatchdog::create(WatchdogConfig{1ns, 0ms}));
}

TEST(TopicWatchdogConfig, FromSecondsRejectsNonFiniteAndNonPositive) {
  const double nan = std::numeric_limits<double>::quiet_NaN();
  const double inf = std::numeric_limits<double>::infinity();
  EXPECT_FALSE(TopicWatchdog::from_seconds(nan, 2.0));
  EXPECT_FALSE(TopicWatchdog::from_seconds(0.5, nan));
  EXPECT_FALSE(TopicWatchdog::from_seconds(inf, 2.0));
  EXPECT_FALSE(TopicWatchdog::from_seconds(0.0, 2.0));
  EXPECT_FALSE(TopicWatchdog::from_seconds(-0.5, 2.0));
  auto watchdog = TopicWatchdog::from_seconds(0.5, 2.0);
  ASSERT_TRUE(watchdog);
  EXPECT_EQ(watchdog->config().timeout, 500ms);
  EXPECT_EQ(watchdog->config().recovery, 2s);
}

TEST(TopicWatchdog, IsUnhealthyBeforeTheFirstMessage) {
  auto watchdog = make_watchdog();
  for (Nanoseconds t = 0s; t <= 10s; t += 1s) {
    EXPECT_EQ(watchdog.update(t), WatchdogState::kWaitingFirst);
    EXPECT_FALSE(watchdog.healthy(t));
  }
  EXPECT_FALSE(watchdog.age(10s).has_value());
  EXPECT_EQ(watchdog.timeout_count(), 0u);  // never having data is not a timeout
}

TEST(TopicWatchdog, FirstDataNeedsTheFullRecoveryWindow) {
  auto watchdog = make_watchdog();
  feed(watchdog, 1s, 2900ms, 100ms);
  EXPECT_EQ(watchdog.state(), WatchdogState::kRecovering);
  EXPECT_FALSE(watchdog.healthy(2900ms));
  feed(watchdog, 3s, 3s, 100ms);  // data from 1 s to 3 s spans exactly the 2 s window
  EXPECT_EQ(watchdog.state(), WatchdogState::kOk);
  EXPECT_TRUE(watchdog.healthy(3s));
}

TEST(TopicWatchdog, RecoveryCountsDataNotTrailingSilence) {
  auto watchdog = make_watchdog();
  for (Nanoseconds t = 0ms; t <= 1500ms; t += 500ms) {
    watchdog.on_message(t);  // gaps equal to the timeout: still one streak
  }
  // 2.0 s is 2 s after the first message, but the data only spans 1.5 s.
  EXPECT_EQ(watchdog.update(2s), WatchdogState::kRecovering);
  EXPECT_FALSE(watchdog.healthy(2s));
  watchdog.on_message(2s);
  EXPECT_EQ(watchdog.state(), WatchdogState::kOk);
  EXPECT_EQ(watchdog.timeout_count(), 0u);
}

TEST(TopicWatchdog, ZeroRecoveryIsOkOnTheFirstMessage) {
  auto watchdog = make_watchdog(500ms, 0ms);
  watchdog.on_message(1s);
  EXPECT_EQ(watchdog.state(), WatchdogState::kOk);
  EXPECT_TRUE(watchdog.healthy(1s));
}

TEST(TopicWatchdog, HealthyChecksFreshnessEvenWithoutUpdate) {
  auto watchdog = make_watchdog(500ms, 0ms);
  for (Nanoseconds t = 0ms; t <= 2s; t += 100ms) {
    watchdog.on_message(t);  // the owner never calls update()
  }
  EXPECT_TRUE(watchdog.healthy(2s));
  EXPECT_TRUE(watchdog.healthy(2500ms));  // gap equal to the timeout
  EXPECT_FALSE(watchdog.healthy(2500ms + 1ns));
  EXPECT_FALSE(watchdog.healthy(10s));
  EXPECT_EQ(watchdog.state(), WatchdogState::kOk);  // stale cached state, not a decision
}

TEST(TopicWatchdog, GapEqualToTimeoutIsStillOkLongerTimesOut) {
  auto watchdog = make_watchdog(500ms, 0ms);
  watchdog.on_message(1s);
  EXPECT_EQ(watchdog.update(1500ms), WatchdogState::kOk);
  EXPECT_EQ(watchdog.update(1500ms + 1ns), WatchdogState::kTimedOut);
  EXPECT_FALSE(watchdog.healthy(1500ms + 1ns));
  EXPECT_EQ(watchdog.timeout_count(), 1u);
}

TEST(TopicWatchdog, EqualTimestampsDoNotResetOrCount) {
  auto watchdog = make_watchdog(500ms, 0ms);
  watchdog.on_message(1s);
  watchdog.on_message(1s);
  watchdog.update(1s);
  watchdog.on_message(1s);
  EXPECT_EQ(watchdog.state(), WatchdogState::kOk);
  EXPECT_EQ(watchdog.timeout_count(), 0u);
}

TEST(TopicWatchdog, TimeoutIsCountedOnceWhileSilent) {
  auto watchdog = make_watchdog(500ms, 0ms);
  watchdog.on_message(1s);
  for (Nanoseconds t = 2s; t <= 5s; t += 100ms) {
    EXPECT_EQ(watchdog.update(t), WatchdogState::kTimedOut);
  }
  EXPECT_EQ(watchdog.timeout_count(), 1u);
}

TEST(TopicWatchdog, RecoversOnlyAfterGapFreeData) {
  auto watchdog = make_watchdog();
  feed(watchdog, 0s, 2s, 100ms);
  ASSERT_TRUE(watchdog.healthy(2s));
  EXPECT_EQ(watchdog.update(3s), WatchdogState::kTimedOut);

  feed(watchdog, 4s, 5s, 100ms);  // 1 s of data: not enough
  EXPECT_EQ(watchdog.state(), WatchdogState::kRecovering);
  EXPECT_EQ(watchdog.update(5600ms), WatchdogState::kTimedOut);  // gap > timeout breaks it

  feed(watchdog, 6s, 7900ms, 100ms);  // window restarted at 6 s
  EXPECT_EQ(watchdog.state(), WatchdogState::kRecovering);
  feed(watchdog, 8s, 8s, 100ms);
  EXPECT_EQ(watchdog.state(), WatchdogState::kOk);
  EXPECT_EQ(watchdog.timeout_count(), 2u);
}

TEST(TopicWatchdog, StreamSlowerThanTimeoutNeverRecovers) {
  auto watchdog = make_watchdog();
  int gaps = 0;
  for (Nanoseconds t = 0ms; t <= 6s; t += 600ms) {
    watchdog.on_message(t);
    EXPECT_FALSE(watchdog.healthy(t));
    gaps += (t > 0ms) ? 1 : 0;
  }
  EXPECT_EQ(watchdog.state(), WatchdogState::kRecovering);
  EXPECT_EQ(watchdog.timeout_count(), static_cast<std::uint32_t>(gaps));
}

TEST(TopicWatchdog, GapNoticedOnlyByOnMessageStillCountsAndRestartsRecovery) {
  auto watchdog = make_watchdog();
  feed(watchdog, 0s, 2s, 100ms);
  ASSERT_TRUE(watchdog.healthy(2s));
  watchdog.on_message(3s);  // the owner never called update() during the 1 s gap
  EXPECT_EQ(watchdog.state(), WatchdogState::kRecovering);
  EXPECT_EQ(watchdog.timeout_count(), 1u);
}

TEST(TopicWatchdog, ClockJumpingBackResetsToWaitingFirst) {
  auto watchdog = make_watchdog(500ms, 0ms);
  feed(watchdog, 10s, 11s, 100ms);
  ASSERT_TRUE(watchdog.healthy(11s));
  EXPECT_FALSE(watchdog.healthy(2s));                            // time before the last message
  EXPECT_EQ(watchdog.update(2s), WatchdogState::kWaitingFirst);  // e.g. sim or bag restarted
  watchdog.on_message(2100ms);
  EXPECT_EQ(watchdog.state(), WatchdogState::kOk);  // a fresh stream after the reset
}

TEST(TopicWatchdog, ClockJumpingBackWhileTimedOutOrRecoveringKeepsTheCounter) {
  auto watchdog = make_watchdog();
  feed(watchdog, 10s, 12s, 100ms);
  EXPECT_EQ(watchdog.update(13s), WatchdogState::kTimedOut);
  EXPECT_EQ(watchdog.update(5s), WatchdogState::kWaitingFirst);
  EXPECT_EQ(watchdog.timeout_count(), 1u);

  feed(watchdog, 6s, 7s, 100ms);
  ASSERT_EQ(watchdog.state(), WatchdogState::kRecovering);
  watchdog.on_message(1s);  // message from the past: new streak at 1 s
  EXPECT_EQ(watchdog.state(), WatchdogState::kRecovering);
  EXPECT_FALSE(watchdog.healthy(1s));
  EXPECT_EQ(watchdog.timeout_count(), 1u);
}

TEST(TopicWatchdog, NegativeTimesResetAndAreIgnored) {
  auto watchdog = make_watchdog(500ms, 0ms);
  watchdog.on_message(-1s);
  EXPECT_EQ(watchdog.state(), WatchdogState::kWaitingFirst);
  EXPECT_FALSE(watchdog.age(0s).has_value());

  watchdog.on_message(1s);
  ASSERT_TRUE(watchdog.healthy(1s));
  EXPECT_EQ(watchdog.update(-5s), WatchdogState::kWaitingFirst);
  EXPECT_FALSE(watchdog.healthy(-5s));
  EXPECT_FALSE(watchdog.healthy(1s));  // the stream was forgotten
}

TEST(TopicWatchdog, LargeTimesDoNotOverflow) {
  auto watchdog = make_watchdog(500ms, 0ms);
  const Nanoseconds big = Nanoseconds::max() - 1s;
  watchdog.on_message(0s);
  EXPECT_EQ(watchdog.update(big), WatchdogState::kTimedOut);  // max - 1 s minus 0: no overflow
  watchdog.on_message(big);
  EXPECT_TRUE(watchdog.healthy(big + 500ms));
  EXPECT_FALSE(watchdog.healthy(Nanoseconds::max()));
}

TEST(TopicWatchdog, AgeAndResetKeepTheTimeoutCounter) {
  auto watchdog = make_watchdog(500ms, 0ms);
  watchdog.on_message(1s);
  ASSERT_TRUE(watchdog.age(1250ms).has_value());
  EXPECT_EQ(*watchdog.age(1250ms), 250ms);
  EXPECT_FALSE(watchdog.age(500ms).has_value());  // time before the last message
  watchdog.update(2s);
  ASSERT_EQ(watchdog.timeout_count(), 1u);
  watchdog.reset();
  EXPECT_EQ(watchdog.state(), WatchdogState::kWaitingFirst);
  EXPECT_FALSE(watchdog.age(3s).has_value());
  EXPECT_EQ(watchdog.timeout_count(), 1u);
}

TEST(TopicWatchdog, StateNamesForDiagnostics) {
  EXPECT_STREQ(kargo_common::to_string(WatchdogState::kWaitingFirst), "waiting_first");
  EXPECT_STREQ(kargo_common::to_string(WatchdogState::kRecovering), "recovering");
  EXPECT_STREQ(kargo_common::to_string(WatchdogState::kOk), "ok");
  EXPECT_STREQ(kargo_common::to_string(WatchdogState::kTimedOut), "timed_out");
}

}  // namespace
