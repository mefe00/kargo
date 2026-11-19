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

#include "kargo_common/param_validation.hpp"

#include <gtest/gtest.h>

#include <limits>
#include <string>

namespace {

using namespace kargo_common::params;

constexpr double kNan = std::numeric_limits<double>::quiet_NaN();
constexpr double kInf = std::numeric_limits<double>::infinity();

TEST(ParamValidation, Finite) {
  EXPECT_FALSE(require_finite("x", 0.0));
  EXPECT_FALSE(require_finite("x", -3.5));
  EXPECT_TRUE(require_finite("x", kNan));
  EXPECT_TRUE(require_finite("x", kInf));
}

TEST(ParamValidation, Positive) {
  EXPECT_FALSE(require_positive("timeout_s", 0.5));
  EXPECT_TRUE(require_positive("timeout_s", 0.0));
  EXPECT_TRUE(require_positive("timeout_s", -1.0));
  EXPECT_TRUE(require_positive("timeout_s", kNan));
  EXPECT_TRUE(require_positive("timeout_s", kInf));
}

TEST(ParamValidation, NonNegative) {
  EXPECT_FALSE(require_non_negative("recovery_s", 0.0));
  EXPECT_FALSE(require_non_negative("recovery_s", 2.0));
  EXPECT_TRUE(require_non_negative("recovery_s", -0.1));
  EXPECT_TRUE(require_non_negative("recovery_s", kNan));
}

TEST(ParamValidation, InRangeIsInclusive) {
  EXPECT_FALSE(require_in_range("max_linear_mps", 0.0, 0.0, 0.6));
  EXPECT_FALSE(require_in_range("max_linear_mps", 0.6, 0.0, 0.6));
  EXPECT_TRUE(require_in_range("max_linear_mps", 0.61, 0.0, 0.6));
  EXPECT_TRUE(require_in_range("max_linear_mps", -0.01, 0.0, 0.6));
  EXPECT_TRUE(require_in_range("max_linear_mps", kNan, 0.0, 0.6));
}

TEST(ParamValidation, InRangeFailsClosedOnBadBounds) {
  // A corrupted limit (NaN from a profile) must never let a value through.
  EXPECT_TRUE(require_in_range("max_linear_mps", 5.0, 0.0, kNan));
  EXPECT_TRUE(require_in_range("max_linear_mps", 5.0, kNan, 0.6));
  EXPECT_TRUE(require_in_range("max_linear_mps", 0.3, 0.6, 0.0));  // reversed bounds
  const auto error = require_in_range("max_linear_mps", 0.3, 0.6, 0.0);
  ASSERT_TRUE(error);
  EXPECT_NE(error->find("invalid bounds"), std::string::npos);
}

TEST(ParamValidation, NonEmpty) {
  EXPECT_FALSE(require_non_empty("port", "/dev/kargo/lidar"));
  EXPECT_TRUE(require_non_empty("port", ""));
}

TEST(ParamValidation, MessageNamesTheParameterAndValue) {
  const auto error = require_positive("timeout_s", -2.0);
  ASSERT_TRUE(error);
  EXPECT_NE(error->find("timeout_s"), std::string::npos);
  EXPECT_NE(error->find("-2"), std::string::npos);
}

TEST(ParamValidation, ErrorsCollectsEveryFailure) {
  Errors errors;
  errors.add(require_positive("timeout_s", 0.5));  // ok, ignored
  EXPECT_TRUE(errors.ok());
  EXPECT_EQ(errors.summary(), "");
  errors.add(require_positive("timeout_s", 0.0));
  errors.add(require_non_empty("topic", ""));
  EXPECT_FALSE(errors.ok());
  ASSERT_EQ(errors.messages().size(), 2u);
  const std::string summary = errors.summary();
  EXPECT_NE(summary.find("timeout_s"), std::string::npos);
  EXPECT_NE(summary.find("; "), std::string::npos);
  EXPECT_NE(summary.find("topic"), std::string::npos);
}

}  // namespace
