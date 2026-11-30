# BJ-SRS-001 Software Requirements Specification

| Field | Value |
|---|---|
| Document | BJ-SRS-001 |
| Title | Blackjack Rover - Software Requirements Specification of the base and console software |
| Revision | 1.2.5 |
| Date | 2026-11-30 |
| Status | APPROVED, baseline |
| Prepared by | AI agent of the project, on the direction of Alessandro Pistella |
| Approved by | Alessandro Pistella, 2026-11-28, with the corrections of the independent review BJ-RVW-001 applied on his delegation |
| Reference standard | ISO/IEC/IEEE 29148, requirements engineering (structure and wording of requirements) |

## Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1.0 | 2026-11-27 | First issue, for the requirements review |
| 0.2.0 | 2026-11-27 | Answers of the owner at the requirements review: safety values accepted as starting values, battery thresholds left open |
| 1.0.0 | 2026-11-28 | Baseline. Corrections of the independent review BJ-RVW-001: authority and start value of the stop latch, repeated stop on time-out and on lost link, monotonic time, symmetric lifecycle, limits on the tracks, allow-list in the sketch, fusion and deployment requirements, state model and assumptions added, process requirements moved to BJ-SDP-001, compound requirements split |
| 1.0.1 | 2026-11-28 | Table 7.2: CON-003 added to the row of S4, an omission found by the traceability tool at its first run; the sentence on what the tool checks made exact. No requirement changed |
| 1.1.0 | 2026-11-28 | Offset of the gyroscope at rest: ODO-018 to ODO-021 added after the bench of 28 November (the fused heading grew by 20 degrees per minute with the rover still). ODO-008 names the offset. No other requirement changed |
| 1.2.0 | 2026-11-28 | Command by a gamepad: chapter 6.12 (PAD-001 to PAD-016) and DRV-014, after decision D-129 of the owner; CON-012, attitude shown by the page in mode ROS. No other requirement changed |
| 1.2.1 | 2026-11-28 | Angular hard limit from 2.0 to 5.8 rad/s (DRV-003, DRV-012 and, through DRV-012, SAF-018 and PAD), after decision D-132 of the owner at the bench: at 2.0 rad/s a track runs at 0.17 m/s, under the step of 0.19 m/s of the speed measure of the base, and the tracks jerk. 5.8 rad/s is a spin on the spot with both tracks at their limit of 0.50 m/s. Linear and track limits unchanged: they are the range of the base. |
| 1.2.2 | 2026-11-28 | PAD-017 added and PAD-004 changed, after decision D-134 of the owner at the bench: the arm button releases the stop latch and arms, so that the rover can be armed again from the gamepad alone. |
| 1.2.3 | 2026-11-28 | PAD-018 added, after decision D-135 of the owner at the bench: an armed gamepad left alone for 60 s is disarmed. |
| 1.2.4 | 2026-11-30 | Clarify assumption A4 to match the existing console clock-offset implementation and BJ-ICD-001 chapter 6; update the count to 149 software requirements, including PAD-017 and PAD-018. No requirement, algorithm or acceptance threshold changed. |
| 1.2.5 | 2026-11-30 | LCM-003: state-query requests expire after 2 s and polling resumes after a lost reply; stale callbacks cannot replace newer observations. Added after the public/private CI launch investigation. |

## 1. Purpose and scope

This document states what the software of the Blackjack Rover must do to command the rover base, to report its motion and its health, to stay safe when something fails, and to let an operator drive and observe the robot through ROS 2. It covers the software on the two processors of the Arduino VENTUNO Q (Linux side and microcontroller) and the console page. It is the source of every test: a behaviour that is not written here is not tested and is not claimed.

Out of scope of this revision: mapping, navigation, inference on the NPU, RTK positioning (REQ-SW-003 to REQ-SW-005). They build on the interfaces defined here.

## 2. References

| Id | Document |
|---|---|
| BJ-REQ-001 | Requirements of the rover, project record, not part of the public edition (parents of this document) |
| BJ-CON-001 | Concept of operations (scenarios S1 to S9) |
| BJ-ICD-001 | Interface control document (names, types, units, factors, parameters) |
| BJ-HAZ-001 | Hazard analysis and software FMEA (hazards H-nn) |
| BJ-SDP-001 | Software development plan (process requirements, quality gate) |
| BJ-VVP-001 | Verification and validation plan |
| BJ-RVW-001 | Record of the requirements review |
| EV-1 | bench record of 2026-11-27, project record, bench record |
| EV-2 | bench records of 2026-11-28 (gyroscope at rest, console page), project records |
| EV-3 | bench record of the gamepad of 2026-11-28, project record, bench record |
| DEC | decision register of the project, decisions D-nnn; the ones cited here are summarised in annex A |
| REP 103, REP 105 | ROS units and frames |

BJ-SAD-001, the software architecture description, follows this document and is not a source of it.

## 3. Definitions

| Term | Meaning |
|---|---|
| Base | the Waveshare UGV02 with its driver board, firmware 0.96 |
| Link | the route from the Linux side to the base: router, microcontroller sketch, UART |
| Link owner | the one process that provides the router methods of the link at a given time: the console application (DIRECT) or the hardware process (ROS) |
| Hardware process | the one ROS 2 process that hosts the nodes `base_driver` and `mcu` and owns the link in ROS operation |
| Machine | a class that owns one physical object or one channel and follows the state model of chapter 4 |
| Stop latch | the state, held by the microcontroller sketch, in which the robot refuses motion until an operator releases it. The project calls it emergency. It is a software function: it is not an emergency stop in the sense of ISO 13850 |
| Command in force | the last valid velocity command, or zero speed after a time-out |
| At rest | command in force zero and both reported track speeds zero for 0.5 s |
| Operational | the managed nodes are active, the nodes of BJ-ICD-001 chapter 3.6 are alive, and the base driver receives feedback |

