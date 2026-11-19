cmake_minimum_required(VERSION 3.20)
project(kargo_common LANGUAGES CXX)

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 20)
  set(CMAKE_CXX_STANDARD_REQUIRED ON)
  set(CMAKE_CXX_EXTENSIONS OFF)
endif()
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  add_compile_options(-Wall -Wextra -Wpedantic -Werror)
endif()

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)
find_package(rclcpp REQUIRED)

# Header-only. Two targets so the pure parts provably build without ROS:
#   kargo_common_core: topic_watchdog.hpp, units.hpp, param_validation.hpp (no ROS)
#   kargo_common:      core + qos.hpp, topic_watchdog_ros.hpp (rclcpp)
add_library(${PROJECT_NAME}_core INTERFACE)
target_include_directories(${PROJECT_NAME}_core INTERFACE
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:include/${PROJECT_NAME}>")
target_compile_features(${PROJECT_NAME}_core INTERFACE cxx_std_20)

add_library(${PROJECT_NAME} INTERFACE)
target_link_libraries(${PROJECT_NAME} INTERFACE ${PROJECT_NAME}_core rclcpp::rclcpp)

install(DIRECTORY include/ DESTINATION include/${PROJECT_NAME})
install(TARGETS ${PROJECT_NAME}_core ${PROJECT_NAME} EXPORT export_${PROJECT_NAME})
ament_export_targets(export_${PROJECT_NAME} HAS_LIBRARY_TARGET)
ament_export_dependencies(rclcpp)

ament_python_install_package(kargo_common_py)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  # Repo-wide C++ style (docs/07): .clang-format instead of uncrustify/cpplint defaults.
  set(ament_cmake_clang_format_CONFIG_FILE "${CMAKE_CURRENT_SOURCE_DIR}/../../../.clang-format")
  list(APPEND AMENT_LINT_AUTO_EXCLUDE ament_cmake_uncrustify ament_cmake_cpplint)
  ament_lint_auto_find_test_dependencies()

  find_package(ament_cmake_gtest REQUIRED)
  find_package(ament_cmake_pytest REQUIRED)
  find_package(rosgraph_msgs REQUIRED)
  find_package(std_msgs REQUIRED)
  find_package(yaml-cpp REQUIRED)
  get_filename_component(kargo_contracts_dir "${CMAKE_CURRENT_SOURCE_DIR}/../../../contracts" ABSOLUTE)

  # Pure core: linked against the ROS-free target only.
  foreach(test_name topic_watchdog_test units_test param_validation_test)
    ament_add_gtest(${test_name} test/${test_name}.cpp)
    target_link_libraries(${test_name} ${PROJECT_NAME}_core)
  endforeach()

  # QoS presets vs contracts/qos_profiles.yaml (rclcpp::QoS objects, no rclcpp::init).
  ament_add_gtest(qos_test test/qos_test.cpp)
  target_link_libraries(qos_test ${PROJECT_NAME} yaml-cpp::yaml-cpp)
  target_compile_definitions(qos_test PRIVATE KARGO_CONTRACTS_DIR="${kargo_contracts_dir}")

  # ROS wrapper: wiring, QoS handling and sim time with real publishers (rclcpp::init).
  ament_add_gtest(topic_watchdog_ros_test test/topic_watchdog_ros_test.cpp TIMEOUT 120)
  target_link_libraries(topic_watchdog_ros_test ${PROJECT_NAME} ${std_msgs_TARGETS}
    ${rosgraph_msgs_TARGETS})

  # Python presets vs the same contract. ENV, not APPEND_ENV: the latter joins with ':'.
  ament_add_pytest_test(test_qos_py test/test_qos_py.py
    ENV "KARGO_CONTRACTS_DIR=${kargo_contracts_dir}"
    APPEND_ENV "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}"
    TIMEOUT 60
  )
endif()

ament_package()
