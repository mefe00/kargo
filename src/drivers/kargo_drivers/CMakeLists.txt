cmake_minimum_required(VERSION 3.20)
project(kargo_drivers LANGUAGES CXX)

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 20)
  set(CMAKE_CXX_STANDARD_REQUIRED ON)
  set(CMAKE_CXX_EXTENSIONS OFF)
endif()
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  add_compile_options(-Wall -Wextra -Wpedantic -Werror)
endif()

find_package(ament_cmake REQUIRED)
find_package(kargo_common REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclcpp_components REQUIRED)
find_package(sensor_msgs REQUIRED)

add_library(kargo_drivers_imu SHARED
  src/imu_optical_to_rep103.cpp
)
target_include_directories(kargo_drivers_imu PUBLIC
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:include/${PROJECT_NAME}>"
)
target_link_libraries(kargo_drivers_imu PUBLIC
  kargo_common::kargo_common
  rclcpp::rclcpp
  rclcpp_components::component
  ${sensor_msgs_TARGETS}
)
target_compile_features(kargo_drivers_imu PUBLIC cxx_std_20)

rclcpp_components_register_node(kargo_drivers_imu
  PLUGIN "kargo_drivers::ImuOpticalToRep103"
  EXECUTABLE imu_optical_to_rep103_node
)

install(DIRECTORY include/ DESTINATION include/${PROJECT_NAME})
install(TARGETS kargo_drivers_imu
  EXPORT export_${PROJECT_NAME}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin
)
ament_export_targets(export_${PROJECT_NAME} HAS_LIBRARY_TARGET)
ament_export_dependencies(kargo_common rclcpp rclcpp_components sensor_msgs)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  set(ament_cmake_clang_format_CONFIG_FILE "${CMAKE_CURRENT_SOURCE_DIR}/../../../.clang-format")
  list(APPEND AMENT_LINT_AUTO_EXCLUDE ament_cmake_uncrustify ament_cmake_cpplint)
  ament_lint_auto_find_test_dependencies()

  find_package(ament_cmake_gtest REQUIRED)
  ament_add_gtest(keypad_debounce_test test/keypad_debounce_test.cpp)
  target_include_directories(keypad_debounce_test PRIVATE include)
  ament_add_gtest(lock_max_on_test test/lock_max_on_test.cpp)
  ament_add_gtest(imu_optical_to_rep103_test test/imu_optical_to_rep103_test.cpp TIMEOUT 60)
  target_link_libraries(imu_optical_to_rep103_test kargo_drivers_imu)
endif()

ament_package()
