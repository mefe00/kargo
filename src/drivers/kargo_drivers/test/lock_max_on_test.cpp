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

#include "mock_lock.hpp"
using namespace std::chrono_literals;
using kargo_drivers::MockLock;
TEST(Lock, PulseStopsAndRepeatedRequestsCannotExtend) {
  MockLock lock(500ms, 2000ms);
  EXPECT_FALSE(lock.active());
  EXPECT_TRUE(lock.start(0ms));
  EXPECT_FALSE(lock.start(499ms));
  lock.tick(500ms);
  EXPECT_FALSE(lock.active());
  EXPECT_FALSE(lock.fault());
}
TEST(Lock, MissedPulseTripsLatchedCutoff) {
  MockLock lock(500ms, 2000ms);
  ASSERT_TRUE(lock.start(10ms));
  lock.tick(2010ms);
  EXPECT_FALSE(lock.active());
  EXPECT_TRUE(lock.fault());
  EXPECT_FALSE(lock.start(2020ms));
}
TEST(Lock, InvalidTimesFailClosed) {
  EXPECT_THROW(MockLock(0ms, 20ms), std::invalid_argument);
  EXPECT_THROW(MockLock(30ms, 20ms), std::invalid_argument);
  MockLock lock(10ms, 30ms);
  ASSERT_TRUE(lock.start(20ms));
  lock.tick(19ms);
  EXPECT_FALSE(lock.active());
  EXPECT_TRUE(lock.fault());
}
