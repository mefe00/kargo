cmake_minimum_required(VERSION 3.20)
project(kargo_interfaces)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(builtin_interfaces REQUIRED)
find_package(std_msgs REQUIRED)

# docs/04 §5. Every file listed here is also listed in test/test_interfaces.py (EXPECTED).
set(msg_files
  "msg/CompartmentState.msg"
  "msg/Credential.msg"
  "msg/DeliveryStatus.msg"
  "msg/KeyEvent.msg"
  "msg/MotorState.msg"
  "msg/MotorStateArray.msg"
  "msg/SafetyEvent.msg"
  "msg/SafetyState.msg"
  "msg/SpeedLimitRequest.msg"
  "msg/SystemState.msg"
)
set(srv_files
  "srv/RequestCompartmentOpen.srv"
  "srv/SetExpectedCredential.srv"
  "srv/SetSystemMode.srv"
)
set(action_files
  "action/ExecuteDelivery.action"
  "action/GoToStation.action"
)

rosidl_generate_interfaces(${PROJECT_NAME}
  ${msg_files}
  ${srv_files}
  ${action_files}
  DEPENDENCIES builtin_interfaces std_msgs
)

ament_export_dependencies(rosidl_default_runtime)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()

  # The generated Python package lives in the build tree until install, so the test gets it via
  # PYTHONPATH; the contracts directory is passed in to check every contracted type exists.
  # ENV (not APPEND_ENV) for the contracts dir: APPEND_ENV joins values with a path separator.
  find_package(ament_cmake_pytest REQUIRED)
  get_filename_component(kargo_contracts_dir "${CMAKE_CURRENT_SOURCE_DIR}/../../../contracts" ABSOLUTE)
  ament_add_pytest_test(test_interfaces test/test_interfaces.py
    ENV "KARGO_CONTRACTS_DIR=${kargo_contracts_dir}"
    APPEND_ENV "PYTHONPATH=${CMAKE_CURRENT_BINARY_DIR}/rosidl_generator_py"
    APPEND_LIBRARY_DIRS "${CMAKE_CURRENT_BINARY_DIR}"
    TIMEOUT 60
  )
endif()

ament_package()
