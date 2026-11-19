# Request to cap the vehicle speed, on /safety/speed_limit, consumed by motion_arbiter
# (docs/05 §3 rule 5). A request can only lower the speed, never raise it above other limits.
# A SpeedLimitRequest can never stop the vehicle: the arbiter clamps every request to a floor
# (> 0, arbiter parameter, value TBD in T-014). Stopping is the job of SafetyState and the
# collision monitor (geometric sensors, CLAUDE.md §3.4).
# Validity rules (fail-safe: an unfilled message does nothing):
#   - validity <= 0 or a zero header.stamp makes the message invalid; the arbiter drops and
#     counts it, and the source's previous request stays until its own validity runs out.
#   - To cancel early, publish max_linear_speed = +inf.
#   - NaN or negative max_linear_speed counts as the floor (most restrictive allowed value).
#   - The topic is volatile: publishers resend before validity runs out, so a restarted arbiter
#     learns the active requests again.

std_msgs/Header header                # stamp: request time; validity counts from here; zero stamp = invalid
string source                         # requester id, e.g. "semantic_speed"; replaces the same source's older request
float32 max_linear_speed              # [m/s] requested cap on |linear velocity|; +inf cancels this source's request
builtin_interfaces/Duration validity  # how long the request holds after header.stamp; must be > 0 (zero = invalid)
