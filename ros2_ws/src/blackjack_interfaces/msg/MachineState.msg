# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# State of one state machine (BJ-SRS-DIA-001).

string name
uint32 state
string state_name
# ROS 2 lifecycle state that the state corresponds to (BJ-SRS-LCM-008).
string lifecycle
float32 time_in_state_s
uint16 error_count
# Reason of the last error, with its text; 0 and empty when there was none.
uint16 reason_id
string last_error
