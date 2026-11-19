# One safety-relevant event on /safety/events. Every event triggers a black-box recording
# (docs/05 §7). Raised and cleared conditions are separate events (see active).

uint8 SEVERITY_UNKNOWN=0   # unset; invalid when published
uint8 SEVERITY_INFO=1      # for the record only, e.g. a mode change
uint8 SEVERITY_WARNING=2   # degraded but safe, e.g. SLOW or DEGRADED
uint8 SEVERITY_ERROR=3     # motion stopped, e.g. STOP or FAULT
uint8 SEVERITY_CRITICAL=4  # emergency, e.g. ESTOP, tip-over, collision

std_msgs/Header header  # stamp: detection time of the event; frame_id unused
string source           # reporting component, e.g. "kargo_safety/health_monitor"
string code             # stable id: failure-matrix id when one applies ("F-01"), otherwise snake_case
uint8 severity          # one of SEVERITY_*
bool active             # true: condition raised; false: condition cleared (informational, never grants or resumes motion)
string description      # human-readable detail; never contains credentials (docs/05 §5)