## 4. State model

Every machine, on both processors, has the same common states; own states lie between them.

| Number | Name | Meaning | Leaves by |
|---|---|---|---|
| 0 | INIT | resources released, counters reset | itself, to SETUP |
| 10 | SETUP | takes its resources | itself |
| 11 to 19 | `WAIT_FOR_...` and configuration | preconditions | itself |
| 20 | IDLE | ready | events |
| 30 to 8990 | own states, ten apart | work | itself |
| 9000 | EMERGENCY | the stop latch is set; the machine holds its safe action | release of the latch, to INIT |
| 99999 | ERROR | counts the error, waits the retry interval | itself, to INIT, or to FAILURE when the retries are used up |
| 10000 | FAILURE | retries used up; the machine waits | itself after its restart time, or a restart request |

FAILURE is a state of one machine and clears itself. LOCKOUT is the condition of the supervisor after repeated recoveries and needs an operator (LCM-004).

## 5. Conventions and assumptions

- Every requirement has one "shall", an identifier `BJ-SRS-<area>-<nnn>` and never changes meaning under the same identifier. A withdrawn identifier is not reused.
- Parent: requirement of BJ-REQ-001, hazard of BJ-HAZ-001, scenario of BJ-CON-001, bench record or decision. Annex A gives one line for every decision cited.
- Verification method (V): T automatic test, A analysis, I inspection, D demonstration on the rover with a recorded result.
- Values marked TBC are starting values to be confirmed by measurement; chapter 8 lists them.
- Time: every time-out, age and period is measured on a monotonic clock, at the points named in the requirement.

Assumptions and dependencies:

| # | Assumption |
|---|---|
| A1 | The base runs firmware 0.96 and behaves as recorded in EV-1: feedback every 50 ms on request, own time-out of about 3 s, stop not latched |
| A2 | The router of the board gives a method to one provider at a time (EV-1) |
| A3 | The rover runs on the private network of the bench; one rover per DDS domain |
| A4 | Stamped velocity commands use the board's time basis. External publishers must provide compatible timestamps. The console estimates the offset from timestamps received from the board and stamps its commands with that estimate; before the first board timestamp it sends no velocity command (BJ-ICD-001 chapter 6). |
| A5 | The two processors share the board and its supply: a loss of supply resets both (BJ-HAZ-001 chapter 6) |

## 6. Requirements

### 6.1 Link to the base (LNK)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-LNK-001 | The software shall exchange text lines with the base through the microcontroller `Serial1` at 115200 baud, 8N1, and through the router of the board. | D-105 | D |
| BJ-SRS-LNK-002 | The software shall request the router methods of the link only when it is to become the link owner, treating a refusal by the router as link not owned. | H-08, EV-1 | T |
| BJ-SRS-LNK-003 | The link owner shall release the router methods of the link before another process takes them. | H-08 | T |
| BJ-SRS-LNK-004 | A line from the base that is not valid JSON, or longer than 512 characters, shall be discarded and counted, without stopping the processing of the following lines. | H-06 | T |
| BJ-SRS-LNK-005 | The driver shall configure the base at every entry to its set-up: echo off, continuous feedback on, feedback interval 50 ms. | REQ-SW-002 | T |
| BJ-SRS-LNK-006 | The driver shall declare the link lost when no valid feedback line has arrived for 1.0 s. | H-02 | T |
| BJ-SRS-LNK-007 | After a lost link the driver shall try to configure the link again 3 times at intervals of 2.0 s before it enters FAILURE. | D-116, D-118 | T |
| BJ-SRS-LNK-008 | Every line received from the base and every line sent to it shall be published, with direction and time of reception, on a ROS topic. | D-104, S8 | T |
| BJ-SRS-LNK-009 | The software shall count, at the sketch and at the link owner: lines and bytes received from the base, lines sent, lines dropped, lines discarded as invalid. | H-06 | T |
| BJ-SRS-LNK-010 | A take-over of the link shall complete within 3 s from the release by the previous owner. | H-08, S7 | T, D |
| BJ-SRS-LNK-011 | A feedback line that lacks a field of BJ-ICD-001 chapter 4.2, or carries it with another type, shall be discarded and counted. | H-06, A1 | T |
| BJ-SRS-LNK-012 | From the moment the link is declared lost until feedback returns or the machine enters FAILURE, the driver shall send the stop command of the base at 2 Hz. | H-02, EV-1 | T |
| BJ-SRS-LNK-013 | A driver machine in FAILURE shall restart from INIT after 5.0 s. | D-116 | T |
| BJ-SRS-LNK-014 | The driver shall report a lost link in the state of its machine and in the diagnostics within 0.2 s of declaring it. | H-02 | T |

