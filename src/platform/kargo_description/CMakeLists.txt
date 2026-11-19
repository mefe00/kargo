cmake_minimum_required(VERSION 3.20)
project(kargo_description NONE)

find_package(ament_cmake REQUIRED)

# T-006 adds urdf/, launch/ and rviz/ and their install rules.

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()
endif()

ament_package()
