cmake_minimum_required(VERSION 3.20)
project(kargo_safety LANGUAGES CXX)

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 20)
  set(CMAKE_CXX_STANDARD_REQUIRED ON)
  set(CMAKE_CXX_EXTENSIONS OFF)
endif()
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  add_compile_options(-Wall -Wextra -Wpedantic -Werror)
endif()

find_package(ament_cmake REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(diagnostic_msgs REQUIRED)
find_package(sensor_msgs REQUIRED)
find_package(nav_msgs REQUIRED)
find_package(kargo_common REQUIRED)
find_package(kargo_interfaces REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclcpp_components REQUIRED)
find_package(rclcpp_lifecycle REQUIRED)
find_package(std_msgs REQUIRED)

# Pure C++ core (no ROS dependency): arbiter decision logic + system state machine.
add_library(${PROJECT_NAME}_core SHARED
  src/arbiter_core.cpp
  src/system_state_machine.cpp
)
target_include_directories(${PROJECT_NAME}_core PUBLIC
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:include/${PROJECT_NAME}>"
)
target_link_libraries(${PROJECT_NAME}_core PUBLIC kargo_common::kargo_common_core)
target_compile_features(${PROJECT_NAME}_core PUBLIC cxx_std_20)

# Lifecycle + composable ROS 2 node wrappers.
add_library(${PROJECT_NAME}_nodes SHARED
  src/motion_arbiter_node.cpp
  src/system_state_node.cpp
  src/health_monitor_v0_node.cpp
)
target_include_directories(${PROJECT_NAME}_nodes PUBLIC
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:include/${PROJECT_NAME}>"
)
target_link_libraries(${PROJECT_NAME}_nodes PUBLIC
  ${PROJECT_NAME}_core
  kargo_common::kargo_common
  rclcpp::rclcpp
  rclcpp_components::component
  rclcpp_lifecycle::rclcpp_lifecycle
  ${geometry_msgs_TARGETS}
  ${kargo_interfaces_TARGETS}
  ${std_msgs_TARGETS}
)
target_compile_features(${PROJECT_NAME}_nodes PUBLIC cxx_std_20)

rclcpp_components_register_node(${PROJECT_NAME}_nodes
  PLUGIN "kargo_safety::MotionArbiterNode"
  EXECUTABLE motion_arbiter_node
)
rclcpp_components_register_node(${PROJECT_NAME}_nodes
  PLUGIN "kargo_safety::SystemStateNode"
  EXECUTABLE system_state_node
)
rclcpp_components_register_node(${PROJECT_NAME}_nodes
  PLUGIN "kargo_safety::HealthMonitorV0Node"
  EXECUTABLE health_monitor_v0_node
)

add_executable(health_monitor_node src/health_monitor_node.cpp)
target_link_libraries(health_monitor_node PRIVATE kargo_common::kargo_common rclcpp::rclcpp
  ${geometry_msgs_TARGETS} ${kargo_interfaces_TARGETS} ${sensor_msgs_TARGETS}
  ${nav_msgs_TARGETS} ${std_msgs_TARGETS} ${diagnostic_msgs_TARGETS})
install(TARGETS health_monitor_node DESTINATION lib/${PROJECT_NAME})

install(DIRECTORY config DESTINATION share/${PROJECT_NAME})
install(DIRECTORY include/ DESTINATION include/${PROJECT_NAME})
install(TARGETS ${PROJECT_NAME}_core ${PROJECT_NAME}_nodes
  EXPORT export_${PROJECT_NAME}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin
)
ament_export_targets(export_${PROJECT_NAME} HAS_LIBRARY_TARGET)
ament_export_dependencies(
  geometry_msgs
  kargo_common
  kargo_interfaces
  rclcpp
  rclcpp_components
  rclcpp_lifecycle
  std_msgs
)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  set(ament_cmake_clang_format_CONFIG_FILE "${CMAKE_CURRENT_SOURCE_DIR}/../../../.clang-format")
  list(APPEND AMENT_LINT_AUTO_EXCLUDE ament_cmake_uncrustify ament_cmake_cpplint)
  ament_lint_auto_find_test_dependencies()

  find_package(ament_cmake_gtest REQUIRED)
  ament_add_gtest(arbiter_core_test test/arbiter_core_test.cpp TIMEOUT 60)
  target_link_libraries(arbiter_core_test ${PROJECT_NAME}_core)

  ament_add_gtest(state_machine_test test/state_machine_test.cpp TIMEOUT 60)
  target_link_libraries(state_machine_test ${PROJECT_NAME}_core)

  find_package(launch_testing_ament_cmake REQUIRED)
  add_launch_test(test/test_health_monitor.py TIMEOUT 90)
  add_launch_test(test/test_arbiter_node.py TIMEOUT 120)
endif()

ament_package()
