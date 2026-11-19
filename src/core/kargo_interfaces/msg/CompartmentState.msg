# Compartment (cargo box) state, latched on /compartment/state by compartment_manager.
# Until a lid sensor exists (MVP), "closed" comes from a person confirming on the keypad:
# LID_ASSUMED_CLOSED (docs/05 §5). That is a declaration, not a measurement.
# AUTONOMOUS needs lid in {CLOSED, ASSUMED_CLOSED}, lock == LOCKED and a fresh message (allow-list).

uint8 LID_UNKNOWN=0         # not known: no sensor reading and no confirmation yet
uint8 LID_OPEN=1            # lid open
uint8 LID_CLOSED=2          # lid closed, measured by a sensor
uint8 LID_ASSUMED_CLOSED=3  # lid closed, confirmed by a person (keypad D key), not measured

uint8 LOCK_UNKNOWN=0        # not known
uint8 LOCK_LOCKED=1         # latch locked (MVP: inferred from the last actuator command, not measured)
uint8 LOCK_UNLOCKED=2       # latch released
uint8 LOCK_FAULT=3          # actuator fault; see fault_reason

uint8 OCCUPANCY_UNKNOWN=0   # not measured (always the case in the MVP)
uint8 OCCUPANCY_EMPTY=1     # nothing inside
uint8 OCCUPANCY_OCCUPIED=2  # a parcel is inside

std_msgs/Header header  # stamp: evaluation time; frame_id unused
uint8 lid               # one of LID_*
uint8 lock              # one of LOCK_*
uint8 occupancy         # one of OCCUPANCY_*
string fault_reason     # detail when lock is LOCK_FAULT; empty otherwise
