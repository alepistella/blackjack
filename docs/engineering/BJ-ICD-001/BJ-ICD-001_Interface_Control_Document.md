# BJ-ICD-001 Interface Control Document

| Field | Value |
|---|---|
| Document | BJ-ICD-001 |
| Title | Blackjack Rover - Interfaces of the base and console software |
| Revision | 1.0.6 |
| Date | 2026-11-29 |
| Status | APPROVED, baseline; frozen at the design review |
| Prepared by | AI agent of the project, on the direction of Alessandro Pistella |
| Approved by | Alessandro Pistella, 2026-11-28, with the corrections of the independent review BJ-RVW-001 applied on his delegation |
| Reference | REP 103 (units), REP 105 (frames), ROS 2 topic and service name rules |

## Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1.0 | 2026-11-27 | First issue, for the requirements review |
| 0.2.0 | 2026-11-27 | Firmware of the base identified: version 0.96 |
| 1.0.0 | 2026-11-28 | Baseline. Corrections of the independent review BJ-RVW-001: stop latch served by the `mcu` node with two services, node table, parameters of the third-party nodes and fusion, covariances, allow-list of the sketch, gateway limits and stamping, container and host interface, status fields, quality of service defined |
| 1.0.1 | 2026-11-28 | Chapter 5: status of the sketch every 0.4 s in place of 1 s, so that a copy of the stop latch is never 1.0 s old by the period alone (BJ-ANM-001, ANM-007); status fields and command `alive` of firmware 0.6.0 listed; before its first zero speed the sketch relays stop and reset only. No change to the ROS interfaces |
| 1.0.2 | 2026-11-28 | Chapter 6: the gateway does not stamp messages; the console stamps `cmd_vel` with the time of the board, learnt from the stamps it receives, so that the age check also covers the WebSocket and the WiFi. Chapter 3: topic `supervisor/state`. Chapter 5: the sketch runs only while its App Lab application runs (bench of 2026-11-28, finding F-1) |
| 1.0.3 | 2026-11-28 | Gyroscope offset and level reference of the accelerometer: parameters, service `base_driver/set_level`, meaning of `imu/data_raw`. Gamepad: node `gamepad`, its parameters, topic `gamepad/state`, joystick device and its mount in the container, authority over the commands. Page of the console in mode ROS: attitude from `imu/base_orientation` |
| 1.0.4 | 2026-11-28 | Angular hard limit 5.8 rad/s, in the driver, in the gamepad and in the sketch (firmware 0.6.1), after decision D-132. |
| 1.0.5 | 2026-11-28 | Parameter `idle_timeout` of the gamepad (BJ-SRS-PAD-018). |
| 1.0.6 | 2026-11-29 | Chapter 3.2: service `base_driver/set_level` listed (it was in the software since 1.0.3 and missing from the table). Chapter 6: the gateway exposes the topics and services of chapter 3 in the namespace of the rover, `gamepad/state` and `base_driver/set_level` included; `/rosout` and `/diagnostics` are not exposed. Found by the test of BJ-SRS-CON-002. |

## 1. Purpose

Every boundary of the software is described here once: names, types, units, rates, quality of service. Code and tests take names and numbers from this document; a change of an interface is a change of this document first. The tables of chapter 3 have a machine-readable source, `blackjack_interfaces/interfaces.yaml`, from which they are checked against the running system (BJ-SDP-001 chapter 8).

## 2. Interfaces at a glance

| Id | Between | Carrier |
|---|---|---|
| IF-1 | ROS 2 nodes, and any ROS 2 machine in the same domain | DDS (Fast DDS by default) |
| IF-2 | Console and ROS 2 | WebSocket, `rosbridge` protocol, port 9090 |
| IF-3 | Linux side and microcontroller | Arduino router, MessagePack-RPC on a Unix socket |
| IF-4 | Microcontroller and base | UART, 115200 baud 8N1, JSON lines |
| IF-5 | Browser and console application | socket.io |
| IF-6 | Container and host | Docker settings, chapter 8 |

## 3. IF-1, ROS 2

