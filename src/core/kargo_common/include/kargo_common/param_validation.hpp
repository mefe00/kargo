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

// Parameter checks for on_configure(): each returns an error message or std::nullopt, never
// throws (docs/07 §3). NaN and infinity fail every numeric check, so a missing or corrupted value
// can never pass as valid (fail-safe, docs/04 §5). Not for the real-time loop: messages allocate.

#include <cmath>
#include <format>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace kargo_common::params {

using Error = std::optional<std::string>;

inline Error require_finite(std::string_view name, double value) {
  if (!std::isfinite(value)) {
    return std::format("parameter '{}' must be a finite number (got {})", name, value);
  }
  return std::nullopt;
}

inline Error require_positive(std::string_view name, double value) {
  if (!std::isfinite(value) || value <= 0.0) {
    return std::format("parameter '{}' must be > 0 (got {})", name, value);
  }
  return std::nullopt;
}

inline Error require_non_negative(std::string_view name, double value) {
  if (!std::isfinite(value) || value < 0.0) {
    return std::format("parameter '{}' must be >= 0 (got {})", name, value);
  }
  return std::nullopt;
}

// Inclusive range [min, max]. Written as "accept only if inside", so NaN bounds or value fail
// (comparisons with NaN are false); NaN or reversed bounds are reported as a bounds error.
inline Error require_in_range(std::string_view name, double value, double min, double max) {
  if (!(min <= max)) {
    return std::format("parameter '{}' has invalid bounds [{}, {}]", name, min, max);
  }
  if (!(std::isfinite(value) && value >= min && value <= max)) {
    return std::format("parameter '{}' must be in [{}, {}] (got {})", name, min, max, value);
  }
  return std::nullopt;
}

inline Error require_non_empty(std::string_view name, std::string_view value) {
  if (value.empty()) {
    return std::format("parameter '{}' must not be empty", name);
  }
  return std::nullopt;
}

// Collects every failure of one configuration step so the user sees all problems at once.
class Errors {
 public:
  void add(Error error) {
    if (error) {
      messages_.push_back(std::move(*error));
    }
  }
  bool ok() const noexcept { return messages_.empty(); }
  const std::vector<std::string>& messages() const noexcept { return messages_; }
  // All messages joined with "; " (empty when ok()).
  std::string summary() const {
    std::string joined;
    for (const auto& message : messages_) {
      if (!joined.empty()) {
        joined += "; ";
      }
      joined += message;
    }
    return joined;
  }

 private:
  std::vector<std::string> messages_;
};

}  // namespace kargo_common::params
