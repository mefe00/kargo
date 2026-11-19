cmake_minimum_required(VERSION 3.20)
project(kargo_interfaces)

find_package(ament_cmake REQUIRED)

# T-003 adds the msg/srv/action files together with rosidl_default_generators and
# rosidl_generate_interfaces(); rosidl rejects an empty interface list, so it is not called yet.

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()
endif()

ament_package()