All names are relative to the namespace of the robot (default `/blackjack`). `/rosout`, `/diagnostics`, `/tf` and `/tf_static` are global, as ROS defines them, and frame names carry no prefix: one rover per DDS domain (assumption A3 of BJ-SRS-001).

Quality of service used below:

| Name | Reliability | Durability | History |
|---|---|---|---|
| default | reliable | volatile | keep last 10 |
| sensor data | best effort | volatile | keep last 5 |
| latched | reliable | transient local | keep last 1, or the depth given |

### 3.1 Topics

| Topic | Type | Publisher | Rate | QoS | Content |
|---|---|---|---|---|---|
| `cmd_vel` | `geometry_msgs/msg/TwistStamped` | one at a time: the console today; a multiplexer is required before a second source is added | 10 Hz while driving | reliable, volatile, keep last 1 | linear x m/s, angular z rad/s; `frame_id` not checked |
| `wheel_odometry` | `blackjack_interfaces/msg/WheelOdometry` | `base_driver` | 20 Hz | sensor data | travel and speed of each side, raw counts |
| `odometry/wheel` | `nav_msgs/msg/Odometry` | `base_driver` | 20 Hz | sensor data | pose and twist from the two sides, `odom` to `base_footprint` |
| `odometry/filtered` | `nav_msgs/msg/Odometry` | `ekf_node` | 20 Hz | default | fused pose and twist |
| `joint_states` | `sensor_msgs/msg/JointState` | `base_driver` | 20 Hz | default | `left_track_joint`, `right_track_joint` |
| `imu/data_raw` | `sensor_msgs/msg/Imu` | `base_driver` | 20 Hz | sensor data | acceleration referred to the level reference (BJ-SRS-ODO-021), angular rate without the offset estimated at rest and with its noise at rest published as zero (BJ-SRS-ODO-018, ODO-020), frame `imu_link` |
| `gamepad/state` | `blackjack_interfaces/msg/GamepadState` | `gamepad` | at every change and once a second | reliable, latched | gamepad present, gamepad armed (BJ-SRS-PAD-015) |
| `imu/mag` | `sensor_msgs/msg/MagneticField` | `base_driver` | 20 Hz | sensor data | tesla, frame `imu_link` |
| `imu/base_orientation` | `sensor_msgs/msg/Imu` | `base_driver` | 5 Hz | sensor data | quaternion computed by the base; diagnosis only |
| `imu/data` | `sensor_msgs/msg/Imu` | `imu_filter_madgwick` | 20 Hz | default | roll and pitch for display; not used by the fusion |
| `battery_state` | `sensor_msgs/msg/BatteryState` | `base_driver` | 1 Hz | default | voltage |
| `link/raw` | `blackjack_interfaces/msg/LinkLine` | `base_driver` | every line | reliable, volatile, keep last 200 | direction, time, text |
| `link/status` | `blackjack_interfaces/msg/LinkStatus` | `base_driver` | 1 Hz | default | counters of the link |
| `mcu/status` | `blackjack_interfaces/msg/McuStatus` | `mcu` | 1 Hz | default | status of the sketch |
| `emergency` | `std_msgs/msg/Bool` | `mcu` | on change | latched | true while the stop latch is set or its state is unknown |
| `supervisor/state` | `std_msgs/msg/String` | `supervisor` | on change | latched | mode of the supervisor (RUN, RELEASED, LOCKOUT) and lifecycle state of each hardware node |
| `machine_states` | `blackjack_interfaces/msg/MachineStates` | each process | 2 Hz and on change | latched | state of every machine of the process |
| `log` | `blackjack_interfaces/msg/LogLine` | each process | every line | latched, keep last 1000 per publisher | the four fields, level, reason |
| `/rosout` | `rcl_interfaces/msg/Log` | every node | every line | as ROS defines | standard log |
| `/diagnostics` | `diagnostic_msgs/msg/DiagnosticArray` | each process | 1 Hz | default | BJ-SRS-DIA-002; `hardware_id` is the namespace |

`log` exists beside `/rosout` because it keeps module, state and reason as fields: a subscriber filters without parsing text.

### 3.2 Services

