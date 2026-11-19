cmake_minimum_required(VERSION 3.20)
project(kargo_bringup NONE)

find_package(ament_cmake REQUIRED)

# T-019 adds launch/ (robot.launch.py: profile x site x mode), contract_test and install rules.

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()
endif()

ament_package()