### 6.2 Motion commands (DRV)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-DRV-001 | The driver shall accept velocity commands as `geometry_msgs/msg/TwistStamped` on `cmd_vel`: linear x in m/s, angular z in rad/s, in the frame of the rover body. | REQ-SW-002, REP 103 | T |
| BJ-SRS-DRV-002 | A parameter read at configuration shall select `geometry_msgs/msg/Twist` on `cmd_vel` in place of the stamped type. | D-120 | T |
| BJ-SRS-DRV-003 | The driver shall scale linear and angular speed of a command by one common factor, so that the linear speed does not exceed 0.50 m/s, the angular speed 5.8 rad/s and the speed of either track 0.50 m/s (TBC). | H-01 | T |
| BJ-SRS-DRV-004 | A command with a value that is not finite, or with a linear y, linear z, angular x or angular y different from zero, shall be refused and counted. | H-01 | T |
| BJ-SRS-DRV-005 | A stamped command whose stamp differs from the time of the driver by more than 0.5 s, in the past or in the future, shall be refused and counted. | H-03, A4 | T |
| BJ-SRS-DRV-006 | When no valid command has been received for 0.5 s, the driver shall replace the command in force with zero speed. | H-02, S3 | T |
| BJ-SRS-DRV-007 | While active and owning the link, the driver shall send the command in force, zero included, to the base at 10 Hz +-10 %. | H-02, EV-1 | T |
| BJ-SRS-DRV-008 | The time from the reception of a valid command by the driver to the hand-over of its line to the router shall not exceed 50 ms at the 95th percentile, over 1000 commands at 10 Hz with the system operational (TBC). | H-03 | T, D |
| BJ-SRS-DRV-009 | The driver shall send no command other than zero speed and the stop command of the base while it is not active, while the link is lost, while the stop latch is set or unknown, or while the battery lock of DIA-006 holds. | H-01, H-04, H-11 | T |
| BJ-SRS-DRV-010 | On deactivation, on shutdown, on error and before releasing the link, the driver shall send zero speed to the base. | H-08, H-09 | T |
| BJ-SRS-DRV-011 | A refused command shall not refresh the time-out of DRV-006. | H-03 | T |
| BJ-SRS-DRV-012 | The speed limits shall be parameters read at configuration, refused above the hard limits 0.50 m/s, 5.8 rad/s and 0.50 m/s per track, and not changeable while the driver is active. | H-01 | T |
| BJ-SRS-DRV-013 | The driver shall log every refusal of a command, at most once per second for each cause. | H-13 | T |
| BJ-SRS-DRV-014 | While the gamepad is armed the driver shall refuse every velocity command that does not come from the gamepad, with the cause counted and logged as for the other refusals. The authority shall end when the gamepad is disarmed, and also when the gamepad has offered no command for the time-out of the command (DRV-006). | D-129, H-15 | T, D |

### 6.3 Odometry and sensors (ODO)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-ODO-001 | The driver shall publish, for every valid feedback line, the raw motion data of the base: travel of each side in metres and in counts, reported speed of each side in m/s. | D-120 | T |
| BJ-SRS-ODO-002 | The driver shall publish the pose and twist of the rover computed from the travel of the two sides as `nav_msgs/msg/Odometry` on `odometry/wheel`, frame `odom`, child frame `base_footprint`, for every valid feedback line. | REQ-SW-002, REP 105 | T |
| BJ-SRS-ODO-003 | The conversion of the odometer counts shall be 0.01 m per count, with the effective track width as a parameter of default 0.172 m (TBC). | D-119, EV-1, H-06 | T |
| BJ-SRS-ODO-004 | The twist of `odometry/wheel` shall be computed from the travel of the two sides over a sliding window of 0.2 s, not from the speed reported by the base. | EV-1 | T |
| BJ-SRS-ODO-005 | `odometry/wheel` shall carry a twist covariance set by parameters and a pose covariance that grows with the distance travelled, by a parameter in m^2 per metre and rad^2 per metre. | REQ-SW-003 | T |
| BJ-SRS-ODO-006 | A change of an odometer larger than twice the track speed limit times the time since the previous accepted line, plus 2 counts, shall not be integrated, but counted and taken as the new reference. | H-06 | T |
| BJ-SRS-ODO-007 | The driver shall publish the two tracks as joints on `joint_states`: position in rad from the travel and a drive wheel diameter of 0.080 m (parameter, TBC), velocity in rad/s. | D-120 | T |
| BJ-SRS-ODO-008 | The driver shall publish acceleration and angular rate as `sensor_msgs/msg/Imu` on `imu/data_raw`, frame `imu_link`, with the factors of BJ-ICD-001, the offset of ODO-018 removed from the angular rate, and the orientation marked as not provided. | REQ-SW-002, EV-1 | T |
| BJ-SRS-ODO-009 | The driver shall publish the magnetic field as `sensor_msgs/msg/MagneticField` on `imu/mag`, in tesla. | D-120, EV-1 | T |
| BJ-SRS-ODO-010 | The driver shall ask the base for its orientation quaternion at 5 Hz and publish it on `imu/base_orientation`, for diagnosis only. | D-120, EV-1 | T |
| BJ-SRS-ODO-011 | The system shall publish a fused odometry on `odometry/filtered`, computed in the plane from the linear speed and yaw rate of `odometry/wheel` and from the yaw rate of `imu/data_raw`. | REQ-SW-003, EV-1 | T |
| BJ-SRS-ODO-012 | Every transform of BJ-ICD-001 chapter 3.4 shall have exactly one publisher. | REP 105 | T |
| BJ-SRS-ODO-013 | Every message of this chapter shall be stamped with the time at which its feedback line was received by the link owner. | REQ-SW-003 | T |
| BJ-SRS-ODO-014 | The driver shall offer a service that sets the pose of `odometry/wheel` back to the origin. | D-104 | T |
| BJ-SRS-ODO-015 | The driver shall publish the battery voltage as `sensor_msgs/msg/BatteryState` on `battery_state`, 0.01 V per count, with the fields the base does not measure marked as unknown. | REQ-SW-002, H-11 | T |
| BJ-SRS-ODO-016 | The fused odometry shall be within 3 % of the distance over 2 m straight, and within 10 degrees of heading after one turn of 360 degrees in place, on the reference surface (TBC). | REQ-SW-003, H-06 | D |
| BJ-SRS-ODO-017 | The magnetometer and `imu/base_orientation` shall not be used by the fusion. | H-06 | T, I |
| BJ-SRS-ODO-018 | While the rover is at rest the driver shall estimate the offset of the gyroscope as the mean of its readings over a window of 2.0 s, and shall subtract the last accepted estimate from the angular rate of `imu/data_raw`. At rest means that the command in force is zero and that neither odometer has changed for 0.5 s. A window is accepted only if the readings of each axis stay within 0.20 rad/s of each other and the mean of each axis is within 0.05 rad/s of zero. After the first, each accepted window shall move the estimate by one fifth of its difference from it. The first estimate and every later change larger than 0.005 rad/s on an axis since the last one logged shall be logged. All values are parameters. | EV-2 | T |
| BJ-SRS-ODO-019 | With the rover at rest, after the first accepted estimate, the heading of `odometry/filtered` shall not change by more than 1.0 degree in 60 s. | EV-2, REQ-SW-003 | T, D |
| BJ-SRS-ODO-020 | While the rover is at rest and an estimate exists, an angular rate that, once the offset is removed, stays on its axis within one and a half times the largest departure from the mean seen in the last accepted window shall be published as zero: at rest the noise of the gyroscope shall not be integrated into the attitude. A larger rate, as when the rover is moved by hand, shall be published as read. | EV-2 | T, D |
| BJ-SRS-ODO-021 | The driver shall take a level reference of the accelerometer from the mean of its readings over the first window of 2.0 s at rest after its start, and again whenever a service asks for it: the means of x and y are then subtracted from every reading and z is scaled so that its mean is standard gravity. The reference assumes that the rover stands level when it is taken; it shall therefore not be renewed by itself at later stops. A window whose mean of z is more than 10 % away from standard gravity, or whose readings spread more than 0.5 m/s^2 on an axis, shall be refused. Taking and refusing shall be logged. | owner, EV-2 | T, D |

