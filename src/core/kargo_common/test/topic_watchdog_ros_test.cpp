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

// Integration tests for the ROS wrapper: real publishers feed the generic subscription.
// The core logic is covered deterministically in topic_watchdog_test.cpp; these check the wiring
// (subscription -> node clock -> core), QoS handling and sim time. Wall-time margins are generous.

#include "kargo_common/topic_watchdog_ros.hpp"

#include <gtest/gtest.h>

#include <chrono>
#include <functional>
#include <memory>
#include <rclcpp/rclcpp.hpp>
#include <rosgraph_msgs/msg/clock.hpp>
#include <std_msgs/msg/string.hpp>
#include <string>
#include <thread>

#include "kargo_common/qos.hpp"

namespace {

using kargo_common::RosTopicWatchdog;
using kargo_common::TopicWatchdog;
using kargo_common::WatchdogState;
using namespace std::chrono_literals;

constexpr const char* kStringType = "std_msgs/msg/String";

TopicWatchdog make_core(double timeout_s = 0.3, double recovery_s = 0.0) {
  auto core = TopicWatchdog::from_seconds(timeout_s, recovery_s);
  EXPECT_TRUE(core.has_value());
  return *core;
}

// Spins `executor` until `done()` or `limit` wall time passes; returns done().
bool spin_until(rclcpp::Executor& executor, const std::function<bool()>& done,
                std::chrono::milliseconds limit = 5000ms) {
  const auto deadline = std::chrono::steady_clock::now() + limit;
  while (std::chrono::steady_clock::now() < deadline && !done()) {
    executor.spin_some();
    std::this_thread::sleep_for(10ms);
  }
  return done();
}

void spin_for(rclcpp::Executor& executor, std::chrono::milliseconds duration) {
  spin_until(executor, [] { return false; }, duration);
}

class RosTopicWatchdogTest : public ::testing::Test {
 protected:
  static void SetUpTestSuite() { rclcpp::init(0, nullptr); }
  static void TearDownTestSuite() { rclcpp::shutdown(); }
};

TEST_F(RosTopicWatchdogTest, OkWithTrafficTimedOutAfterSilence) {
  const std::string topic = "/kargo_test/watchdog_wall";
  auto node = std::make_shared<rclcpp::Node>("watchdog_wall_test");
  auto publisher =
      node->create_publisher<std_msgs::msg::String>(topic, kargo_common::qos::sensor_scan());
  RosTopicWatchdog watchdog(*node, topic, kStringType, kargo_common::qos::sensor_scan(),
                            make_core());
  rclcpp::executors::SingleThreadedExecutor executor;
  executor.add_node(node);

  EXPECT_EQ(watchdog.update(), WatchdogState::kWaitingFirst);
  EXPECT_EQ(watchdog.topic(), topic);

  ASSERT_TRUE(spin_until(executor, [&] {
    publisher->publish(std_msgs::msg::String());
    return watchdog.healthy();
  }));

  spin_for(executor, 800ms);  // silence longer than the 0.3 s timeout
  EXPECT_FALSE(watchdog.healthy());
  EXPECT_EQ(watchdog.update(), WatchdogState::kTimedOut);
  EXPECT_EQ(watchdog.timeout_count(), 1u);
}

TEST_F(RosTopicWatchdogTest, LatchedSampleFromBeforeStartIsNotAnArrival) {
  const std::string topic = "/kargo_test/watchdog_latched";
  auto publisher_node = std::make_shared<rclcpp::Node>("watchdog_latched_publisher");
  auto publisher = publisher_node->create_publisher<std_msgs::msg::String>(
      topic, kargo_common::qos::state_latched());
  publisher->publish(std_msgs::msg::String());  // stored by the TRANSIENT_LOCAL publisher

  auto node = std::make_shared<rclcpp::Node>("watchdog_latched_test");
  RosTopicWatchdog watchdog(*node, topic, kStringType, kargo_common::qos::state_latched(),
                            make_core());
  rclcpp::executors::SingleThreadedExecutor executor;
  executor.add_node(node);
  executor.add_node(publisher_node);

  ASSERT_TRUE(spin_until(executor, [&] { return publisher->get_subscription_count() > 0; }));
  spin_for(executor, 500ms);
  EXPECT_EQ(watchdog.update(), WatchdogState::kWaitingFirst);  // the old sample was not replayed

  ASSERT_TRUE(spin_until(executor, [&] {
    publisher->publish(std_msgs::msg::String());  // a new sample is a real arrival
    return watchdog.healthy();
  }));
}

TEST_F(RosTopicWatchdogTest, SimTimeIgnoresDataBeforeClockAndFollowsClock) {
  const std::string topic = "/kargo_test/watchdog_sim";
  rclcpp::NodeOptions options;
  options.parameter_overrides({rclcpp::Parameter("use_sim_time", true)});
  auto node = std::make_shared<rclcpp::Node>("watchdog_sim_test", options);
  auto driver = std::make_shared<rclcpp::Node>("watchdog_sim_driver");
  auto clock_publisher =
      driver->create_publisher<rosgraph_msgs::msg::Clock>("/clock", rclcpp::ClockQoS());
  auto data_publisher =
      driver->create_publisher<std_msgs::msg::String>(topic, kargo_common::qos::sensor_scan());
  RosTopicWatchdog watchdog(*node, topic, kStringType, kargo_common::qos::sensor_scan(),
                            make_core());
  rclcpp::executors::SingleThreadedExecutor executor;
  executor.add_node(node);
  executor.add_node(driver);

  auto set_sim_time = [&](std::chrono::nanoseconds t) {
    rosgraph_msgs::msg::Clock message;
    message.clock = rclcpp::Time(t.count(), RCL_ROS_TIME);
    return spin_until(executor, [&] {
      clock_publisher->publish(message);
      return node->get_clock()->now().nanoseconds() == t.count();
    });
  };

  // 1) Data before any /clock: there is no usable timestamp, so nothing is recorded.
  ASSERT_TRUE(spin_until(executor, [&] { return data_publisher->get_subscription_count() > 0; }));
  for (int i = 0; i < 20; ++i) {
    data_publisher->publish(std_msgs::msg::String());
    spin_for(executor, 10ms);
  }
  EXPECT_EQ(watchdog.update(), WatchdogState::kWaitingFirst);

  // 2) Clock starts at 10 s; data now counts.
  ASSERT_TRUE(set_sim_time(10s));
  ASSERT_TRUE(spin_until(executor, [&] {
    data_publisher->publish(std_msgs::msg::String());
    return watchdog.healthy();
  }));
  spin_for(executor, 200ms);  // drain data in flight before moving the clock

  // 3) Only the sim clock decides freshness: 0.2 s later still ok, 0.5 s later timed out.
  ASSERT_TRUE(set_sim_time(10200ms));
  EXPECT_TRUE(watchdog.healthy());
  ASSERT_TRUE(set_sim_time(10500ms));
  EXPECT_EQ(watchdog.update(), WatchdogState::kTimedOut);

  // 4) Clock jumps back (sim or bag restarted): the watchdog forgets the stream.
  ASSERT_TRUE(set_sim_time(1s));
  EXPECT_EQ(watchdog.update(), WatchdogState::kWaitingFirst);
}

TEST_F(RosTopicWatchdogTest, UnknownTypeThrowsAtConstruction) {
  auto node = std::make_shared<rclcpp::Node>("watchdog_unknown_type_test");
  EXPECT_ANY_THROW({
    RosTopicWatchdog watchdog(*node, "/kargo_test/watchdog_unknown", "kargo_nonexistent/msg/Nope",
                              kargo_common::qos::sensor_scan(), make_core());
  });
}

TEST_F(RosTopicWatchdogTest, MismatchedTypeFromAnotherParticipantNeverArrives) {
  // Like a real system: the publisher lives in another participant (here a second context).
  // Within one participant DDS refuses a second type for the same topic and construction throws.
  const std::string topic = "/kargo_test/watchdog_mismatch";
  auto other_context = std::make_shared<rclcpp::Context>();
  other_context->init(0, nullptr);
  rclcpp::NodeOptions publisher_options;
  publisher_options.context(other_context);
  auto publisher_node =
      std::make_shared<rclcpp::Node>("watchdog_mismatch_publisher", publisher_options);
  auto publisher = publisher_node->create_publisher<std_msgs::msg::String>(
      topic, kargo_common::qos::sensor_scan());

  auto node = std::make_shared<rclcpp::Node>("watchdog_mismatch_test");
  RosTopicWatchdog watchdog(*node, topic, "std_msgs/msg/Int32", kargo_common::qos::sensor_scan(),
                            make_core());
  rclcpp::executors::SingleThreadedExecutor executor;
  executor.add_node(node);
  for (int i = 0; i < 50; ++i) {
    publisher->publish(std_msgs::msg::String());
    spin_for(executor, 20ms);
  }
  EXPECT_EQ(watchdog.update(), WatchdogState::kWaitingFirst);
  other_context->shutdown("test done");
}

}  // namespace
