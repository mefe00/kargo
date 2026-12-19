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

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <fstream>
#include <numbers>
#include <set>
#include <thread>

#include "diagnostic_msgs/msg/diagnostic_array.hpp"
#include "geometry_msgs/msg/twist_stamped.hpp"
#include "kargo_common/qos.hpp"
#include "kargo_common/topic_watchdog.hpp"
#include "kargo_interfaces/msg/motor_state_array.hpp"
#include "kargo_interfaces/msg/safety_state.hpp"
#include "nav_msgs/msg/odometry.hpp"
#include "rclcpp/rclcpp.hpp"
#include "sensor_msgs/msg/image.hpp"
#include "sensor_msgs/msg/imu.hpp"
#include "sensor_msgs/msg/laser_scan.hpp"
#include "std_msgs/msg/bool.hpp"

namespace kargo_safety {
using Ns = kargo_common::Nanoseconds;
using State = kargo_interfaces::msg::SafetyState;
using Motors = kargo_interfaces::msg::MotorStateArray;
using Twist = geometry_msgs::msg::TwistStamped;
using Diag = diagnostic_msgs::msg::DiagnosticArray;
namespace qos = kargo_common::qos;
using namespace std::chrono_literals;

class HealthMonitor final : public rclcpp::Node {
  enum Input : size_t { Scan, Depth, Imu, Odom, Motor, Button, Count };
  static constexpr std::array<const char*, Count> names{"lidar", "depth",          "imu",
                                                        "odom",  "motor_feedback", "estop_input"};
  std::vector<kargo_common::TopicWatchdog> guards_;
  std::vector<double> timeouts_;
  std::vector<std::string> reactions_, wheels_;
  std::vector<rclcpp::SubscriptionBase::SharedPtr> subs_;
  rclcpp::Publisher<State>::SharedPtr pub_;
  rclcpp::Publisher<Diag>::SharedPtr diag_;
  rclcpp::TimerBase::SharedPtr timer_;
  std::array<Ns, Count> stamps_{};
  std::array<bool, Count> ready_{};
  std::array<Ns, 4> stalls_{};
  std::array<Ns, 4> feedback_{};
  double slow_, stop_, cap_, stall_a_, stall_v_, stall_s_, cmd_timeout_, tilt_cos_;
  double board_temp_{};
  std::string path_;
  std::array<double, 3> vertical_{};
  bool tilted_{}, pressed_{}, moving_{}, stuck_{}, motor_fault_{};
  Ns cmd_stamp_{}, previous_{}, report_{};
  uint8_t last_level_{};
  Ns clock_ns() { return Ns(now().nanoseconds()); }
  static Ns stamp(const builtin_interfaces::msg::Time& t) {
    if (t.sec < 0 || t.nanosec >= 1000000000U) {
      return Ns::zero();
    }
    return std::chrono::seconds(t.sec) + Ns(t.nanosec);
  }
  static double seconds(Ns d) { return std::chrono::duration<double>(d).count(); }
  static bool recent(Ns t, Ns now, double limit) {
    return t > 0ns && t <= now && seconds(now - t) < limit;
  }
  double positive(const std::string& key) {
    auto x = declare_parameter<double>(key);
    if (!std::isfinite(x) || x <= 0) {
      throw std::invalid_argument(key);
    }
    return x;
  }
  void invalidate(Input i) { guards_[i].reset(); }
  template <class Msg, class F>
  void watch(Input i, const char* topic, rclcpp::QoS q, F f) {
    subs_.push_back(
        create_subscription<Msg>(topic, q, [this, i, f](typename Msg::ConstSharedPtr m) {
          const auto current = clock_ns();
          const auto t = stamp(m->header.stamp);
          if (!recent(t, current, timeouts_[i]) || t <= stamps_[i]) {
            return;
          }
          if (seconds(t - stamps_[i]) >= timeouts_[i]) {
            invalidate(i);
          }
          stamps_[i] = t;
          if (!f(*m, current)) {
            invalidate(i);
            if (i == Motor) {
              tick();
            }
            return;
          }
          guards_[i].on_message(current);
          if ((i == Imu && tilted_) || (i == Motor && (stuck_ || board_temp_ >= stop_))) {
            tick();
          }
        }));
  }
  bool motors(const Motors& m, Ns current) {
    motor_fault_ = true;
    if (m.motors.size() != wheels_.size()) {
      return false;
    }
    std::array<bool, 4> seen{};
    double hottest = -INFINITY;
    bool jam = false;
    for (const auto& wheel : m.motors) {
      auto it = std::find(wheels_.begin(), wheels_.end(), wheel.name);
      if (it == wheels_.end()) {
        return false;
      }
      auto j = static_cast<size_t>(it - wheels_.begin());
      auto last = stamp(wheel.last_feedback);
      if (seen[j] || !wheel.feedback_valid || wheel.error_flags || wheel.vendor_code ||
          !recent(last, current, timeouts_[Motor]) || last < feedback_[j] ||
          !std::isfinite(wheel.velocity) || !std::isfinite(wheel.temperature) ||
          !std::isfinite(wheel.current)) {
        return false;
      }
      seen[j] = true;
      feedback_[j] = last;
      hottest = std::max(hottest, static_cast<double>(wheel.temperature));
      if (moving_ && recent(cmd_stamp_, current, cmd_timeout_) &&
          std::abs(wheel.velocity) <= stall_v_ && std::abs(wheel.current) >= stall_a_) {
        if (stalls_[j] == 0ns) {
          stalls_[j] = current;
        }
        jam |= seconds(current - stalls_[j]) >= stall_s_;
      } else {
        stalls_[j] = 0ns;
      }
    }
    stuck_ = jam;
    board_temp_ = hottest;
    motor_fault_ = false;
    return true;
  }
  std::atomic<double> chip_temp_{NAN};
  std::atomic<int64_t> sampled_{0};
  std::jthread reader_;
  static Ns steady() {
    return std::chrono::duration_cast<Ns>(std::chrono::steady_clock::now().time_since_epoch());
  }
  void thermal() {
    std::ifstream src(path_);
    double milli{};
    chip_temp_ = (src >> milli) && std::isfinite(milli) && milli > 0 ? milli / 1000. : NAN;
    sampled_ = steady().count();
  }
  void tick() {
    auto t = clock_ns();
    if (t < previous_) {
      for (auto& g : guards_) {
        g.reset();
      }
      stamps_.fill(0ns);
      ready_.fill(false);
      stalls_.fill(0ns);
      feedback_.fill(0ns);
      cmd_stamp_ = report_ = 0ns;
    }
    previous_ = t;
    State out;
    out.header.stamp = rclcpp::Time(t.count());
    out.level = State::LEVEL_OK;
    auto raise = [&](uint8_t level, std::string trigger) {
      out.level = std::max(out.level, level);
      out.triggers.push_back(std::move(trigger));
    };
    for (size_t i = 0; i < Count; ++i) {
      auto& g = guards_[i];
      if (!recent(stamps_[i], t, timeouts_[i])) {
        g.reset();
      }
      g.update(t);
      if (g.healthy(t)) {
        ready_[i] = true;
        continue;
      }
      const bool critical = ready_[i] && reactions_[i] == "fault";
      const bool slow = ready_[i] && reactions_[i] == "degraded";
      raise(slow ? State::LEVEL_SLOW : State::LEVEL_STOP,
            std::string(critical ? "fault:" : "") + names[i]);
    }
    if (motor_fault_ ||
        (ready_[Motor] && std::any_of(feedback_.begin(), feedback_.end(), [this, t](Ns v) {
           return !recent(v, t, timeouts_[Motor]);
         }))) {
      if (guards_[Motor].healthy(t) || !ready_[Motor]) {
        raise(State::LEVEL_STOP, "fault:motor_feedback");
      }
      invalidate(Motor);
    }
    if (stuck_) {
      raise(State::LEVEL_STOP, "fault:stall");
    }
    const double chip = chip_temp_.load();
    if (path_ != "sim" && (!std::isfinite(chip) || steady() - Ns(sampled_.load()) >= 2s)) {
      raise(State::LEVEL_STOP, "thermal_source");
    }
    const double temp = std::max(board_temp_, chip);
    if (temp >= slow_) {
      raise(temp >= stop_ ? State::LEVEL_STOP : State::LEVEL_SLOW, "temperature");
    }
    if (pressed_) {
      raise(State::LEVEL_ESTOP, "estop_hw");
    }
    if (tilted_) {
      raise(State::LEVEL_ESTOP, "tilt");
    }
    out.speed_limit = out.level == State::LEVEL_OK
                          ? std::numeric_limits<float>::infinity()
                          : (out.level == State::LEVEL_SLOW ? static_cast<float>(cap_) : 0.F);
    pub_->publish(out);
    if (t - report_ >= 1s || out.level != last_level_) {
      Diag d;
      d.header = out.header;
      auto& s = d.status.emplace_back();
      s.name = "kargo_safety/health_monitor";
      s.hardware_id = "platform";
      s.level = out.level == State::LEVEL_OK ? 0 : (out.level == State::LEVEL_SLOW ? 1 : 2);
      s.message = out.triggers.empty() ? "OK" : out.triggers.front();
      for (size_t i = 0; i < Count; ++i) {
        auto& item = s.values.emplace_back();
        item.key = names[i];
        item.value = kargo_common::to_string(guards_[i].state());
      }
      diag_->publish(d);
      report_ = t;
      last_level_ = out.level;
    }
  }