### 6.4 Stop latch and watchdogs (SAF)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-SAF-001 | The robot shall have one stop latch for the whole software, held by the microcontroller sketch, which is its authority. | D-118, H-04 | T |
| BJ-SRS-SAF-002 | The state of the stop latch shall be published as a latched `std_msgs/msg/Bool` from the status of the sketch. | H-04 | T |
| BJ-SRS-SAF-003 | When the stop latch is set, the driver shall hand the stop command of the base to the router within 100 ms of learning it, measured at the driver. | H-04 | T, D |
| BJ-SRS-SAF-004 | From the setting of the stop latch until its release, the link owner shall send no motion command to the base. | H-04, EV-1 | T, D |
| BJ-SRS-SAF-005 | While the stop latch is set or the watchdog is tripped, the sketch shall relay to the base only the lines of the allow-list of BJ-ICD-001 chapter 4.1, and count the others. | H-04, H-05 | T, D |
| BJ-SRS-SAF-006 | The stop latch shall be released only by an explicit release request received by the sketch. | H-04 | T |
| BJ-SRS-SAF-007 | On release of the stop latch, the machines that stopped shall restart from INIT. | D-118, H-04 | T |
| BJ-SRS-SAF-008 | The link owner shall send an alive message to the sketch at 5 Hz, from the execution context that forwards the commands. | H-05 | T |
| BJ-SRS-SAF-009 | When the sketch has received no alive message for 1.0 s, it shall trip its watchdog and send zero speed to the base every 0.5 s until alive messages return. | H-05, D-125 | T, D |
| BJ-SRS-SAF-010 | The sketch shall relay the stop command and the reset command of the base in every state. | H-04 | T |
| BJ-SRS-SAF-011 | The driver shall start with zero speed as command in force, using no command received before its activation. | H-09 | T |
| BJ-SRS-SAF-012 | The console shall send a stop when a drive key is released and when the page loses focus, and attempt it when the page is closed. | H-07, S3 | T, D |
| BJ-SRS-SAF-013 | Every topic and service shall live in a namespace chosen at start (default `blackjack`), which the console shows as the namespace it commands. | H-10 | T |
| BJ-SRS-SAF-014 | While the stop latch is set, the driver shall repeat the stop command of the base every 0.5 s. | H-04, EV-1 | T, D |
| BJ-SRS-SAF-015 | Every holder of a copy of the stop latch on the Linux side shall take it as set until it has read it from the status of the sketch, and when that status is older than 1.0 s. | H-04, H-14 | T |
| BJ-SRS-SAF-016 | After a reset of the microcontroller the sketch shall start with the watchdog tripped, sending zero speed to the base before relaying any line. | H-05, H-14 | T, D |
| BJ-SRS-SAF-017 | The first motion command after a release of the stop latch shall be preceded by the reset command of the base. | D-118 | T |
| BJ-SRS-SAF-018 | The sketch shall limit linear and angular speed of a velocity line to the hard limits of DRV-012 before relaying it. | H-01 | T |
| BJ-SRS-SAF-019 | When the last motion line relayed was not zero and no motion line has followed for 1.0 s, the sketch shall send zero speed to the base. | H-02, H-05 | T, D |
| BJ-SRS-SAF-020 | The sketch shall enable the hardware watchdog of the microcontroller, with a period of at most 2 s (TBC, availability in the core to be confirmed). | H-14 | D |
| BJ-SRS-SAF-021 | The sketch shall report every trip of its watchdog, with a counter, in its status. | H-05 | T |
| BJ-SRS-SAF-022 | The stop latch shall be set and released through two separate ROS services and from the console. | H-04 | T |

