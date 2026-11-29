# BJ-VVP-001 Verification and Validation Plan

| Field | Value |
|---|---|
| Document | BJ-VVP-001 |
| Title | Blackjack Rover - Verification and validation of the base and console software |
| Revision | 0.2.2 |
| Date | 2026-11-28 |
| Status | DRAFT for the design review |
| Prepared by | AI agent of the project, on the direction of Alessandro Pistella |
| Approved by | Alessandro Pistella (pending, design review) |
| Reference standard | ISO/IEC/IEEE 29119, software testing (vocabulary and structure of the test documentation) |

## Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1.0 | 2026-11-28 | First issue, for the design review |
| 0.1.1 | 2026-11-28 | HIL-13 added for BJ-SRS-ODO-019 (heading at rest) |
| 0.2.0 | 2026-11-28 | HIL-13 extended to ODO-020; HIL-14 added for the gamepad (D-129) |
| 0.2.1 | 2026-11-28 | HIL-14: arm button during the stop latch (PAD-017) |
| 0.2.2 | 2026-11-28 | HIL-14: armed and left alone for 60 s (PAD-018) |

## 1. Purpose

This plan says how every requirement of BJ-SRS-001 revision 1.0.0 is verified, with what, where, and what is kept as proof.

## 2. Levels and environments

| Level | Object | Environment | Tool |
|---|---|---|---|
| L1 unit | one module: models, state machine base, log, sketch logic | host, no ROS | `pytest`; a C++ test program built with the host compiler |
| L2 component | one machine with its channel replaced by a simulated base, a simulated router or a recorded run of the real base | host, no ROS | `pytest` |
| L3 integration | the nodes together, started by the launch files, against the simulated base | the container | `launch_testing`, `pytest` |
| L4 system | the rover, tracks off the ground first | the bench | written procedures HIL-nn, results recorded |

## 3. Identification and traceability

- A test names its requirements with a marker: `@pytest.mark.req('BJ-SRS-DRV-006')`; a C++ test with a comment `// REQ: BJ-SRS-SAF-009`; a bench procedure in its header.
- `ros2_ws/tools/bj_trace.py` reads BJ-SRS-001, BJ-HAZ-001 and the tests, and writes the traceability matrix. It fails when: a requirement with method T has no test; a test names no requirement or one that does not exist; a requirement with method D has no bench procedure; the tables of hazards and of scenarios are not symmetric with the parents of the requirements.
- Requirements with method I or A are closed by a line in the verification report, with what was inspected or analysed.

## 4. Test data

| Data | Source | Use |
|---|---|---|
| Recorded runs of the real base | test vectors of 2026-11-27, six scenarios | replay in L2: conversion, odometry, time-outs, stop not latched by the base |
| Simulated base | a machine that answers like firmware 0.96, including its 3 s time-out and its stop that does not hold | L2 and L3 |
| Simulated router | one provider per method, refusal of a second one | L2 |
| Fault injection | lines lost, corrupted, truncated; counter restart; clock step; queue full; status of the sketch missing | L2 |

## 5. Coverage and static checks

Thresholds of BJ-SDP-001 chapter 12: lines and branches of the machines, of the models and of the sketch logic; lines of the nodes; every declared transition of every machine exercised, checked by a test that compares the transitions taken in the test run with the tables. Static checks of BJ-SDP-001 chapter 9. A test of structure checks that no module of the core imports ROS and that no source contains a sleep or a wait without a time limit.

## 6. Bench procedures

Each procedure has: purpose, requirements, set-up, steps, expected result with numbers, recorded result. Tracks off the ground for all of them.

| Id | Procedure | Requirements |
|---|---|---|
| HIL-01 | Link and wiring: feedback rate over 60 s, counters | LNK-001, LNK-009 |
| HIL-02 | Drive through ROS: forward, backward, turns, limits at the tracks | DRV-003, DRV-008, CON-003, CON-004 |
| HIL-03 | Commander lost: page closed and WiFi removed while driving; time to zero | DRV-006, SAF-012 |
| HIL-04 | Stop latch: set while moving, motion commands during it, restart of the container during it, release | SAF-003, SAF-004, SAF-005, SAF-014, MCU-003 |
| HIL-05 | Watchdog: hardware process stopped while moving; time to zero; trip counter | SAF-009, SAF-021, LCM-005 |
| HIL-06 | Motion-line time-out of the sketch and time-out of the base, with Linux silent | SAF-019 and the third layer of BJ-HAZ-001 |
| HIL-07 | Reset of the microcontroller while moving | SAF-016, SAF-020 |
| HIL-08 | Hand-over DIRECT and ROS, both ways, time measured | LNK-010 |
| HIL-09 | Start and restart: time to operational from the start of the container and after a kill | LCM-005, LCM-006, LCM-013, DEP-006 |
| HIL-10 | Deployment: containers see each other; second host reads the topics; recording of a run; resources | DEP-010 to DEP-013 |
| HIL-11 | Calibration: track width, gyroscope factor, accelerometer, axes of the inertial unit | open values of BJ-SRS-001 chapter 8 |
| HIL-12 | Odometry on the ground: 2 m straight, 360 degrees in place | ODO-016; only after HIL-03 to HIL-07 passed |
| HIL-13 | Heading at rest: rover still on its stand for 60 s after the first estimate of the gyroscope offset; change of the heading of `odometry/filtered`; spread of roll and pitch of `imu/data`; view of the rover in the page in mode ROS; accelerometer at rest after the level reference | ODO-019, ODO-020, ODO-021, CON-012 |
| HIL-14 | Gamepad: system started without it, then plugged; arming refused with the stick pushed, red lamp flashing 5 times; arm, drive with the left stick, matrix solid; a console command while armed is refused; disarm, matrix pulse, stick without effect; stop button; arm button during the stop latch: latch released and gamepad armed, tracks still until the stick is pushed; the same with the stick pushed: refused, red lamp; receiver unplugged while armed; armed and left alone: disarmed after 60 s, matrix back to pulse | DRV-014, PAD-002, PAD-004, PAD-005, PAD-007, PAD-009, PAD-010, PAD-012, PAD-016, PAD-017, PAD-018 |

## 7. Entry and exit criteria

| Gate | Entry | Exit |
|---|---|---|
| A work package is done | its tests were written first and name their requirements | quality gate passed; state saved; commit in the private repository |
| Test readiness review | every work package done; no open anomaly on a hazard | decision of the owner |
| Bench campaign | test readiness passed; procedures written | every procedure run, results recorded, anomalies logged |
| Acceptance | verification report issued | decision of the owner; open points listed |

## 8. Verification report

One report BJ-VVR-nnn per campaign: configuration (image digest, versions, firmware of the sketch and of the base), output of the quality gate, traceability matrix with the result of each requirement, coverage, results of the bench procedures with their recordings, anomalies opened and closed, requirements not verified with the reason.

## 9. Regression

The whole quality gate runs before every commit that changes code. The bench procedures HIL-03 to HIL-07 are run again whenever the driver machine, the sketch or the firmware of the base changes.
