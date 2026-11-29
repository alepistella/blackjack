# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Counters and conditions of the link with the rover base (BJ-SRS-LNK-009).

builtin_interfaces/Time stamp
# Lines and bytes received from the base, lines sent to it.
uint32 rx_lines
uint32 rx_bytes
uint32 tx_lines
# Lines lost because a queue was full.
uint32 rx_dropped
uint32 tx_dropped
# Lines discarded: not JSON, too long, or a feedback line with a field missing.
uint32 rx_invalid
# Velocity commands refused by the driver.
uint32 commands_refused
# Changes of an odometer that were not travel.
uint32 odometer_jumps
# Valid feedback lines in the last second.
float32 feedback_rate_hz
bool link_lost
bool battery_lock
# Seconds since the last valid velocity command.
float32 command_age_s