| Service | Type | Server | Effect |
|---|---|---|---|
| `emergency/request` | `std_srvs/srv/Trigger` | `mcu` | sets the stop latch in the sketch |
| `emergency/release` | `std_srvs/srv/Trigger` | `mcu` | releases it |
| `base_driver/reset_odometry` | `std_srvs/srv/Trigger` | `base_driver` | pose of `odometry/wheel` to the origin |
| `base_driver/set_level` | `std_srvs/srv/Trigger` | `base_driver` | asks for a new level reference of the accelerometer, taken at the next window at rest (BJ-SRS-ODO-021) |
| `mcu/set_animation` | `blackjack_interfaces/srv/SetMatrixAnimation` | `mcu` | request `string name`; response `bool success`, `string message` |
| `mcu/set_brightness` | `blackjack_interfaces/srv/SetMatrixBrightness` | `mcu` | request `uint8 level` (0 to 7); response `bool success`, `string message` |
| `supervisor/restart_failed` | `std_srvs/srv/Trigger` | `supervisor` | machines in FAILURE restart from INIT; LOCKOUT released |
| `supervisor/release_link` | `std_srvs/srv/Trigger` | `supervisor` | hardware nodes deactivated and kept inactive: the link is free |
| `supervisor/take_link` | `std_srvs/srv/Trigger` | `supervisor` | hardware nodes activated again |
| `<node>/change_state`, `<node>/get_state` | `lifecycle_msgs` | managed nodes | standard lifecycle; not exposed by the gateway |

### 3.3 Messages of `blackjack_interfaces`

| Message | Fields |
|---|---|
| `WheelOdometry` | `header`; `left_travel_m`, `right_travel_m` (float64); `left_counts`, `right_counts` (int64); `left_speed_mps`, `right_speed_mps` (float32, as reported by the base) |
| `LinkLine` | `stamp`; `direction` (uint8: 0 from the base, 1 to the base); `text` (string) |
| `LinkStatus` | `stamp`; `rx_lines`, `rx_bytes`, `tx_lines`, `rx_dropped`, `tx_dropped`, `rx_invalid`, `commands_refused`, `odometer_jumps` (uint32); `feedback_rate_hz` (float32); `link_lost`, `battery_lock` (bool); `command_age_s` (float32) |
| `McuStatus` | `stamp`; `firmware_version` (string); `uptime_s` (uint32); `animation` (string); `brightness` (uint8); `emergency`, `watchdog_tripped` (bool); `watchdog_trips`, `lines_not_relayed`, `uart_rx_lines`, `uart_rx_bytes`, `uart_rx_dropped`, `uart_tx_lines`, `uart_tx_dropped` (uint32); `machines` (`MachineState[]`) |
| `MachineState` | `name` (string); `state` (uint32); `state_name` (string); `lifecycle` (string); `time_in_state_s` (float32); `error_count` (uint16); `reason_id` (uint16); `last_error` (string) |
| `MachineStates` | `stamp`; `machines` (`MachineState[]`) |
| `LogLine` | `stamp` (time of the Linux side); `module` (string); `state` (uint32); `state_name` (string); `message` (string); `level` (uint8, values of `rcl_interfaces/msg/Log`); `reason_id` (uint16); `source_uptime_ms` (uint32, for lines of the sketch, else 0) |

### 3.4 Frames

| Frame | Parent | Published by | Meaning |
|---|---|---|---|
| `odom` | | | world-fixed, continuous (REP 105) |
| `base_footprint` | `odom` | `ekf_node`; `base_driver` instead when its parameter `publish_tf` is true and the filter is not started | projection of the rover on the ground, x forward, y left |
| `base_link` | `base_footprint` | `robot_state_publisher` | body of the rover |
| `imu_link` | `base_link` | `robot_state_publisher` | inertial unit of the driver board; pose and axes to be measured (BJ-SRS-001 chapter 8) |
| `left_track_link`, `right_track_link` | `base_link` | `robot_state_publisher` | the two tracks |

### 3.5 Parameters of `base_driver`

Read at configuration; a change needs a new configuration of the node.

