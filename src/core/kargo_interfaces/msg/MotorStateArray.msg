# Feedback of all drive motors on /platform/motor_states (kargo_hardware side-channel publisher).
# The array keeps arriving even if one board goes silent, so per-wheel freshness is in
# MotorState.feedback_valid / last_feedback, not in this header.

std_msgs/Header header  # stamp: publication time of this array; frame_id unused
MotorState[] motors     # one entry per wheel; order is not guaranteed, match entries by name
