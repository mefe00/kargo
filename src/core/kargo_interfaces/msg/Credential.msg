# One completed credential entry on /access/credential (providers selected by profile
# access.providers; several may run at once). The value is never written to logs in clear text
# (docs/05 §5). The topic is excluded from black-box recording and the Foxglove bridge.

uint8 SOURCE_UNKNOWN=0  # unset; invalid when published
uint8 SOURCE_KEYPAD=1   # PIN typed on the keypad (MVP)
uint8 SOURCE_QR=2       # QR code read by the camera (P8)
uint8 SOURCE_REMOTE=3   # token confirmed through the backend (P8)

std_msgs/Header header  # stamp: time the entry was completed; frame_id unused
uint8 source            # one of SOURCE_*
string provider         # provider node id, e.g. "keypad_pin_provider"
string value            # the entered code, or its hash when hashed is true
bool hashed             # true: value is a keyed hash (scheme in T-050; a plain hash of a short PIN is not secret)
