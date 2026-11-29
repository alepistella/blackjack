# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Status of the sketch of the microcontroller (BJ-SRS-DIA-005).

# Time at which the status line was received on the Linux side.
builtin_interfaces/Time stamp
string firmware_version
uint32 uptime_s
string animation
uint8 brightness
# Stop latch, held by the sketch.
bool emergency
bool watchdog_tripped
uint32 watchdog_trips
# Lines asked by Linux and not relayed to the base.
uint32 lines_not_relayed
uint32 uart_rx_lines
uint32 uart_rx_bytes
uint32 uart_rx_dropped
uint32 uart_tx_lines
uint32 uart_tx_dropped
# The machines of the sketch.
MachineState[] machines
