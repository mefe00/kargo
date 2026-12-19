cmake_minimum_required(VERSION 3.20)
project(kargo_bringup NONE)

find_package(ament_cmake REQUIRED)

# display.launch.py (T-006). T-019 adds robot.launch.py (profile x site x mode) and contract_test.
install(DIRECTORY launch config DESTINATION share/${PROJECT_NAME})

install(PROGRAMS scripts/teleop_gate.py DESTINATION lib/${PROJECT_NAME})

if(BUILD_TESTING)
  # Resolve multiarch libraries exported by the arbiter integration test dependency.
  enable_language(CXX)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()

  # Profile -> URDF against the contracts (check_urdf, frame tree, ros2_control plugin).
  # ENV, not APPEND_ENV, for the contracts dir: APPEND_ENV joins values with a path separator.
  find_package(ament_cmake_pytest REQUIRED)
  get_filename_component(kargo_contracts_dir "${CMAKE_CURRENT_SOURCE_DIR}/../../../contracts" ABSOLUTE)
  foreach(test_name test_teleop test_robot_description test_foxglove_bridge_params test_display_preflight test_sensors_launch)
    ament_add_pytest_test(${test_name} test/${test_name}.py
      ENV "KARGO_CONTRACTS_DIR=${kargo_contracts_dir}"
      TIMEOUT 120
    )
  endforeach()

  # The launch file itself: robot_state_publisher + wheel_spin_demo -> /robot_description and TF.
  find_package(launch_testing_ament_cmake REQUIRED)
  add_launch_test(test/test_teleop_launch.py TIMEOUT 60)
  add_launch_test(test/test_display_launch.py TIMEOUT 120)
endif()

ament_package()
