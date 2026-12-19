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
#include <bit>
#include <chrono>
#include <cstdint>
#include <stdexcept>

namespace kargo_drivers {
enum class Edge { None, Pressed, Released };
struct KeyTransition {
  Edge edge{Edge::None};
  std::uint16_t mask{};
};

// One bit per matrix position, row-major. Never infer a digit from a chord.
class KeypadDebounce {
  using Ms = std::chrono::milliseconds;

 public:
  explicit KeypadDebounce(Ms delay) : delay_(delay) {
    if (delay <= Ms::zero()) {
      throw std::invalid_argument("Invalid debounce interval");
    }
  }
  KeyTransition sample(std::uint16_t mask, Ms now) noexcept {
    if (now < last_ || now < Ms::zero() || std::popcount(mask) > 1 ||
        (held_ && mask && held_ != mask)) {
      const auto old = held_;
      held_ = candidate_ = 0;
      first_ = true;
      armed_ = false;
      since_ = last_ = now < Ms::zero() ? Ms::zero() : now;
      return old ? KeyTransition{Edge::Released, old} : KeyTransition{};
    }
    last_ = now;
    if (first_ || mask != candidate_) {
      first_ = false;
      candidate_ = mask;
      since_ = now;
      return {};
    }
    if (now - since_ < delay_) {
      return {};
    }
    if (!mask) {
      armed_ = true;
      const auto old = held_;
      held_ = 0;
      return old ? KeyTransition{Edge::Released, old} : KeyTransition{};
    }
    if (!armed_) {
      return {};
    }
    armed_ = false;
    held_ = mask;
    return {Edge::Pressed, mask};
  }

 private:
  Ms delay_, last_{}, since_{};
  std::uint16_t candidate_{}, held_{};
  bool first_{true}, armed_{false};
};
}  // namespace kargo_drivers