### 6.5 Logging (LOG)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-LOG-001 | Every log line of a machine shall carry four fields: timestamp, module, state of the module, message. | D-102 | T |
| BJ-SRS-LOG-002 | Every log line shall be published on `/rosout` through the ROS logger of its node. | D-120, S8 | T |
| BJ-SRS-LOG-003 | Every log line shall also be published on `log` with the four fields apart, the level and the reason number, so that a subscriber filters by module and state without parsing text. | D-120, D-118 | T |
| BJ-SRS-LOG-004 | Each publisher of `log` shall keep its last 1000 lines for subscribers that join later. | D-120, S8 | T |
| BJ-SRS-LOG-005 | The log lines of the sketch shall reach `/rosout` and `log` with their own module name, stamped at reception on the Linux side and carrying the uptime of the sketch in a separate field. | D-109 | T |
| BJ-SRS-LOG-006 | Every state change of every machine shall produce one log line with the old state, the new state and, when given, the reason. | D-110, D-118 | T |
| BJ-SRS-LOG-007 | A log line shall be written before every call to an external library that may wait. | D-109 | I |
| BJ-SRS-LOG-008 | Logging shall not delay a machine: lines that the queue in front of the publisher cannot take are dropped and counted. | H-13 | T |

### 6.6 State and diagnostics (DIA)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-DIA-001 | The state of every machine (number, name, lifecycle correspondence, time in the state, error count, last error with its reason) shall be published at 2 Hz and at every change. | D-110, D-117, D-118 | T |
| BJ-SRS-DIA-002 | The system shall publish `/diagnostics` at 1 Hz with: link rate, lost, dropped and invalid lines, log lines dropped, battery voltage, state of every machine, age of the last command, state of the stop latch. | REQ-SW-002, H-13 | T |
| BJ-SRS-DIA-003 | The link diagnostic shall be WARN when the feedback rate leaves 20 Hz +-20 % and ERROR when the link is lost. | H-02 | T |
| BJ-SRS-DIA-004 | The battery diagnostic shall be WARN below 10.5 V and ERROR below 9.9 V, both thresholds being parameters (TBC). | H-11 | T |
| BJ-SRS-DIA-005 | The status of the sketch (firmware version, uptime, counters of BJ-SRS-LNK-009, state of the stop latch and of the watchdog, states of its machines) shall be published at 1 Hz. | D-104 | T |
| BJ-SRS-DIA-006 | When the battery voltage has been below the ERROR threshold for 5 s, the driver shall hold a battery lock, released when the voltage has been above the WARN threshold for 5 s. | H-11 | T |

### 6.7 Life cycle and resilience (LCM)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-LCM-001 | The nodes `base_driver` and `mcu` shall be ROS 2 managed nodes. | D-120 | T |
| BJ-SRS-LCM-002 | Configure shall read the parameters and create the machines, without taking the link. | D-118 | T |
| BJ-SRS-LCM-003 | A supervisor shall bring the managed nodes to active at start, `mcu` before `base_driver`, without operator action. A state-query request with no reply shall expire after 2 s and be polled again; a reply from an expired request shall not replace a newer state or request. | H-09, S1 | T |
| BJ-SRS-LCM-004 | When a managed node leaves the active state without a request, the supervisor shall bring it back to active at most 3 times in 60 s, entering LOCKOUT after that until an operator releases it. | D-118 | T |
| BJ-SRS-LCM-005 | When the hardware process dies, it shall be started again automatically, the system being operational again within 20 s (TBC). | H-05 | D |
| BJ-SRS-LCM-006 | The system shall be operational within 30 s from the start of the container, with the image already on the board (TBC). | REQ-SW-006, S1 | D |
| BJ-SRS-LCM-007 | A ROS service shall restart from INIT the machines in FAILURE and release the LOCKOUT of the supervisor. | D-116 | T |
| BJ-SRS-LCM-008 | Every machine shall report the ROS 2 lifecycle state that corresponds to its own state. | D-118 | T |
| BJ-SRS-LCM-009 | Activate shall take the link and start the machines. | D-118, H-08 | T |
| BJ-SRS-LCM-010 | Deactivate, shutdown and error shall stop the machines after DRV-010 and release the link. | D-118, H-08 | T |
| BJ-SRS-LCM-011 | Cleanup shall destroy the machines. | D-118 | T |
| BJ-SRS-LCM-012 | The supervisor shall offer services to release the link (deactivate the hardware nodes and keep them inactive) and to take it again. | H-08, S7 | T |
| BJ-SRS-LCM-013 | The container shall start at the start of the board and restart after a failure, by its restart policy. | S1, H-05 | D |

