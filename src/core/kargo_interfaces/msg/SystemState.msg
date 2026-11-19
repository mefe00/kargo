# System operating mode, latched on /system/state by kargo_safety/system_state (docs/05 §2).
# Allowed transitions are a table in kargo_safety (T-014); a transition missing there is a bug.
# The zero value MODE_BOOT means "not ready": no motion.

uint8 MODE_BOOT=0        # starting up or self test; no motion
uint8 MODE_IDLE=1        # ready and waiting for a command; no motion
uint8 MODE_MANUAL=2      # teleop while the deadman is held; teleop speed limit
uint8 MODE_AUTONOMOUS=3  # navigation and mission commands
uint8 MODE_DEGRADED=4    # non-critical fault; continues under the DEGRADED speed limit
uint8 MODE_FAULT=5       # critical fault; no motion until an operator reset
uint8 MODE_ESTOP=6       # emergency stop; latched, left only through an explicit reset

std_msgs/Header header                   # stamp: time this state was published; frame_id unused
uint8 mode                               # current mode, one of MODE_*
uint8 previous_mode                      # mode before the last transition, one of MODE_*
builtin_interfaces/Time last_transition  # time of the last mode change
string reason                            # cause of the last transition, e.g. "estop_hw pressed"; empty at boot