| Parameter | Default | Unit |
|---|---|---|
| `metres_per_count` | 0.01 | m |
| `track_width` | 0.172 | m |
| `drive_wheel_diameter` | 0.080 | m |
| `max_linear_speed`, `max_angular_speed`, `max_track_speed` | 0.50, 2.0, 0.50 | m/s, rad/s, m/s; refused above the hard limits 0.50, 5.8, 0.50. The configuration file of the system sets the angular one to 5.8 |
| `command_timeout`, `command_max_age` | 0.5, 0.5 | s |
| `command_rate` | 10.0 | Hz |
| `feedback_interval_ms` | 50 | ms |
| `link_lost_after` | 1.0 | s |
| `twist_window` | 0.2 | s |
| `use_stamped_cmd_vel` | true | |
| `publish_tf` | false | |
| `accel_scale` | 9.80665 / 8192 | m/s^2 per count |
| `gyro_scale` | pi / (16.4 x 180) | rad/s per count |
| `mag_scale` | 0.15e-6 | T per count |
| `volts_per_count` | 0.01 | V |
| `battery_warn_voltage`, `battery_error_voltage` | 10.5, 9.9 | V |
| `twist_covariance_linear`, `twist_covariance_angular` | 0.0025, 0.09 | (m/s)^2, (rad/s)^2; from the quantisation of the twist: 0.05 m/s and 0.29 rad/s over the window |
| `pose_covariance_per_metre_xy`, `pose_covariance_per_metre_yaw` | 0.001, 0.01 | m^2 per m, rad^2 per m; starting values (TBC) |
| `gyro_covariance`, `accel_covariance` | 0.0004, 0.01 | (rad/s)^2, (m/s^2)^2; starting values (TBC) |
| `gyro_offset_estimation` | true | offset of the gyroscope estimated at rest and removed from `imu/data_raw` (BJ-SRS-ODO-018) |
| `gyro_offset_window`, `gyro_offset_settle` | 2.0, 0.5 | s; length of a window at rest, time at rest before a window starts |
| `gyro_offset_spread`, `gyro_offset_limit` | 0.20, 0.05 | rad/s; largest spread of the readings of an axis in a window, largest mean accepted as an offset |
| `accel_level_at_start`, `accel_level_spread` | true, 0.5 | level reference of the accelerometer taken at the first window at rest (BJ-SRS-ODO-021); largest spread of an axis in that window, m/s^2. Service `base_driver/set_level` (`std_srvs/srv/Trigger`) asks for a new one |

Node `gamepad` (plain node of the hardware process, BJ-SRS-PAD-014):

| Parameter | Default | Meaning |
|---|---|---|
| `device` | `/dev/input/js0` | joystick device of Linux; events of 8 bytes: time in ms, value from -32767 to 32767, type (1 button, 2 axis, 0x80 initial state), number |
| `arm_button`, `stop_button` | 11, 10 | START and SELECT on the controller of the bench (USB 0079:181c) |
| `linear_axis`, `angular_axis` | 1, 0 | vertical and horizontal axis of the left stick |
| `linear_sign`, `angular_sign` | -1.0, -1.0 | the raw value is negative with the stick pushed away and with the stick to the left |
| `dead_zone` | 0.30 | share of the travel around rest that gives zero |
| `refusal_lamp` | empty | file of the brightness of a red lamp of the board (sysfs), written with 255 and 0 for the 5 flashes of a refused arming (BJ-SRS-PAD-016); empty: no lamp. In the container: `/run/blackjack/lamp_red/brightness`, the folder of the LED `pca963x:red` of the board mounted there, group `gpiod` added |
| `max_linear`, `max_angular` | 0.50, 2.0 | m/s, rad/s at the end of the travel; not above the hard limits. The configuration file of the system sets the angular one to 5.8 |
| `silence_timeout` | 0.0 | s without events after which an armed gamepad is disarmed; 0 switches the check off |
| `idle_timeout` | 60.0 | s with the left stick inside the dead zone after which an armed gamepad is disarmed; 0 switches the check off |

While the gamepad is armed the driver hears the gamepad only: a command on `cmd_vel` is refused with the cause "another commander holds the authority" (BJ-SRS-DRV-014). The container receives the folder `/dev/input` read-only and the rule `c 13:* r` for its devices, so that a gamepad plugged after the start is seen (BJ-SRS-PAD-002).

