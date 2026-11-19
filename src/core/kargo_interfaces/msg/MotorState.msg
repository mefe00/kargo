# Feedback of one drive motor (one wheel); element of MotorStateArray on /platform/motor_states.
# Check feedback_valid first: its default (false) means "not measured", so an unfilled or stale
# entry never looks healthy. When it is false the other numeric fields carry no information.
# Drivers publish unknown numeric values as NaN (rosidl cannot default a float field to NaN).
# error_flags is a bit field, so its zero value means "no flag set" (not an enum).

uint8 ERROR_OVERCURRENT=1   # bit 0: driver reported DC over-current
uint8 ERROR_COMM_TIMEOUT=2  # bit 1: driver reported that it stopped receiving commands (driver side)
uint8 ERROR_MOTOR_FAULT=4   # bit 2: driver reported a motor fault (details in vendor_code)
uint8 ERROR_DISABLED=8      # bit 3: motor output is not enabled
uint8 ERROR_OVERTEMP=16     # bit 4: driver temperature above its warning limit

string name                          # wheel joint name from the URDF, e.g. "wheel_front_left_joint"
bool feedback_valid                  # true: a valid frame from this driver arrived within its feedback timeout (Jetson side)
builtin_interfaces/Time last_feedback  # receive time of the last valid frame from this driver; zero = never
float64 velocity                     # [rad/s] measured wheel angular velocity; positive drives the vehicle forward
float32 current                      # [A] DC current of this motor; NaN if unknown
float32 temperature                  # [degC] driver or board temperature; NaN if unknown
uint8 error_flags                    # bit field of ERROR_*; 0 = no flag set
uint16 vendor_code                   # raw driver-specific error code (hoverboard: z_errCode); 0 = none
