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
#include <chrono>
#include <stdexcept>

namespace kargo_drivers {
// Test-only model. A simulated tick cannot enforce a physical solenoid cutoff.
class MockLock {
  using Ms = std::chrono::milliseconds;

 public:
  MockLock(Ms pulse, Ms maximum) : pulse_(pulse), maximum_(maximum) {
    if (pulse <= Ms::zero() || pulse >= maximum) {
      throw std::invalid_argument("Invalid lock timing");
    }
  }
  bool start(Ms now) noexcept {
    const bool busy = active_;
    tick(now);
    if (busy || fault_) {
      return false;
    }
    active_ = true;
    start_ = now;
    return true;
  }
  void tick(Ms now) noexcept {
    if (now < last_ || (active_ && now - start_ >= maximum_)) {
      fault_ = true;
    }
    if (fault_ || (active_ && now - start_ >= pulse_)) {
      active_ = false;
    }
    last_ = now;
  }
  bool active() const noexcept { return active_; }
  bool fault() const noexcept { return fault_; }

 private:
  Ms pulse_, maximum_, last_{}, start_{};
  bool active_{false}, fault_{false};
};
}  // namespace kargo_drivers
