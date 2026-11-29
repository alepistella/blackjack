# BJ-HAZ-001 Hazard Analysis and Software FMEA

| Field | Value |
|---|---|
| Document | BJ-HAZ-001 |
| Title | Blackjack Rover - Hazard log and failure modes of the functions that move the rover |
| Revision | 1.1.2 |
| Date | 2026-11-28 |
| Status | APPROVED, baseline |
| Prepared by | AI agent of the project, on the direction of Alessandro Pistella |
| Approved by | Alessandro Pistella, 2026-11-28, with the corrections of the independent review BJ-RVW-001 applied on his delegation |
| Method | hazard log (chapter 4) and failure modes and effects analysis of the software functions, in the form of IEC 60812 (chapter 5) |

## Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1.0 | 2026-11-27 | First issue, for the requirements review |
| 0.2.0 | 2026-11-27 | Residual risks accepted by the owner at the requirements review |
| 1.0.0 | 2026-11-28 | Baseline. Corrections of the independent review BJ-RVW-001: function-level FMEA added, residual ratings, single points of failure and common cause, brown-out corrected, hazard H-14 added, likelihood scale corrected, stopping distances stated |
| 1.1.0 | 2026-11-28 | H-15, unwanted motion from the gamepad, added with decision D-129 |
| 1.1.1 | 2026-11-28 | H-15: the arm button releases the stop latch and arms (decision D-134); cause and mitigation added |
| 1.1.2 | 2026-11-28 | H-15: armed gamepad left alone, or its controller switched off; disarmed after 60 s with no command (decision D-135) |

## 1. Purpose and limits

This document lists what can go wrong in the software that moves the rover, what the effect is, and which requirement of BJ-SRS-001 answers it. Chapter 4 starts from the hazards; chapter 5 starts from the functions and walks their failure modes. It claims no compliance with a functional safety standard. The stop function of the project, called emergency in the code, is a software stop latch: it is not an emergency stop in the sense of ISO 13850, and the rover has no independent means of stopping (chapter 7).

The rover is a development platform of about 2 kg (TBC, mass of the assembly), limited by software to 0.5 m/s, driven by one operator who stands near it.

## 2. What can be harmed

| Subject | How |
|---|---|
| People | fingers caught in the tracks; the rover falling from a bench onto feet |
| The rover | a fall from the bench; a collision at speed; a battery discharged below its limit |
| The surroundings | cables and objects dragged by a rover that moves without command |
| The work | wrong odometry that makes a map or a measurement useless; a demonstration that fails |

## 3. Scales

| Severity | Meaning |
|---|---|
| S3 | injury to a person, or damage that stops the project (rover or board destroyed) |
| S2 | damage that needs a repair, or a fall without injury |
| S1 | loss of a function or of data, no damage |

| Likelihood | Meaning |
|---|---|
| L3 | expected in normal use (weekly) |
| L2 | possible (a few times in the life of the project) |
| L1 | not expected in the life of the project |

Risk is severity by likelihood. A risk of 4 or more before mitigation has at least one mitigation that does not depend on the Linux side, when a machine below it can act.

## 4. Hazard log

