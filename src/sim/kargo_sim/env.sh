# Optional user-local package extracted from a verified ROS Jazzy Debian archive.
gz_control_prefix="$HOME/.local/share/kargo/gz-control/opt/ros/jazzy"
if ! ros2 pkg prefix gz_ros2_control >/dev/null 2>&1; then
  if [[ ! -f "$gz_control_prefix/lib/libgz_ros2_control-system.so" ]]; then
    echo "Missing gz_ros2_control. See src/sim/kargo_sim/README.md" >&2
    return 1
  fi
  export AMENT_PREFIX_PATH="$gz_control_prefix:${AMENT_PREFIX_PATH:-}"
  export LD_LIBRARY_PATH="$gz_control_prefix/lib:${LD_LIBRARY_PATH:-}"
  export GZ_SIM_SYSTEM_PLUGIN_PATH="$gz_control_prefix/lib:${GZ_SIM_SYSTEM_PLUGIN_PATH:-}"
fi
unset gz_control_prefix
