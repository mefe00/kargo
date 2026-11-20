cmake_minimum_required(VERSION 3.20)
project(kargo_description NONE)

find_package(ament_cmake REQUIRED)

# URDF/xacro templates (arguments come from kargo_config.description, ADR-0010) and the RViz
# config for machines with a desktop.
install(DIRECTORY urdf rviz DESTINATION share/${PROJECT_NAME})
install(PROGRAMS scripts/wheel_spin_demo.py
  DESTINATION lib/${PROJECT_NAME}
  RENAME wheel_spin_demo
)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()

  find_package(ament_cmake_pytest REQUIRED)
  ament_add_pytest_test(test_wheel_spin_demo test/test_wheel_spin_demo.py TIMEOUT 60)
endif()

ament_package()
