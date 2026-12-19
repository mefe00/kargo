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

#include "kargo_drivers/keypad_debounce.hpp"

#include <gtest/gtest.h>

using namespace std::chrono_literals;
using kargo_drivers::Edge;
using kargo_drivers::KeypadDebounce;

TEST(Keypad, AllPositionsWithBounceAndHold) {
  KeypadDebounce keys(30ms);
  for (int i = 0; i < 50; ++i) {
    const auto mask = static_cast<std::uint16_t>(1U << (i % 16));
    const auto t = i * 200ms;
    EXPECT_EQ(keys.sample(0, t).edge, Edge::None);
    EXPECT_EQ(keys.sample(0, t + 30ms).edge, Edge::None);
    EXPECT_EQ(keys.sample(mask, t + 40ms).edge, Edge::None);
    EXPECT_EQ(keys.sample(0, t + 50ms).edge, Edge::None);
    EXPECT_EQ(keys.sample(mask, t + 60ms).edge, Edge::None);
    EXPECT_EQ(keys.sample(mask, t + 89ms).edge, Edge::None);
    const auto press = keys.sample(mask, t + 90ms);
    EXPECT_EQ(press.edge, Edge::Pressed);
    EXPECT_EQ(press.mask, mask);
    EXPECT_EQ(keys.sample(mask, t + 120ms).edge, Edge::None);
    EXPECT_EQ(keys.sample(0, t + 130ms).edge, Edge::None);
    EXPECT_EQ(keys.sample(mask, t + 140ms).edge, Edge::None);
    EXPECT_EQ(keys.sample(0, t + 150ms).edge, Edge::None);
    const auto release = keys.sample(0, t + 180ms);
    EXPECT_EQ(release.edge, Edge::Released);
    EXPECT_EQ(release.mask, mask);
  }
}
TEST(Keypad, RejectHeldAtStartupChordsAndClockRollback) {
  EXPECT_THROW(KeypadDebounce(0ms), std::invalid_argument);
  KeypadDebounce keys(30ms);
  EXPECT_EQ(keys.sample(1, 0ms).edge, Edge::None);
  EXPECT_EQ(keys.sample(1, 40ms).edge, Edge::None);
  keys.sample(0, 50ms);
  keys.sample(0, 80ms);
  keys.sample(3, 90ms);
  keys.sample(1, 100ms);
  EXPECT_EQ(keys.sample(1, 140ms).edge, Edge::None);
  keys.sample(0, 150ms);
  keys.sample(0, 180ms);
  keys.sample(2, 190ms);
  EXPECT_EQ(keys.sample(2, 100ms).edge, Edge::None);
  EXPECT_EQ(keys.sample(2, 200ms).edge, Edge::None);
}

TEST(Keypad, ChordRequiresStableEmptyScanBeforeRearming) {
  KeypadDebounce keys(30ms);
  keys.sample(0, 0ms);
  keys.sample(0, 30ms);
  keys.sample(3, 40ms);
  keys.sample(0, 100ms);
  keys.sample(1, 110ms);
  EXPECT_EQ(keys.sample(1, 150ms).edge, Edge::None);
  keys.sample(0, 160ms);
  keys.sample(0, 190ms);
  keys.sample(1, 200ms);
  EXPECT_EQ(keys.sample(1, 230ms).edge, Edge::Pressed);
}
