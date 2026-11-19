# Delivery mission status, latched on /mission/status by mission_manager and used as the
# ExecuteDelivery feedback. States follow the mission FSM in docs/01 §8 (ADR-0005).

uint8 STATE_UNKNOWN=0          # unset; invalid when published
uint8 STATE_IDLE=1             # at a station, no active delivery
uint8 STATE_LOADING=2          # courier verified, compartment open for loading
uint8 STATE_DEPARTING=3        # compartment closed and locked, leaving the station
uint8 STATE_EN_ROUTE=4         # driving to the drop-off station
uint8 STATE_BLOCKED=5          # path blocked longer than T_block; waiting or replanning
uint8 STATE_AWAITING_PICKUP=6  # at the drop-off station, waiting for the recipient (timeout running)
uint8 STATE_UNLOADING=7        # recipient verified, compartment open for unloading
uint8 STATE_RETURNING=8        # driving back to the return station
uint8 STATE_FAULT=9            # stopped by a safety event; needs an operator reset

std_msgs/Header header      # stamp: time of this status; frame_id unused
string delivery_id          # id of the active delivery; empty in STATE_IDLE
uint8 state                 # one of STATE_*
string pickup_station       # station id where the parcel is loaded (site file key)
string dropoff_station      # station id where the recipient picks the parcel up
string target_station       # station the vehicle is heading to or waiting at; empty if none
float32 distance_remaining  # [m] path length to target_station; NaN if unknown or not driving
float32 time_remaining      # [s] driving: estimated time to arrival; LOADING/AWAITING_PICKUP: time left before the timeout; NaN otherwise
string error                # last error or fault reason; empty when none