### 6.8 LED matrix (MCU)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-MCU-001 | A ROS service shall select the animation of the LED matrix among: off, solid, scan, pulse, rain, radar, link. | D-104 | T |
| BJ-SRS-MCU-002 | A ROS service shall set the brightness of the matrix from 0 to 7. | D-104 | T |
| BJ-SRS-MCU-003 | While the stop latch is set the matrix shall blink as a whole at 2 Hz, whatever animation was selected. | D-118, S4 | T, D |
| BJ-SRS-MCU-004 | Animation pulse shall vary between 40 % and 100 % of the selected brightness in at least 64 steps between two levels of the driver, with a frame at most every 20 ms. | owner, 2026-11-27 | T |

### 6.9 Console and gateway (CON)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-CON-001 | The console shall have two modes: DIRECT, in which it is the link owner, and ROS, in which it commands and observes the robot through ROS only. | D-104 | T |
| BJ-SRS-CON-002 | A WebSocket gateway shall expose to the console the topics and services of BJ-ICD-001 chapter 3, and no other. | D-120, H-12 | T |
| BJ-SRS-CON-003 | In mode ROS the console shall send velocity commands, set and release the stop latch, select animation and brightness, reset the odometry and restart failed machines, through the interfaces of BJ-ICD-001. | D-120, S2, S4 | T, D |
| BJ-SRS-CON-004 | In mode ROS the console shall show: telemetry by domain, every odometry, state of every machine, raw link, log lines. | D-104, D-120 | T, D |
| BJ-SRS-CON-005 | The console shall refuse a change of mode, with a message, while the rover is not at rest. | H-08, S7 | T |
| BJ-SRS-CON-006 | The console shall show when the gateway is not reachable, sending no command while it is not. | H-07 | T |
| BJ-SRS-CON-007 | The page shall work with no access to the Internet. | D-104 | I |
| BJ-SRS-CON-008 | The communication of the console with the gateway shall follow QLT-002. | D-103 | T, I |
| BJ-SRS-CON-009 | While a drive control is held, the console shall publish the velocity command at 10 Hz +-20 %. | H-02, S2 | T |
| BJ-SRS-CON-010 | Before releasing the link in a change of mode, the console shall send zero speed to the base. | H-08 | T |
| BJ-SRS-CON-011 | In mode DIRECT the console shall meet SAF-004, SAF-008, SAF-014 and SAF-015 as link owner. | H-04, H-05 | T |
| BJ-SRS-CON-012 | In mode ROS the page shall show roll and pitch of the rover from the orientation computed by the base (`imu/base_orientation`), smoothed for the display by one seventh of the difference at every message, so that the view of the rover does not shake at rest. The values of the topics are not changed. | EV-2, owner | T, D |

### 6.10 Deployment (DEP)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-DEP-001 | The ROS 2 system shall run in a container built from the official ROS 2 Jazzy base image for arm64, identified by digest. | REQ-SW-001, D-100 | I |
| BJ-SRS-DEP-002 | Nothing shall be installed on the host: the image of the board stays as supplied. | D-100 | I |
| BJ-SRS-DEP-003 | The processes in the container shall run as a user that is not root, with a read-only root file system and the writable mounts of BJ-ICD-001 chapter 8. | REQ-SW-006 | T, I |
| BJ-SRS-DEP-004 | The middleware, the DDS domain and the discovery range shall be set by environment variables, with Fast DDS as the default middleware. | D-120 | I |
| BJ-SRS-DEP-005 | The same image shall run on a development machine with a simulated base in place of the link. | D-100, S9 | T |
| BJ-SRS-DEP-006 | One command shall start the whole system and one command stop it. | REQ-SW-006 | D |
| BJ-SRS-DEP-007 | The container shall declare a health check that fails when the system is not operational. | H-05 | T |
| BJ-SRS-DEP-010 | The containers of the system shall see each other through the settings of BJ-ICD-001 chapter 8 (host network, host IPC, router socket and its group). | EV-1 | T, D |
| BJ-SRS-DEP-011 | The topics of BJ-ICD-001 chapter 3 shall be readable from a second host on the network of the bench with the documented settings (TBC). | S8, EV-1 | D |
| BJ-SRS-DEP-012 | A recording profile shall capture the topics of BJ-ICD-001 chapter 3.1 of a run with one command. | S8, H-06 | D |
| BJ-SRS-DEP-013 | The hardware process shall use at most 15 % of one core and 150 MB of memory, averaged over 60 s with the system operational (TBC). | REQ-SW-004 | D |

DEP-008 and DEP-009 are withdrawn from this document: they are process requirements and live in BJ-SDP-001 chapter 10.