### 3.6 Nodes and processes

| Process | Node | Managed | Role |
|---|---|---|---|
| hardware process | `base_driver` | yes | commands, odometry, sensors, link |
| hardware process | `mcu` | yes | sketch status, stop latch, LED matrix |
| supervisor | `supervisor` | no | start order, recovery, link release |
| third party | `robot_state_publisher` | no | transforms of the model |
| third party | `imu_filter_madgwick` | no | roll and pitch for display |
| third party | `ekf_node` (`robot_localization`) | no | fused odometry, transform `odom` to `base_footprint` |
| third party | `rosbridge_websocket` | no | gateway |

Parameters fixed for the third-party nodes:

| Node | Parameters |
|---|---|
| `imu_filter_madgwick` | `use_mag: false`, `publish_tf: false`, `world_frame: enu`, `fixed_frame: odom` |
| `ekf_node` | `world_frame: odom`, `odom_frame: odom`, `base_link_frame: base_footprint`, `two_d_mode: true`, `publish_tf: true`, `frequency: 20.0`; from `odometry/wheel`: linear speed x and yaw rate; from `imu/data_raw`: yaw rate; no absolute pose, no orientation, no magnetometer |

## 4. IF-4, protocol of the base

One JSON object per line, ended by a line feed. Source: firmware of the base, version 0.96 as shown on its display at power-up (read on 2026-11-27), the same version as the published source SRC-59, and the ROS 2 driver of Waveshare (SRC-60); verified on the rover on 2026-11-27 (EV-1). One difference from SRC-59 was seen: the answer to command 126 carries the quaternion only.

### 4.1 Commands

| Line | Meaning | In the allow-list of the sketch |
|---|---|---|
| `{"T":13,"X":<m/s>,"Z":<rad/s>}` | velocity command; the only motion line used | no; a line with both values zero is relayed |
| `{"T":0}` | stop of the base (not latched, EV-1) | yes |
| `{"T":999}` | reset of the stop of the base | yes |
| `{"T":126}` | ask the orientation; answer `{"T":1002,"q0","q1","q2","q3"}` | yes |
| `{"T":131,"cmd":1}` | continuous feedback on | yes |
| `{"T":142,"cmd":<ms>}` | feedback interval | yes |
| `{"T":143,"cmd":0}` | echo of the commands off | yes |
| `{"T":1,...}`, `{"T":11,...}` | other motion commands of the firmware; known, not used | no; never relayed by the sketch |
| any other line | commands of the firmware not used by the robot | relayed only while the stop latch is clear and the watchdog is not tripped |

### 4.2 Feedback line, `T` 1001

All fields below are required (BJ-SRS-LNK-011): numbers.

| Field | Meaning | Conversion | Unit after conversion |
|---|---|---|---|
| `L`, `R` | speed of the left and right side as computed by the base | none | m/s; steps of 0.19 m/s seen on the bench |
| `odl`, `odr` | travel of each side since power-up | x 0.01 | m |
| `ax`, `ay`, `az` | acceleration | x 9.80665 / 8192 | m/s^2 |
| `gx`, `gy`, `gz` | angular rate | x pi / (16.4 x 180) | rad/s |
| `mx`, `my`, `mz` | magnetic field | x 0.15e-6 | T |
| `v` | battery voltage | x 0.01 | V |

The factors of the gyroscope and of the magnetometer come from SRC-60 and are not yet confirmed by a measurement on the rover; the accelerometer read 1.033 g at rest (BJ-SRS-001 chapter 8).

## 5. IF-3, router methods

| Method | Direction | Provider | Content |
|---|---|---|---|
| `bj_uart_tx(line)` | Linux to sketch | sketch | one line for the base |
| `bj_uart_rx(line)` | sketch to Linux | link owner | one line from the base |
| `bj_mcu_cmd(text)` | Linux to sketch | sketch | `anim <name>`, `bright <0..7>`, `ping`, `alive`, `emergency on`, `emergency off` |
| `bj_mcu_status(json)` | sketch to Linux | link owner | status every 0.4 s and at once after a command that changes it, with the fields below; log lines of the sketch |

