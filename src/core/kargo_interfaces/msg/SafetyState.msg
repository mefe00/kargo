# Aggregated safety level, latched on /safety/state by kargo_safety/health_monitor (docs/05 §2).
# Motion is allowed only for LEVEL_OK and LEVEL_SLOW. Every other value, including the zero value
# LEVEL_UNKNOWN, must be treated as LEVEL_STOP by consumers (fail-safe default).
# speed_limit applies at every level through min(). Its default 0.0 therefore means "stop": a
# publisher with no cap writes +inf explicitly. NaN or a negative value counts as LEVEL_STOP, and
# so does a non-finite value in LEVEL_SLOW; check with isfinite, not std::fmin (fmin ignores NaN).

uint8 LEVEL_UNKNOWN=0  # not evaluated yet or an unfilled message; consumers treat it as LEVEL_STOP
uint8 LEVEL_OK=1       # no active condition
uint8 LEVEL_SLOW=2     # a speed cap is active (see speed_limit)
uint8 LEVEL_STOP=3     # temporary stop; returns to OK or SLOW when the condition clears
uint8 LEVEL_ESTOP=4    # emergency stop; cleared only through an explicit operator reset (SetSystemMode)

std_msgs/Header header  # stamp: evaluation time; frame_id unused
uint8 level             # one of LEVEL_*
float32 speed_limit     # [m/s] cap on |linear velocity| from health_monitor; +inf = no cap from this source
string[] triggers       # conditions holding the level above LEVEL_OK, e.g. ["lidar_timeout"]; empty when OK
