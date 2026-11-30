# BJ-ANM-001 Anomaly Log

| Field | Value |
|---|---|
| Document | BJ-ANM-001 |
| Title | Blackjack Rover - Anomalies seen on the bench and in the tests |
| Revision | 1.2.2 |
| Date | 2026-11-30 |
| Status | OPEN LOG, updated at every campaign |
| Prepared by | AI agent of the project, on the direction of Alessandro Pistella |
| Approved by | Alessandro Pistella, 2026-11-28 |

## Revision history

| Revision | Date | Change |
|---|---|---|
| 1.0.0 | 2026-11-28 | First issue, with the anomalies of the bench of 2026-11-27 |
| 1.1.0 | 2026-11-28 | ANM-007 and ANM-008, found while writing the tests of work packages 3 and 4 |
| 1.2.0 | 2026-11-29 | ANM-009 to ANM-011, found while writing the tests of the eleven requirements that had none; ANM-012, found by the run of the tests on Windows |
| 1.2.1 | 2026-11-30 | ANM-011: firmware 0.6.2 loaded and visual inspection of the matrix completed, confirmed by the project owner. Animation timing remains supported by the host tests. |
| 1.2.2 | 2026-11-30 | ANM-013: a lost lifecycle state reply can hold startup; bounded state reads and stale-callback protection verified by deterministic regression. |

## 1. Rules

An anomaly is anything observed that the specification or the design does not explain. It gets an identifier, is never deleted, and is closed only by a cause that was verified. Process: BJ-SDP-001 chapter 13.

## 2. Anomalies

| Id | Date | Where seen | What | Hazard touched | State | Next step |
|---|---|---|---|---|---|---|
| ANM-001 | 2026-11-27 | status of the sketch, firmware 0.5.2, after 1024 s | 62 lines from the base dropped by the sketch on 20247 received (0.3 %) | H-06 | OPEN | find which queue dropped them; the line between router and microcontroller runs at 115200 baud, like the line of the base |
| ANM-002 | 2026-11-27 | recording tool on the Mac, during the download of the ROS image on the board | HTTP connections to the console timed out for 8 s, several times | H-02, H-07 | OPEN | measure the delay of the command path while the WiFi of the board is loaded; it is a real case for the time-outs of BJ-SRS-DRV-006 and BJ-SRS-SAF-009 |
| ANM-003 | 2026-11-27 | answer of the base to command 126 | the quaternion only, where the published source of firmware 0.96 answers with roll, pitch and yaw as well | none | EXPLAINED in part | the base runs a build that differs from the published source in this answer; the frame used by the robot matches |
| ANM-004 | 2026-11-27 | first drive from the console | pose 100 times too large and heading jumping | H-06 | CLOSED | odometers are whole centimetres, read as metres; corrected and under test (D-119) |
| ANM-005 | 2026-11-27 | first connection of the link | no byte from the base | none | CLOSED | the two signal wires were exchanged in the wiring given; corrected (D-119) |
| ANM-006 | 2026-11-27 | two containers with host network | no discovery of topics between them | none | CLOSED | Fast DDS uses shared memory between processes of the same host; containers need the host IPC namespace (BJ-ICD-001 chapter 8) |
| ANM-007 | 2026-11-28 | test of the Linux copy of the stop latch (work package 4) | the status of the sketch came every 1 s and the copy is taken as set when the status is older than 1.0 s (BJ-SRS-SAF-015): the copy would be set and cleared at every period | H-04 | CLOSED | status period of the sketch 0.4 s from firmware 0.6.0 (BJ-ICD-001 revision 1.0.1); test `test_a_status_older_than_one_second_sets_the_copy` |
| ANM-008 | 2026-11-28 | test of the console application (work package 4) | the reset of the stop of the base, sent on release of the stop latch, could be lost: the driver left the channel in INIT before the channel manager had taken the line | H-04 | CLOSED | the driver waits, with a limit of 0.3 s, until the line is taken before it leaves the channel; tests `test_after_the_release_the_base_is_reset_and_the_machine_restarts` and `test_start_configures_board_and_matrix` |
| ANM-009 | 2026-11-29 | test of BJ-SRS-CON-002 (deployment files) | the lists the gateway is started with did not hold `gamepad/state` and `base_driver/set_level`, and the service was missing from the table of BJ-ICD-001 chapter 3.2 | none | CLOSED | both added to the launch file; table and chapter 6 of BJ-ICD-001 corrected in revision 1.0.6; test `test_the_gateway_exposes_the_interfaces_of_the_interface_document_and_no_other` compares the two at every gate |
| ANM-010 | 2026-11-29 | test of BJ-SRS-SAF-012 (page of the console) | the page attempted no stop when it was closed while it commanded a motion: the rover stopped only by the time-out of the driver | H-07 | CLOSED | the page sends a stop on the event `pagehide` when a motion is in force; test `a page that is closed while it drives attempts a stop at once` |
| ANM-011 | 2026-11-29 | test of BJ-SRS-MCU-004 (sketch on the host) | animation pulse drew a frame every 30 ms where the requirement asks for 20 ms at most, and the other animations every 70 ms in place of 60 ms: the frame was drawn one call of the machine (10 ms) after it was due | none | CLOSED in the software; firmware 0.6.2 loaded; matrix checked visually | the machine leaves IDLE one call before the frame is due and counts the periods from the due time; test `pulse_breathes_between_40_and_100_percent_in_64_steps_per_level_a_frame_every_20_ms`. Firmware 0.6.2 was loaded on the board and the matrix was checked visually; the visual check was confirmed by the project owner. Frame timing is verified by the host test |
| ANM-012 | 2026-11-29 | test of the stop on the simulated base, run on Windows in the continuous integration, where the clock moves in steps of 16 ms and the channel manager sends about 30 lines a second | after the stop latch was set the simulated base went on for more than 0.3 s at 0.3 m/s: the stop command of the driver waited in the queue of the channel behind the velocity lines not yet sent. On the board the channel is faster than the commands and the queue stays empty, but a slow router would give the same delay | H-04 | CLOSED | the stop of the base, zero speed after a motion and the last zero of a stop go before every line that waits, and the lines that wait are dropped (`send_first` of the channel user); tests `test_the_stop_does_not_wait_behind_the_commands_that_wait_in_the_channel`, `test_zero_after_a_motion_does_not_wait_behind_the_motion_lines_in_the_channel`. The sketch has the same property by its own latch: it relays no motion line while the latch is set |
| ANM-013 | 2026-11-30 | Linux launch test in continuous integration | a lost lifecycle state reply can leave the supervisor polling slot occupied and the node reported as unknown; the launch log also recorded a service-response timeout, without identifying its request | H-09 | CLOSED | state reads expire after 2 s on a monotonic clock, retire the pending client entry and ignore old callbacks. Four controlled regression cases cover loss/recovery, a late stale state, a failed reply and immediate completion. Existing lifecycle transitions and safety thresholds unchanged (LCM-003) |
