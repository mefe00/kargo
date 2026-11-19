# One debounced keypad edge on /hmi/keypad/key (keypad driver selected by profile hmi.keypad.backend).
# Carries PIN digits in clear text: never logged, recorded by the black box or bridged to Foxglove
# (docs/05 §5).

uint8 ACTION_UNKNOWN=0   # unset; invalid when published
uint8 ACTION_PRESSED=1   # key went down
uint8 ACTION_RELEASED=2  # key went up

std_msgs/Header header  # stamp: time the debounced edge was detected; frame_id unused
string key              # one character of the 4x4 layout: "0"-"9", "A"-"D", "*" or "#"
uint8 action            # one of ACTION_*