 public:
  HealthMonitor() : Node("health_monitor") {
    timeouts_ = declare_parameter<std::vector<double>>("timeouts");
    auto recovery = declare_parameter<std::vector<double>>("recoveries");
    reactions_ = declare_parameter<std::vector<std::string>>("reactions");
    wheels_ = declare_parameter<std::vector<std::string>>("wheels");
    auto rpy = declare_parameter<std::vector<double>>("imu_rpy");
    path_ = declare_parameter<std::string>("thermal_path");
    auto hz = positive("heartbeat_hz");
    auto degrees = positive("tilt_estop_deg");
    slow_ = positive("slow_c");
    stop_ = positive("stop_c");
    cap_ = positive("degraded_max_linear_mps");
    stall_a_ = positive("stall_current_a");
    stall_v_ = positive("stall_velocity_rps");
    stall_s_ = positive("stall_s");
    cmd_timeout_ = positive("cmd_timeout_s");
    if (timeouts_.size() != Count || recovery.size() != Count || reactions_.size() != Count ||
        wheels_.size() != 4 || std::set<std::string>(wheels_.begin(), wheels_.end()).size() != 4 ||
        std::find(wheels_.begin(), wheels_.end(), "") != wheels_.end() || slow_ >= stop_ ||
        stop_ > 60 || slow_ > 55 || rpy.size() != 3 ||
        !std::all_of(rpy.begin(), rpy.end(), [](double v) { return std::isfinite(v); }) ||
        degrees > 25 || hz < 10 || hz > 1000 || cap_ > 0.3 || stall_s_ > 1.0 ||
        cmd_timeout_ > 0.5 || (path_ == "sim" && !get_parameter("use_sim_time").as_bool())) {
      throw std::invalid_argument("unsafe health policy");
    }
    vertical_ = {-std::sin(rpy[1]), std::cos(rpy[1]) * std::sin(rpy[0]),
                 std::cos(rpy[1]) * std::cos(rpy[0])};
    tilt_cos_ = std::cos(degrees * std::numbers::pi / 180.);
    for (size_t i = 0; i < Count; ++i) {
      auto w = kargo_common::TopicWatchdog::from_seconds(timeouts_[i], recovery[i]);
      auto& r = reactions_[i];
      if (!w || timeouts_[i] > 1 || recovery[i] > 5 ||
          (i == Scan && (timeouts_[i] > 0.35 || recovery[i] < 2)) ||
          (i == Depth && timeouts_[i] > 0.5) ||
          ((i == Motor || i == Button || i == Odom || i == Imu) && timeouts_[i] > 0.3) ||
          (r != "stop" && r != "fault" && r != "degraded") ||
          ((i == Motor || i == Odom) && r != "fault") ||
          ((i == Scan || i == Button) && r == "degraded")) {
        throw std::invalid_argument("unsafe input watchdog");
      }
      guards_.push_back(*w);
    }
    pub_ = create_publisher<State>("/safety/state", qos::state_latched());
    diag_ = create_publisher<Diag>("/diagnostics", qos::default_qos());
    watch<sensor_msgs::msg::LaserScan>(
        Scan, "/sensors/lidar/scan", qos::sensor_scan(), [](auto& m, Ns) {
          return m.header.frame_id == "lidar_link" &&
                 std::any_of(m.ranges.begin(), m.ranges.end(),
                             [](float v) { return v > 0 && !std::isnan(v); });
        });
    watch<sensor_msgs::msg::Image>(
        Depth, "/sensors/depth/image", qos::sensor_image(), [](auto& m, Ns) {
          return m.header.frame_id == "camera_depth_optical_frame" && m.encoding == "16UC1" &&
                 m.width && m.height && m.step >= 2ULL * m.width &&
                 m.data.size() == static_cast<size_t>(m.step) * m.height;
        });
    watch<sensor_msgs::msg::Imu>(Imu, "/sensors/imu/data", qos::sensor_imu(), [this](auto& m, Ns) {
      auto a = m.linear_acceleration;
      double norm = std::hypot(a.x, a.y, a.z);
      if (m.header.frame_id != "imu_link" || !std::isfinite(norm) || norm <= 0 ||
          m.linear_acceleration_covariance[0] < 0) {
        return false;
      }
      tilted_ = (a.x * vertical_[0] + a.y * vertical_[1] + a.z * vertical_[2]) / norm <=
                tilt_cos_ + 1e-12;
      return true;
    });
    watch<nav_msgs::msg::Odometry>(
        Odom, "/platform/odom/wheel", qos::default_qos(), [](auto& m, Ns) {
          return m.header.frame_id == "odom" && std::isfinite(m.twist.twist.linear.x) &&
                 std::isfinite(m.twist.twist.angular.z);
        });
    watch<Motors>(Motor, "/platform/motor_states", qos::default_qos(),
                  [this](const Motors& m, Ns t) { return motors(m, t); });
    subs_.push_back(create_subscription<std_msgs::msg::Bool>(
        "/safety/estop_hw", qos::state_latched().durability_volatile(),
        [this](std_msgs::msg::Bool::ConstSharedPtr m) {
          pressed_ = m->data;
          stamps_[Button] = clock_ns();
          guards_[Button].on_message(stamps_[Button]);
          if (pressed_) {
            tick();
          }
        }));
    subs_.push_back(create_subscription<Twist>(
        "/platform/cmd_vel", qos::command(), [this](Twist::ConstSharedPtr m) {
          auto s = stamp(m->header.stamp);
          if (s <= cmd_stamp_ || !recent(s, clock_ns(), cmd_timeout_)) {
            return;
          }
          if (seconds(s - cmd_stamp_) >= cmd_timeout_) {
            stalls_.fill(0ns);
          }
          cmd_stamp_ = s;
          moving_ = m->twist.linear.x != 0 || m->twist.angular.z != 0;
          if (!moving_) {
            stalls_.fill(0ns);
          }
        }));
    if (path_ != "sim") {
      reader_ = std::jthread([this](std::stop_token token) {
        while (!token.stop_requested()) {
          thermal();
          std::this_thread::sleep_for(500ms);
        }
      });
    }
    timer_ = rclcpp::create_timer(this, get_clock(),
                                  std::chrono::nanoseconds(static_cast<int64_t>(1e9 / hz)),
                                  [this] { tick(); });
  }
};
}  // namespace kargo_safety
int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<kargo_safety::HealthMonitor>());
  rclcpp::shutdown();
  return 0;
}