### 6.11 Design constraints (QLT)

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-QLT-001 | The folders `core`, `channels`, `machines` and `models` of `blackjack_base` shall import nothing from ROS, so that the machines run and are tested without it. | D-103, S9 | T |
| BJ-SRS-QLT-002 | The code of the project shall contain no sleep and no wait without a time limit: a call that can wait carries a time limit of at most 20 ms (TBC) or is a call to an external library covered by LOG-007. | D-103, D-109 | T, I |
| BJ-SRS-QLT-003 | Every class that owns a physical object or a channel shall be a state machine with the state model of chapter 4. | D-103 | T |
| BJ-SRS-QLT-004 | The state of a machine shall change only through its state-change function, and only along its declared transitions. | D-110, D-118 | T |
| BJ-SRS-QLT-005 | The states, transitions and reasons of every machine, on both processors, shall be defined in one file, from which the header of the sketch is generated. | D-108 | T |
| BJ-SRS-QLT-011 | The logic of the sketch that holds the stop latch, the watchdog, the allow-list and the limits shall be code with no dependency on the hardware, built and tested on a host. | H-04, H-05 | T, I |

QLT-006 to QLT-010 are withdrawn from this document: they are process requirements and live in BJ-SDP-001 chapters 8 to 10.

### 6.12 Gamepad (PAD)

The gamepad is a USB game controller plugged into the board, read by the hardware process. It is a second way to command the rover, beside the console. Buttons and axes are numbered as the joystick interface of Linux numbers them; the numbers below are the defaults of the parameters, measured on the controller of the owner (EV-3).

| Id | Requirement | Parent | V |
|---|---|---|---|
| BJ-SRS-PAD-001 | The hardware process shall read the gamepad from the joystick device of Linux given by a parameter (default `/dev/input/js0`), without ever waiting for it. | D-129, D-103 | T |
| BJ-SRS-PAD-002 | The absence of the gamepad shall not be an error: the system shall start and run without it, shall look for the device again every 2.0 s, and shall use it as soon as it appears. | D-129 | T, D |
| BJ-SRS-PAD-003 | The gamepad shall be either disarmed or armed. It shall be disarmed at the start, whenever its device appears, and after every stop latch. | D-129, H-15 | T |
| BJ-SRS-PAD-004 | A press of the arm button (default 11, START) while disarmed shall arm the gamepad only if the left stick is at rest; otherwise the press shall be refused and logged. A press while the stop latch is set is the subject of PAD-017. A press while armed shall disarm it. | D-129, H-15 | T, D |
| BJ-SRS-PAD-005 | While armed, the gamepad shall offer to the driver, at every pass and at least 10 times a second, a velocity command taken from the left stick: linear speed from its vertical axis (default 1, forward when pushed away from the user), angular speed from its horizontal axis (default 0, to the left when pushed to the left). | D-129 | T, D |
| BJ-SRS-PAD-006 | The command shall be proportional to the deflection of the stick: zero inside a dead zone (default 0.30 of the travel: the owner asked for a wide one, 0.25, for a cheap controller with plenty of travel, and the stick of the bench rests at 0.24 on one axis), then rising in a straight line to the largest speeds (defaults 0.50 m/s and 2.0 rad/s) at the end of the travel. | D-129 | T |
| BJ-SRS-PAD-007 | While disarmed the gamepad shall offer no command, whatever the position of the stick. | D-129, H-15 | T, D |
| BJ-SRS-PAD-008 | At the moment it is disarmed, for whatever cause, the gamepad shall offer one command of zero speed. | D-129, H-15 | T |
| BJ-SRS-PAD-009 | A press of the stop button (default 10, SELECT: chosen by the owner because B is pressed too easily by mistake), armed or disarmed, shall ask for the stop latch and disarm the gamepad. The gamepad shall not be able to release the stop latch. | D-130, H-15 | T, D |
| BJ-SRS-PAD-010 | If the device cannot be read any more while the gamepad is armed, the gamepad shall be disarmed at once. | H-15 | T, D |
| BJ-SRS-PAD-011 | While armed, the gamepad shall be disarmed if no event has come from the device for a time given by a parameter (default 0 s: check off), for controllers that report nothing when their radio link is lost. | H-15 | T |
| BJ-SRS-PAD-012 | When the gamepad is disarmed with its device present the LED matrix shall show animation pulse; when it is armed the matrix shall show animation solid at the highest brightness. The matrix shall be asked only when the state changes. | D-129 | T, D |
| BJ-SRS-PAD-013 | The gamepad shall be a state machine of the state model of chapter 4, shown with the other machines on `machine_states`, and shall log every arming, disarming and refusal with its cause. | D-103, D-118 | T |
| BJ-SRS-PAD-014 | The numbers of the buttons and axes, their directions, the dead zone and the largest speeds shall be parameters; largest speeds beyond the hard limits of DRV-008 shall be refused at configuration. | D-129 | T |
| BJ-SRS-PAD-015 | The state of the gamepad (present, armed) shall be published on `gamepad/state` at every change and at least once a second. | D-129 | T |
| BJ-SRS-PAD-016 | Every refusal to arm shall be shown by a red lamp of the board given by a parameter: 5 flashes of 0.5 s, 0.5 s apart, without ever waiting. A missing lamp, or one that cannot be written, shall not stop the gamepad. | D-131 | T, D |
| BJ-SRS-PAD-017 | While the stop latch is set, a press of the arm button with the left stick at rest shall ask for the release of the stop latch, whoever set it. If the latch is reported released within 2.0 s the gamepad shall arm; otherwise the press shall be refused (PAD-016) and shall arm nothing later. With the stick away from rest the press shall be refused and the latch shall not be asked to release. The device shall stay open, and be looked for, while the latch is set. | D-134, H-15 | T, D |
| BJ-SRS-PAD-018 | While armed, the gamepad shall be disarmed when the left stick has given no command for a time given by a parameter (default 60 s; 0 switches the check off), counted from the arming or from the last command. Only a deflection beyond the dead zone of PAD-006 is a command: events inside the dead zone shall not renew the time. | D-135, H-15 | T, D |

