# blackjack_interfaces

Messages of the Blackjack Rover that have no standard type. Standard messages are used wherever one exists (`sensor_msgs`, `nav_msgs`, `geometry_msgs`, `diagnostic_msgs`).

| Message | Content |
|---|---|
| `WheelOdometry` | travel, counts and speed of the two tracks as the base reports them |
| `LinkStatus`, `LinkLine` | state of the link to the base, and every line that crosses it |
| `McuStatus` | status of the sketch: firmware version, stop latch, watchdog, counters |
| `MachineStates` | current state of every state machine of the process |
| `LogLine` | one line of the log in its four fields |
| `GamepadState` | gamepad present, gamepad armed |

Fields and units: BJ-ICD-001, chapter 3. Units and axes follow REP 103. Licence: Apache-2.0.

## Quality declaration

This package claims Quality Level 4 of REP 2004 at version 0.9.0, and states requirement by requirement what separates it from the higher levels: [QUALITY_DECLARATION.md](QUALITY_DECLARATION.md).