| Id | Hazard | Cause | Effect | Before | Mitigation | Requirements | After |
|---|---|---|---|---|---|---|---|
| H-01 | Motion larger or other than commanded | wrong unit or sign; a value out of range or not finite; a limit raised at run time | rover runs away or spins | S3 L2 | validation and common scaling in the driver; limits fixed while active; hard limits again in the sketch | DRV-003, DRV-004, DRV-009, DRV-012, SAF-018 | S3 L1 |
| H-02 | Motion continues after the commander is gone | publisher crashed, WiFi lost, page closed with a key held, feedback lost | rover drives on; the base alone stops after about 3 s (EV-1) | S3 L3 | time-out in the driver with zero repeated at 10 Hz; stop repeated on lost link; time-out of motion lines in the sketch | LNK-006, LNK-012, LNK-014, DRV-006, DRV-007, SAF-019, DIA-003, CON-009 | S2 L2 |
| H-03 | An old command is executed | messages queued and delivered late; step of the system clock | motion at a time the operator does not expect | S2 L2 | age check on stamped commands (covers the DDS side only: the gateway stamps on arrival); monotonic time; latency bound; with unstamped commands only the time-out of H-02 applies | DRV-005, DRV-008, DRV-011 | S2 L1 |
| H-04 | The stop latch does not hold | the stop of the base is not latched (EV-1); another node keeps publishing; holders disagree; a restart clears a copy | rover moves while stopped | S3 L3 | one latch with one authority, the sketch; allow-list in the sketch; stop repeated; copies on Linux set until read; release only on request | DRV-009, SAF-001 to SAF-007, SAF-010, SAF-014, SAF-015, SAF-022, CON-011, QLT-011 | S3 L1 |
| H-05 | The Linux side stalls or dies while moving | process killed, container restarted, kernel busy, router stopped | no one sends stop; the rover keeps the last speed | S3 L2 | watchdog in the sketch on an alive sent from the command path; time-out of motion lines in the sketch; automatic restart; health check | SAF-005, SAF-008, SAF-009, SAF-016, SAF-019, SAF-021, LCM-005, LCM-013, DEP-007, CON-011, QLT-011 | S2 L1 |
| H-06 | Wrong odometry | lines lost or corrupted; counter restart of the base; unit mistaken (happened on 2026-11-27, D-119); magnetometer near the motors; track slip | pose wrong; later, navigation into an obstacle | S2 L3 | validation of lines and fields, jump rejection, counters, factors tested against recorded data, fusion without magnetometer, accuracy demonstrated, runs recorded | LNK-004, LNK-009, LNK-011, ODO-003, ODO-006, ODO-016, ODO-017, DEP-012 | S2 L2 |
| H-07 | The operator loses control from the console | gateway down, page in background, browser frozen | commands stop or the last one stays | S2 L3 | stop on key release and loss of focus; no command without gateway; H-02 behind it | SAF-012, CON-006 | S1 L2 |
| H-08 | Two owners command the base | console in DIRECT and ROS driver active together; hand-over while moving | conflicting commands | S2 L2 | one provider of the router methods, link taken at activation and released at deactivation, hand-over only at rest after a zero | LNK-002, LNK-003, LNK-010, DRV-010, CON-005, CON-010, LCM-009, LCM-010, LCM-012 | S2 L1 |
| H-09 | Motion at start | a command retained from before; a node activated with a stale request | rover moves when switched on | S3 L1 | zero speed at start and on every exit, nothing used from before activation, ordered start | DRV-010, SAF-011, LCM-003 | S3 L1 |
| H-10 | The wrong robot is commanded | a second rover on the same network and domain | another rover moves | S3 L1 | one rover per DDS domain (assumption A3); namespace shown on the console | SAF-013 | S3 L1 |
| H-11 | Battery discharged too far, or brown-out | long run with no supervision; sag under motor load | cells damaged; on brown-out both processors reset together and only the time-out of the base, about 3 s and 1.5 m at the speed limit, stops the rover | S2 L2 | voltage in the diagnostics; motion refused below the error threshold, so that the rover is at rest before the supply fails | DRV-009, ODO-015, DIA-004, DIA-006 | S2 L1 |
| H-12 | A command from an unknown machine on the network | DDS and the gateway are open on the WiFi | anyone on the network can command the rover | S3 L1 | gateway limited to the interfaces of the rover; discovery range set at deployment; accepted on the private network of the bench | CON-002 | S3 L1 |
| H-13 | The log hides a failure | log transport saturated; refusals not reported | a fault is not seen | S1 L2 | drops counted at the application queue and reported; refusals logged; logging never delays a machine | DRV-013, LOG-008, DIA-002 | S1 L1 |
| H-14 | The microcontroller sketch hangs or resets | defect in the sketch; reset by its watchdog; supply dip | the last line of defence is gone or restarts with unknown state | S3 L1 | hardware watchdog of the microcontroller; after a reset the sketch starts tripped and sends zero before relaying; Linux copies of the latch set when the status is old | SAF-015, SAF-016, SAF-020 | S3 L1 |
| H-15 | Unwanted motion from the gamepad | controller touched or dropped while armed; stick away from rest at arming; controller or its radio link lost while a stick is pushed; console and gamepad commanding together; stop latch set by another operator and released from the gamepad; gamepad left armed and forgotten, or controller switched off while armed (the receiver reports the stick at centre and the gamepad stays armed) | rover moves when nobody means it, or goes on with the last command | S3 L3 | disarmed at start, after every stop latch and whenever the device appears; arming refused with the stick away from rest; zero speed at every disarming; disarmed when the device cannot be read; disarmed after 60 s with no command from the stick; stop button on the controller; the latch is released from the gamepad only by a deliberate press of the arm button with the stick at rest, the sketch keeps the last word on the latch, and the rover is then armed but still: it moves only when the stick is pushed; while armed the driver takes commands from the gamepad only; time-out of the command and layers of H-02 below it | PAD-003, PAD-004, PAD-007, PAD-008, PAD-009, PAD-010, PAD-011, PAD-017, PAD-018, DRV-014 | S3 L1 |

## 5. Failure modes of the functions