## 7. Traceability

### 7.1 To BJ-REQ-001

| Parent | Covered by |
|---|---|
| REQ-SW-001 | DEP-001, DEP-004 |
| REQ-SW-002 | LNK, DRV, ODO, DIA |
| REQ-SW-003 | ODO-005, ODO-011, ODO-013, ODO-016, ODO-019 |
| REQ-SW-004 | DEP-013 (resources left to the inference workload) |
| REQ-SW-006 | DEP-003, DEP-006, LCM-006 |

### 7.2 To the scenarios of BJ-CON-001

| Scenario | Requirements |
|---|---|
| S1 Bring-up | LCM-003, LCM-006, LCM-013, DIA-001 |
| S2 Driving through ROS | DRV-001 to DRV-008, CON-003, CON-009, ODO-001 to ODO-011 |
| S3 The operator lets go | SAF-012, DRV-006, DRV-007 |
| S4 Stop latch | SAF-001 to SAF-007, SAF-014, SAF-017, SAF-022, MCU-003, CON-003 |
| S5 Linux stalls | SAF-008, SAF-009, SAF-016, SAF-019, SAF-021, LCM-005 |
| S6 The link is lost | LNK-006, LNK-007, LNK-012, LNK-013, LNK-014, DIA-003 |
| S7 Change of mode | LNK-003, LNK-010, CON-005, CON-010, LCM-012, DRV-010 |
| S8 Remote observation | LOG-002 to LOG-004, LNK-008, DIA-001, DEP-011, DEP-012 |
| S9 Development on a desk | DEP-005, QLT-001 |

The table of hazards against requirements is in BJ-HAZ-001 chapter 4. The traceability tool of BJ-SDP-001 checks the table of hazards in both directions and, for the scenarios, that every requirement whose parent is a scenario is in the row of that scenario.

## 8. Open values (TBC)

| Requirement | Value | Closed by |
|---|---|---|
| DRV-003, DRV-006, SAF-009 | 0.50 m/s, 5.8 rad/s, 0.50 m/s per track, 0.5 s, 1.0 s | accepted by the owner on 2026-11-27 as starting values; the angular limit changed from 2.0 rad/s on 2026-11-28 because the bench showed the need (D-132) |
| DRV-008 | 50 ms at the 95th percentile | measurement on the board |
| ODO-003 | effective track width 0.172 m | ten turns in place on the reference surface against the integrated yaw |
| ODO-007 | drive wheel diameter 0.080 m | measurement on the rover |
| ODO-008, ODO-009 | gyroscope and magnetometer factors, directions and signs of the axes, pose of `imu_link`; accelerometer scale (1.033 g read at rest) | turn of known angle for the gyroscope, six positions for the accelerometer, inspection of the board for the axes |
| ODO-016 | 3 % and 10 degrees | first runs on the ground |
| DIA-004 | 10.5 V and 9.9 V | data sheet of the cells; behaviour of the VENTUNO Q at low input voltage, to be measured |
| LCM-005, LCM-006 | 20 s and 30 s | measurement on the board |
| QLT-002 | 20 ms | measurement of the router calls on the board |
| SAF-020 | hardware watchdog | check of the core `arduino:zephyr`; if not available, recorded as residual risk in BJ-HAZ-001 |
| DEP-011 | discovery from a second host | a second machine with ROS 2 on the bench network |
| DEP-013 | 15 % of one core, 150 MB | measurement on the board |

## 9. Count

149 software requirements: LNK 14, DRV 14, ODO 21, SAF 22, LOG 8, DIA 6, LCM 13, MCU 4, CON 12, DEP 11, QLT 6, PAD 18. The traceability gate also checks 7 process requirements from BJ-SDP-001, for 156 requirements in total.

## Annex A. Parents cited

| Id | One line |
|---|---|
| D-100 | ROS 2 runs in a container on the board; the image of the board stays as supplied |
| D-102 | Log format: four fields, tab separated |
| D-103 | Rules of construction: one class per machine, state machines, no blocking instruction, ticker |
| D-104 | Console as an application with a web page; double mode, direct and through ROS |
| D-105 | Route to the base: microcontroller UART and router; three wires |
| D-108 | States of every machine in one file |
| D-109 | External library calls that wait are allowed, with a log line before |
| D-110 | The state changes through one function, with exit and enter actions |
| D-116 | A machine in FAILURE restarts from INIT after 5 s |
| D-117 | Time of entry stored at every state change |
| D-118 | Declared transitions, stop latch handled in the main loop of every machine, reasons, lifecycle correspondence |
| D-119 | Wires of the link and unit of the odometers, from the bench |
| D-120 | Jazzy, Python driver, Fast DDS, every odometry published, logs on the DDS |
| D-121 | Specification first, a test for every requirement |
| D-125 | Watchdog in the sketch (the former open point OP-8), decided with this baseline |
| D-129 | Command by the gamepad: left stick, proportional; START arms and disarms; matrix pulse when disarmed, solid when armed |
| D-130 | Gamepad: the stop button is SELECT |
| D-131 | Gamepad: dead zone 0.25 asked, red lamp with 5 flashes when arming is refused |
| owner | request of Alessandro Pistella in the chat of the date given |
