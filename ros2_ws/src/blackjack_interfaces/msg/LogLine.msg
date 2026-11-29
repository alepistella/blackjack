# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# One log line of a machine, with its four fields apart (BJ-SRS-LOG-003).
# level uses the values of rcl_interfaces/msg/Log: 10 DEBUG, 20 INFO, 30 WARN,
# 40 ERROR, 50 FATAL.

# Time of the Linux side when the line was written or received.
builtin_interfaces/Time stamp
string module
uint32 state
string state_name
string message
uint8 level
# Reason of a state change (core/bj_states.py), 0 when there is none.
uint16 reason_id
# For a line of the sketch: its own clock, ms since its start. Else 0.
uint32 source_uptime_ms
