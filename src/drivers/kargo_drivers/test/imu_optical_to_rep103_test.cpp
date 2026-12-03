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

#include "kargo_drivers/imu_optical_to_rep103.hpp"

#include <gtest/gtest.h>

#include <chrono>
#include <memory>
#include <rclcpp/rclcpp.hpp>
#include <stdexcept>
#include <string>
#include <vector>

#include "kargo_common/qos.hpp"

namespace kargo_drivers {
namespace {

constexpr double kTol = 1e-9;

TEST(ImuOpticalToRep103Test, StationaryLevelGravityMapsToPositiveZ) {
  sensor_msgs::msg::Imu in;
  in.header.stamp.sec = 42;
  in.header.stamp.nanosec = 123456789;
  in.header.frame_id = "camera_imu_optical_frame";
  // Optical frame: y points down, so upward proper acceleration against gravity is -9.81 on y.
  in.linear_acceleration.x = 0.0;
  in.linear_acceleration.y = -9.81;
  in.linear_acceleration.z = 0.0;
  in.orientation_covariance[0] = -1.0;

  const auto out = optical_to_rep103(in, "imu_link");
  EXPECT_EQ(out.header.stamp.sec, 42);
  EXPECT_EQ(out.header.stamp.nanosec, 123456789U);
  EXPECT_EQ(out.header.frame_id, "imu_link");
  EXPECT_NEAR(out.linear_acceleration.x, 0.0, kTol);
  EXPECT_NEAR(out.linear_acceleration.y, 0.0, kTol);
  EXPECT_NEAR(out.linear_acceleration.z, 9.81, kTol);
  EXPECT_DOUBLE_EQ(out.orientation_covariance[0], -1.0);
}

TEST(ImuOpticalToRep103Test, TransformsAllAxesAndCovariances) {
  sensor_msgs::msg::Imu in;
  in.linear_acceleration.x = 1.0;  // right  -> -y_body
  in.linear_acceleration.y = 2.0;  // down   -> -z_body
  in.linear_acceleration.z = 3.0;  // fwd    -> +x_body
  in.angular_velocity.x = -0.1;
  in.angular_velocity.y = 0.2;
  in.angular_velocity.z = -0.3;
  in.linear_acceleration_covariance = {
      1.0, 2.0, 3.0,  //
      2.0, 4.0, 5.0,  //
      3.0, 5.0, 6.0,
  };
  in.angular_velocity_covariance[0] = -1.0;
  in.orientation_covariance[0] = -1.0;

  const auto out = optical_to_rep103(in, "imu_link");
  EXPECT_NEAR(out.linear_acceleration.x, 3.0, kTol);
  EXPECT_NEAR(out.linear_acceleration.y, -1.0, kTol);
  EXPECT_NEAR(out.linear_acceleration.z, -2.0, kTol);
  EXPECT_NEAR(out.angular_velocity.x, -0.3, kTol);
  EXPECT_NEAR(out.angular_velocity.y, 0.1, kTol);
  EXPECT_NEAR(out.angular_velocity.z, -0.2, kTol);

  // C' = R C R^T with index map (2, 0, 1) and signs (+1, -1, -1).
  EXPECT_NEAR(out.linear_acceleration_covariance[0], 6.0, kTol);   // (+)(+) C_zz
  EXPECT_NEAR(out.linear_acceleration_covariance[1], -3.0, kTol);  // (+)(-) C_zx
  EXPECT_NEAR(out.linear_acceleration_covariance[2], -5.0, kTol);  // (+)(-) C_zy
  EXPECT_NEAR(out.linear_acceleration_covariance[3], -3.0, kTol);  // (-)(+) C_xz
  EXPECT_NEAR(out.linear_acceleration_covariance[4], 1.0, kTol);   // (-)(-) C_xx
  EXPECT_NEAR(out.linear_acceleration_covariance[5], 2.0, kTol);   // (-)(-) C_xy
  EXPECT_NEAR(out.linear_acceleration_covariance[6], -5.0, kTol);  // (-)(+) C_yz
  EXPECT_NEAR(out.linear_acceleration_covariance[7], 2.0, kTol);   // (-)(-) C_yx
  EXPECT_NEAR(out.linear_acceleration_covariance[8], 4.0, kTol);   // (-)(-) C_yy
  EXPECT_DOUBLE_EQ(out.angular_velocity_covariance[0], -1.0);
}

TEST(ImuOpticalToRep103Test, RotatesValidOrientationToBodyFrame) {
  sensor_msgs::msg::Imu in;
  // Optical frame when body frame is identity in world: q_{world <- optical} = q_{optical <-
  // body}^{-1}.
  in.orientation.w = 0.5;
  in.orientation.x = -0.5;
  in.orientation.y = 0.5;
  in.orientation.z = -0.5;
  in.orientation_covariance = {0.01, 0.0, 0.0, 0.0, 0.02, 0.0, 0.0, 0.0, 0.03};

  const auto out = optical_to_rep103(in, "imu_link");
  EXPECT_NEAR(out.orientation.w, 1.0, kTol);
  EXPECT_NEAR(out.orientation.x, 0.0, kTol);
  EXPECT_NEAR(out.orientation.y, 0.0, kTol);
  EXPECT_NEAR(out.orientation.z, 0.0, kTol);
  EXPECT_NEAR(out.orientation_covariance[0], 0.03, kTol);
  EXPECT_NEAR(out.orientation_covariance[4], 0.01, kTol);
  EXPECT_NEAR(out.orientation_covariance[8], 0.02, kTol);
}

class ImuNodeFixture : public ::testing::Test {
 protected:
  static void SetUpTestSuite() {
    if (!rclcpp::ok()) {
      rclcpp::init(0, nullptr);
    }
  }
  static void TearDownTestSuite() {
    if (rclcpp::ok()) {
      rclcpp::shutdown();
    }
  }
};

TEST_F(ImuNodeFixture, RejectsEmptyFrameParameters) {
  EXPECT_THROW((void)ImuOpticalToRep103(rclcpp::NodeOptions{}), std::invalid_argument);
}

TEST_F(ImuNodeFixture, DropsWrongFrameAndPublishesMatchingFrame) {
  rclcpp::NodeOptions opts;
  opts.parameter_overrides({
      rclcpp::Parameter("source_frame", "camera_imu_optical_frame"),
      rclcpp::Parameter("target_frame", "imu_link"),
  });
  auto adapter = std::make_shared<ImuOpticalToRep103>(opts);
  auto harness = std::make_shared<rclcpp::Node>("imu_test_harness");

  std::vector<sensor_msgs::msg::Imu> received;
  const auto qos = kargo_common::qos::sensor_imu();
  auto pub = harness->create_publisher<sensor_msgs::msg::Imu>("/imu_optical_to_rep103/input", qos);
  auto sub = harness->create_subscription<sensor_msgs::msg::Imu>(
      "/imu_optical_to_rep103/output", qos,
      [&received](const sensor_msgs::msg::Imu::ConstSharedPtr& msg) { received.push_back(*msg); });

  rclcpp::executors::SingleThreadedExecutor exec;
  exec.add_node(adapter);
  exec.add_node(harness);

  // Spin briefly for DDS discovery.
  for (int i = 0; i < 20 && pub->get_subscription_count() == 0U; ++i) {
    exec.spin_some(std::chrono::milliseconds(10));
  }
  ASSERT_GT(pub->get_subscription_count(), 0U);

  // Wrong frame must be dropped.
  sensor_msgs::msg::Imu bad;
  bad.header.frame_id = "wrong_frame";
  bad.linear_acceleration.y = -9.81;
  pub->publish(bad);
  for (int i = 0; i < 10; ++i) {
    exec.spin_some(std::chrono::milliseconds(10));
  }
  EXPECT_TRUE(received.empty());

  // Matching optical frame must be converted and published in imu_link.
  sensor_msgs::msg::Imu good;
  good.header.frame_id = "camera_imu_optical_frame";
  good.linear_acceleration.y = -9.81;
  good.orientation_covariance[0] = -1.0;
  pub->publish(good);
  for (int i = 0; i < 30 && received.empty(); ++i) {
    exec.spin_some(std::chrono::milliseconds(10));
  }
  ASSERT_EQ(received.size(), 1U);
  EXPECT_EQ(received[0].header.frame_id, "imu_link");
  EXPECT_NEAR(received[0].linear_acceleration.z, 9.81, kTol);
}

}  // namespace
}  // namespace kargo_drivers
