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

// ROS wrapper around TopicWatchdog: subscribes to a topic of any type (generic subscription, no
// deserialisation) and feeds arrival times from the node clock (sim-time aware) into the core.
// The owner calls update() or healthy() from its own timer. Works with rclcpp::Node and
// LifecycleNode.
//
// - QoS: the subscription is always BEST_EFFORT + VOLATILE (depth from the given QoS). BEST_EFFORT
//   matches every publisher; a latched (TRANSIENT_LOCAL) sample published before the watchdog
//   existed must never count as a fresh arrival. Measured on Fast DDS, either setting alone stops
//   that replay (test LatchedSampleFromBeforeStartIsNotAnArrival fails only when both are
//   removed); both are kept so the guarantee does not depend on the RMW.
// - Sim time: arrivals before the clock has started (no /clock yet) are ignored.
// - Construction throws (from rclcpp) if `type` cannot be loaded, or if this process already
//   uses the topic with another type (one DDS participant allows one type per topic): build it in
//   on_configure() and turn the exception into a configure FAILURE there. A publisher of another
//   type in a different process simply never matches, so the watchdog stays unhealthy.
// - Lifetime: destroy it only when its callback cannot run (e.g. after the node left the
//   executor). The default mutually exclusive callback group is safe; with a reentrant group and a
//   MultiThreadedExecutor, destroying it while a callback runs is a use-after-free.
// - Cost: the generic subscription copies each serialized message. For large topics (depth image)
//   prefer watching a small companion topic at the same rate (e.g. camera_info).

#include <cstdint>
#include <memory>
#include <mutex>
#include <rclcpp/rclcpp.hpp>
#include <string>
#include <utility>

#include "kargo_common/topic_watchdog.hpp"

namespace kargo_common {

class RosTopicWatchdog {
 public:
  // `type` is the full interface name, e.g. "sensor_msgs/msg/LaserScan" (contracts/topics.yaml).
  template <typename NodeT>
  RosTopicWatchdog(NodeT& node, const std::string& topic, const std::string& type,
                   const rclcpp::QoS& qos, TopicWatchdog watchdog)
      : clock_(node.get_clock()), topic_(topic), watchdog_(std::move(watchdog)) {
    const rclcpp::QoS subscription_qos = rclcpp::QoS(qos).best_effort().durability_volatile();
    subscription_ = node.create_generic_subscription(
        topic, type, subscription_qos,
        [this](std::shared_ptr<const rclcpp::SerializedMessage> /*msg*/) {
          const std::lock_guard<std::mutex> lock(mutex_);
          if (!clock_->started()) {
            return;  // sim time before the first /clock: no usable timestamp
          }
          watchdog_.on_message(now());
        });
  }

  RosTopicWatchdog(const RosTopicWatchdog&) = delete;
  RosTopicWatchdog& operator=(const RosTopicWatchdog&) = delete;
  RosTopicWatchdog(RosTopicWatchdog&&) = delete;
  RosTopicWatchdog& operator=(RosTopicWatchdog&&) = delete;
  ~RosTopicWatchdog() = default;

  // Re-evaluates at the current time and returns the state.
  WatchdogState update() {
    const std::lock_guard<std::mutex> lock(mutex_);
    if (!clock_->started()) {
      return watchdog_.state();
    }
    return watchdog_.update(now());
  }

  // The decision to use: always evaluated at the current time.
  bool healthy() { return update() == WatchdogState::kOk; }

  std::uint32_t timeout_count() const {
    const std::lock_guard<std::mutex> lock(mutex_);
    return watchdog_.timeout_count();
  }

  const std::string& topic() const noexcept { return topic_; }

 private:
  Nanoseconds now() const { return Nanoseconds(clock_->now().nanoseconds()); }

  rclcpp::Clock::SharedPtr clock_;
  std::string topic_;
  mutable std::mutex mutex_;
  TopicWatchdog watchdog_;
  rclcpp::GenericSubscription::SharedPtr subscription_;  // last: destroyed first
};

}  // namespace kargo_common
