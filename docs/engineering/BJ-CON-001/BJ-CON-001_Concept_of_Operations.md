# BJ-CON-001 Concept of Operations

| Field | Value |
|---|---|
| Document | BJ-CON-001 |
| Title | Blackjack Rover - Concept of operations of the base and console software |
| Revision | 1.0.0 |
| Date | 2026-11-28 |
| Status | APPROVED, baseline |
| Prepared by | AI agent of the project, on the direction of Alessandro Pistella |
| Approved by | Alessandro Pistella, 2026-11-28, with the corrections of the independent review BJ-RVW-001 applied on his delegation |
| Reference standard | ISO/IEC/IEEE 29148, concept of operations |

## Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1.0 | 2026-11-27 | First issue, for the requirements review |
| 1.0.0 | 2026-11-28 | Baseline. Corrections of the independent review BJ-RVW-001: modes separated from conditions, stop latch named for what it is, one rover per domain, wording of the needs |

## 1. Purpose

This document says who uses the software of the rover, for what, and in which situations. The functional requirements of BJ-SRS-001 are written to serve these situations.

## 2. The system

Blackjack is a tracked rover: a Waveshare UGV02 base, the Arduino VENTUNO Q as its only computer, a sheet-metal cover. The VENTUNO Q has a Linux side and a microcontroller. The base has its own controller, which closes the speed loop of the tracks and reports odometers, inertial data and battery voltage. The software described here is the layer between that base and everything that will decide where the rover goes: an operator today, the navigation stack next.

## 3. Users

| User | What they do | What they need |
|---|---|---|
| Operator | drives the rover from a browser, on the bench or on the ground | immediate response, a stop that holds until released, time-outs that do not depend on the network, a clear picture of the state |
| Developer | writes and tests the layers above (mapping, navigation, inference) | standard ROS 2 interfaces, correct units and frames, logs readable from any machine |
| Observer | follows a run from another machine on the network | logs and state on the DDS, nothing to install on the rover |
| Reviewer | reads the repository to judge the work | specification, tests traced to it, evidence of the bench |

## 4. Modes of operation

| Mode | Who owns the link to the base | Use |
|---|---|---|
| OFF | nobody | rover powered, software stopped |
| DIRECT | the console application | bench work on the base and on the link, no ROS needed |
| ROS | the ROS 2 hardware process | normal operation: commands and data through ROS 2 |

Conditions, which can hold in any mode:

| Condition | Meaning |
|---|---|
| Stop latch set (called emergency in the code) | motion refused until an operator releases it. A software function held by the microcontroller, not an emergency stop in the sense of ISO 13850 |
| FAILURE of a machine | a machine used up its retries; it restarts by itself after its restart time, the rest keeps running and reports it |
| LOCKOUT of the supervisor | repeated recoveries failed; the system waits for an operator |

## 5. Scenarios

| # | Scenario | What happens |
|---|---|---|
| S1 | Bring-up | the operator powers the rover; the container starts; the supervisor brings the nodes to active; the console shows every machine in IDLE and the feedback rate |
| S2 | Driving through ROS | the operator holds a key; the console publishes `cmd_vel` at 10 Hz; the driver limits and forwards it; the page shows the fused pose and the raw odometry |
| S3 | The operator lets go | the key is released, or the page loses focus: the console sends a stop; if the stop is lost, the driver stops the rover after 0.5 s |
| S4 | Stop latch | the operator presses the stop on the console, or any node calls its service: the sketch sets the latch and refuses motion lines, the driver stops the base and keeps it stopped, the matrix blinks; only a release brings the rover back, from INIT |
| S5 | Linux stalls | the alive messages stop: after 1.0 s the microcontroller stops the base by itself; when Linux returns the event is reported |
| S6 | The link is lost | no feedback for 1.0 s: the driver reports it, retries three times, goes to FAILURE, restarts after 5 s; the operator sees every step in the log |
| S7 | Change of mode | the operator switches DIRECT and ROS on the page while the rover is at rest: one side releases the link, the other takes it |
| S8 | Remote observation | a second machine on the network reads `/rosout`, `log`, the machine states and the odometry, without touching the rover |
| S9 | Development on a desk | the same container runs on a laptop with a simulated base; the tests and the console work with no hardware |

## 6. Environment and constraints

- Private WiFi network of the bench; the rover is not exposed to other networks.
- One rover per DDS domain. Topics and services live in a namespace; transforms and diagnostics are global, so two rovers need two domains.
- The image of the board is used as supplied; ROS 2 runs in a container.
- The base keeps its stock firmware; its behaviour is taken as measured on the bench.
- Runs on the ground are done only after the stop latch and the watchdogs have been demonstrated with the tracks off the ground.
- The rover has no independent means of stopping: it is lifted by its cover, not stopped by reaching for the battery switch (BJ-HAZ-001 chapter 7).

## 7. Outside this concept

Mapping, navigation, inference on the NPU and RTK positioning use the interfaces of this layer and are specified in their own documents.