| # | Function | Failure mode | Local effect | Effect on the rover | Detected by | Provision | Requirements |
|---|---|---|---|---|---|---|---|
| F1 | Forward a command (driver) | not forwarded | base receives nothing | stops after the base time-out | age of the last command in the diagnostics | repeat at 10 Hz | DRV-007 |
| F1 | | forwarded late | old speed kept | motion longer than asked | latency measurement | latency bound, time-out | DRV-008, DRV-006 |
| F1 | | wrong value | speed out of range | H-01 | refusal counters | scaling, hard limits in the sketch | DRV-003, SAF-018 |
| F1 | | forwarded when it must not | motion while stopped | H-04 | count of discarded lines in the sketch | allow-list in the sketch | DRV-009, SAF-005 |
| F2 | Time out a command (driver) | does not trip | last speed kept | H-02 | watchdog and motion-line time-out of the sketch | second time-out below | SAF-019 |
| F3 | Hold the stop latch (sketch) | lost at reset | latch cleared | rover can move after a reset | status of the sketch | starts tripped, zero first; Linux copies set until read | SAF-016, SAF-015 |
| F3 | | set not received | latch not set | motion continues | answer of the service; status | request repeated until the status shows it | SAF-002, SAF-022 |
| F3 | | released without request | motion allowed | H-04 | log of the release | release only on explicit request | SAF-006 |
| F4 | Watchdog on Linux (sketch) | does not trip | no stop on a stall | H-05 | trip counter never moves in the bench test | demonstrated on the rover; motion-line time-out as second path | SAF-009, SAF-019 |
| F4 | | trips with Linux alive | rover stops | nuisance stop | trip counter | alive at 5 Hz against 1.0 s | SAF-008, SAF-021 |
| F5 | Relay lines (sketch, UART) | transmit open, receive alive | commands lost | rover does not move, or keeps the last speed up to 3 s | no change of the odometers under command | stop repeated; residual: base time-out | LNK-012 |
| F5 | | receive open, transmit alive | no feedback | rover still obeys | link lost after 1.0 s | stop at 2 Hz until feedback returns | LNK-006, LNK-012 |
| F5 | | lines dropped | data missing | odometry steps | drop counters | counted and reported | LNK-009 |
| F6 | Own the link | two owners | double commands | H-08 | refusal by the router | take at activation, release at deactivation | LNK-002, LCM-009, LCM-010 |
| F6 | | no owner | nobody commands | rover stops after the watchdog | state of the machines | supervisor brings the nodes back | LCM-004 |
| F7 | Compute the odometry | wrong factor or sign | pose wrong | H-06 | tests on recorded data; accuracy demonstration | factors in one place, under test | ODO-003, ODO-016 |
| F7 | | jump integrated | pose jumps | H-06 | jump counter | jump rejection | ODO-006 |
| F8 | Supervise the nodes | supervisor dies | no recovery of a failed node | rover stays stopped | health check | container restart | DEP-007, LCM-013 |
| F9 | Gateway to the console | gateway dies with a key held | commands stop | rover stops after 0.5 s | console shows it | time-out of the driver | CON-006, DRV-006 |
| F10 | Base controller | fails with the motors on | no response to any line | rover runs until the battery switch is opened | none in software | none: residual risk, chapter 7 | - |

## 6. Single points of failure and common cause

| Item | Why it is single | What is left when it fails |
|---|---|---|
| Supply of the board | both processors are on the same board and rail | the time-out of the base, about 3 s |
| Microcontroller sketch | every line to the base passes through it | hardware watchdog; after the reset it starts tripped |
| UART to the base | one pair of wires | the time-out of the base |
| Firmware of the base | closes the speed loop; not ours | the battery switch |
| Router service of the board | one path between Linux and the sketch | watchdog of the sketch |

The two processors give two layers against failures of software, not against a loss of supply. The time-out of the base is the third layer and is checked on the rover at every verification campaign.

## 7. Stopping distances and residual risks

| Case | Time to zero command at the base | Distance at 0.5 m/s |
|---|---|---|
| Commander lost (H-02) | 0.5 s time-out plus up to 0.1 s to the next line | about 0.3 m |
| Linux stalled (H-05) | 1.0 s watchdog | about 0.5 m |
| Board without supply (H-11) | about 3 s, time-out of the base | about 1.5 m |

Residual risks, accepted by Alessandro Pistella on 2026-11-27 for the work on the private network of the bench:

| Risk | Statement | Condition |
|---|---|---|
| No independent stop | every stop depends on software on one board; the battery switch is on the moving rover and is not a safe means of stopping | accepted for a platform of 2 kg at 0.5 m/s; the rover is lifted by its cover, never stopped by reaching for the switch; a hardware stop is recorded as candidate requirement CAND-ELE-01 for the electronics |
| H-12, open network | anyone on the network of the bench can command the rover | to be closed, with access control of ROS 2, before the rover runs on a network that is not private |
| F10, base controller | a failure of the base with the motors on is not covered by software | accepted; covered by the first risk |
| Hardware watchdog | if the core does not offer it (SAF-020, TBC), a hang of the sketch leaves only the time-out of the base | to be closed at the check of the core |

## 8. Checks

Every requirement named in chapters 4 and 5 is verified by test or by a demonstration on the rover (BJ-VVP-001). The stop latch (H-04), the watchdog (H-05), the time-out of motion lines and the time-out of the base are demonstrated on the real rover with the tracks off the ground, with the recording kept as evidence, before any run on the ground.