Fields of the status line, a JSON object: `fw` firmware version, `up` uptime in s, `anim`, `bright`, `rx` lines and `rxb` bytes received from the base, `tx` lines sent to it, `rxdrop` and `txdrop` lines dropped, `em` stop latch (0 or 1), `wd` watchdog tripped (0 or 1), `wdtrips` trips since the start, `notrel` lines asked by Linux and not relayed, `limited` velocity lines brought inside the hard limits, `mto` motion lines not renewed, `rejected` commands not understood, `uart`, `matrix`, `bridge` state numbers of the three machines of the sketch. The topic `mcu/status` stays at 1 Hz.

The status period is 0.4 s because every copy of the stop latch on the Linux side is taken as set when the status is older than 1.0 s (BJ-SRS-SAF-015): with a period of 1 s the copy would be set by the period alone. One status line may be lost without that effect.

A line for the base is relayed only when it is one JSON object with one whole number as `T`; a velocity line is always rewritten by the sketch with three decimals. After a reset of the microcontroller, until its first zero speed is queued, the sketch relays the stop and its reset only.

The sketch runs only while its App Lab application runs: when the application is stopped the methods `bj_uart_tx` and `bj_mcu_cmd` are no longer available on the router. The ROS system therefore needs the console application running in mode ROS, in which it holds none of the methods above.

`alive` and the status fields of the stop latch and of the watchdog are new in firmware 0.6.0. A method has one provider at a time: the hand-over is `unprovide` by the old owner, then `provide` by the new one (EV-1). During a hand-over no alive arrives: a trip of the watchdog is expected and the rover is at rest.

## 6. IF-2, gateway

`rosbridge_websocket` on port 9090 of the board, protocol version 2. The console uses the operations `publish`, `subscribe`, `call_service`.

- The gateway is started with `topics_glob`, `services_glob` and `params_glob` limited to the topics and services of chapter 3 that live in the namespace of the rover; the global topics `/rosout` and `/diagnostics`, the lifecycle services and the parameter services are not exposed. The lists are in the launch file of `blackjack_bringup`, and a test compares them with the tables of chapter 3 (BJ-SRS-CON-002).
- The gateway does not stamp messages. The console stamps `cmd_vel` with the time of the board: it learns the offset between its clock and the clock of the board from the stamps of the messages it receives, keeping the one that travelled least. A command that waits in the WebSocket or in the WiFi therefore arrives old, and the age check of BJ-SRS-DRV-005 refuses it beyond 0.5 s. Before the first message from the robot the console sends no velocity command.

## 7. IF-5, console page

socket.io events of the console application: from the page `hello`, `velocity`, `stop`, `estop`, `reset`, `raw`, `anim`, `bright`, `namespace`, `pose_reset`, `restart`, and `mode` (DIRECT or ROS), new in console 0.5.0. To the page: `state`, `telemetry`, `raw`, `reply`, `log`. In mode DIRECT the console application sends the alive message as link owner.

## 8. IF-6, container and host

| Item | Setting | Why |
|---|---|---|
| Network | host | DDS discovery on the network of the bench |
| IPC | host | shared-memory transport of Fast DDS between the containers on the board (EV-1) |
| Router socket | `/var/run/arduino-router.sock` mounted | IF-3 |
| Supplementary group | 127, group of the socket on the board | access to the socket as a user that is not root |
| User | not root, the same user identifier in every container of the system | shared memory segments readable by all |
| Root file system | read-only | BJ-SRS-DEP-003 |
| Writable mounts | `tmpfs` on `/tmp` and on the ROS log directory (`ROS_LOG_DIR`) | logs and temporary files |
| `ROS_DOMAIN_ID` | 21 | one rover per domain |
| `RMW_IMPLEMENTATION` | `rmw_fastrtps_cpp` | BJ-SRS-DEP-004 |
| `ROS_AUTOMATIC_DISCOVERY_RANGE` | `SUBNET` | observers on the same network (S8); `LOCALHOST` to close the rover to the network |
| Restart policy | `unless-stopped` | BJ-SRS-LCM-013 |
| Health check | fails when the system is not operational | BJ-SRS-DEP-007 |
