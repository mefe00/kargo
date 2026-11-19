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

// Contract test: every preset in contracts/qos_profiles.yaml matches kargo_common/qos.hpp.
// Building rclcpp::QoS objects needs no rclcpp::init(), so this runs without any ROS node.

#include "kargo_common/qos.hpp"

#include <gtest/gtest.h>
#include <yaml-cpp/yaml.h>

#include <cstddef>
#include <functional>
#include <map>
#include <string>

namespace {

const std::map<std::string, std::function<rclcpp::QoS()>> kPresets = {
    {"sensor_image", kargo_common::qos::sensor_image},
    {"sensor_scan", kargo_common::qos::sensor_scan},
    {"sensor_imu", kargo_common::qos::sensor_imu},
    {"command", kargo_common::qos::command},
    {"state_latched", kargo_common::qos::state_latched},
    {"events", kargo_common::qos::events},
    {"default_qos", kargo_common::qos::default_qos},
};

YAML::Node load_presets() {
  return YAML::LoadFile(std::string(KARGO_CONTRACTS_DIR) + "/qos_profiles.yaml")["presets"];
}

// Unrecognised strings map to Unknown, which never equals a real policy, so the test fails.
rclcpp::ReliabilityPolicy reliability(const std::string& name) {
  if (name == "best_effort") {
    return rclcpp::ReliabilityPolicy::BestEffort;
  }
  if (name == "reliable") {
    return rclcpp::ReliabilityPolicy::Reliable;
  }
  return rclcpp::ReliabilityPolicy::Unknown;
}

rclcpp::DurabilityPolicy durability(const std::string& name) {
  if (name == "volatile") {
    return rclcpp::DurabilityPolicy::Volatile;
  }
  if (name == "transient_local") {
    return rclcpp::DurabilityPolicy::TransientLocal;
  }
  return rclcpp::DurabilityPolicy::Unknown;
}

rclcpp::HistoryPolicy history(const std::string& name) {
  if (name == "keep_last") {
    return rclcpp::HistoryPolicy::KeepLast;
  }
  if (name == "keep_all") {
    return rclcpp::HistoryPolicy::KeepAll;
  }
  return rclcpp::HistoryPolicy::Unknown;
}

TEST(QosPresets, EveryContractPresetHasAMatchingFunction) {
  const YAML::Node presets = load_presets();
  ASSERT_TRUE(presets.IsMap());
  ASSERT_GT(presets.size(), 0u);
  for (const auto& entry : presets) {
    const auto name = entry.first.as<std::string>();
    SCOPED_TRACE(name);
    const auto it = kPresets.find(name);
    ASSERT_NE(it, kPresets.end()) << "preset is in the contract but not in qos.hpp";
    const rclcpp::QoS qos = it->second();
    const YAML::Node& spec = entry.second;
    EXPECT_EQ(qos.reliability(), reliability(spec["reliability"].as<std::string>()));
    EXPECT_EQ(qos.durability(), durability(spec["durability"].as<std::string>()));
    EXPECT_EQ(qos.history(), history(spec["history"].as<std::string>()));
    EXPECT_EQ(qos.depth(), spec["depth"].as<std::size_t>());
  }
}

TEST(QosPresets, EveryFunctionIsInTheContract) {
  const YAML::Node presets = load_presets();
  for (const auto& [name, factory] : kPresets) {
    EXPECT_TRUE(presets[name].IsDefined()) << name << " is in qos.hpp but not in the contract";
  }
}

}  // namespace
