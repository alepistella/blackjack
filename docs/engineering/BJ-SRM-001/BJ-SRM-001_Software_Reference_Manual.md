# BJ-SRM-001 Software Reference Manual

| Field | Value |
|---|---|
| Document | BJ-SRM-001 |
| Title | Blackjack Rover - Software reference manual of the base and console software |
| Revision | 0.2.3 |
| Date | 2026-11-30 |
| Status | DRAFT |
| Prepared by | AI agent of the project, on the direction of Alessandro Pistella |
| Approved by | Alessandro Pistella (pending) |
| Reference standard | ROS Enhancement Proposals REP 103 (units and coordinate conventions), REP 105 (coordinate frames for mobile platforms), REP 2004 (package quality categories) |

## Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1.0 | 2026-11-29 | First issue. Tables and figures generated from the graph recorded on the rover on 2026-11-28, from the state file of the machines and from the manifests of the packages. |
| 0.2.0 | 2026-11-29 | Chapters 13 to 15 added: public interface and version policy, features with the tests that cover them (generated), platforms and dependencies. Known limits brought up to date. |
| 0.2.1 | 2026-11-30 | Chapter 15.1: what was seen on Windows with ROS 2 Jazzy in the continuous integration (build of the four packages, tests of the nodes). Known limits corrected to match. |
| 0.2.2 | 2026-11-30 | Align the firmware and console release check with the recorded 0.6.2 deployment and the confirmed visual matrix check; distinguish these from the remaining motion and floor tests. |
| 0.2.3 | 2026-11-30 | LCM-003: bounded lifecycle state reads, recovery after a lost reply and rejection of stale callbacks; deterministic fault-injection tests added. |

## 1. Purpose and reader

This manual is for the engineer who has to use, integrate or change the software of the rover without having written it: what runs, what it publishes, which frames exist, which parameters can be set, how every machine behaves, how to start it and how to prove a change.

It does not repeat the other documents. It is the entry to them.

| Question | Document |
|---|---|
| What must the software do, and how is each statement verified? | BJ-SRS-001, requirements |
| Why is it built this way? | BJ-SAD-001, architecture |
| What exactly crosses each interface, with units? | BJ-ICD-001, interface control |
| What can go wrong and what stops it? | BJ-HAZ-001, hazard analysis and software FMEA |
| How is it verified, on the host and on the rover? | BJ-VVP-001, verification and validation plan |
| How is the work organised? | BJ-SDP-001, development plan; BJ-CON-001, concept of operations |
| What is running, and how do I use it? | this manual |

## 2. How this manual is kept true

A reference that is typed by hand is wrong within a month. In this manual every table of chapters 4 to 7 and every figure is generated:

| Part | Source | Tool |
|---|---|---|
| nodes, topics, quality of service, parameters, frames | the graph recorded from the running rover | `ros2_ws/tools/record_system_graph.py` |
| states and declared transitions of every machine | `core/bj_states.py`, the one file that defines them for both processors | `ros2_ws/tools/gen_software_reference.py` |
| packages and versions | the manifests `package.xml` | same tool |

`gen_software_reference.py --check` ends with an error when the manual differs from what the sources say. The prose is written by hand; the facts are not.

<!-- GENERATED: source -->
Recorded from the rover: `data/system_graph_2026-11-28.json` (8 nodes, 27 topics, 5 transforms).
<!-- END GENERATED -->

## 3. The system in one page

The rover is a tracked base (Waveshare UGV02, with its own controller and firmware) carrying one computer, the Arduino VENTUNO Q. That board has two processors, and the software uses both on purpose.

| Layer | Where it runs | What it owns |
|---|---|---|
| Page of the console | the browser of the operator | display and commands; no logic of the robot |
| ROS 2 system (Jazzy) | Linux side of the board, one container | driver of the base, odometry, fusion, supervision, gamepad, gateway for the page |
| Sketch | microcontroller of the board | the serial line to the base, the stop latch, the speed limits, the watchdog on Linux |
| Firmware of the base | controller of the base | motors, encoders, inertial unit; not ours |

Two rules explain most of the design. A protection lives in the lowest layer that can act: the sketch stops the rover when Linux is silent for 1.0 s, whatever Linux thinks. And every unit of the software that follows a physical thing is a state machine with the same numbering of states on both processors, run by a ticker that never waits.

The managed nodes `base_driver` and `mcu` follow the lifecycle of ROS 2 (unconfigured, inactive, active); the node `supervisor` brings them up, restarts them within a budget and reports the mode of the system. State reads use a 2 s monotonic deadline: an unanswered read is retired and polled again, and only the current request can update the observed state. Lifecycle transition decisions and their existing restart budget are unchanged. Recovery is verified with controlled lost replies, late results and immediate completion in the automated ROS 2 tests.

## 4. Packages

<!-- GENERATED: packages -->
| Package | Version | Build type | Licence | Content |
|---|---|---|---|---|
| `blackjack_base` | 0.9.0 | ament_python | Apache-2.0 | Driver of the Blackjack Rover base: state machines of the link, of the Waveshare UGV02 driver board and of the microcontroller, and their ROS 2 managed nodes. |
| `blackjack_bringup` | 0.9.0 | ament_cmake | Apache-2.0 | Launch files and parameters of the Blackjack Rover system. |
| `blackjack_description` | 0.9.0 | ament_cmake | Apache-2.0 | Model of the Blackjack Rover: links, joints and frames of BJ-ICD-001 chapter 3.4. |
| `blackjack_interfaces` | 0.9.0 | ament_cmake | Apache-2.0 | Messages and services of the Blackjack Rover (BJ-ICD-001 chapter 3). |
<!-- END GENERATED -->

Inside `blackjack_base` the folders have one job each, and only one of them knows ROS: `core/` (state machine framework, states, stop latch, log), `channels/` (managers of the shared links), `machines/` (one class for each physical machine), `models/` (pure calculations: limits, odometry, gyroscope offset, level reference), `sim/` (simulated base for the tests), `ros/` (the only folder that imports ROS). The machines and the models are tested on any computer, with no ROS installed.

## 5. Computation graph

![Nodes and topics of the rover, as recorded while it ran](figures/fig_nodes.svg)

### 5.1 Nodes

<!-- GENERATED: nodes -->
| Node | Publishes | Subscribes | Services |
|---|---|---|---|
| `base_driver` | `base_driver/transition_event`, `battery_state`, `imu/base_orientation`, `imu/data_raw`, `imu/mag`, `joint_states`, `link/raw`, `link/status`, `odometry/wheel`, `wheel_odometry` | `cmd_vel` | `base_driver/change_state`, `base_driver/get_available_states`, `base_driver/get_available_transitions`, `base_driver/get_state`, `base_driver/get_transition_graph`, `base_driver/reset_odometry`, `base_driver/set_level` |
| `ekf_node` | `odometry/filtered`, `/diagnostics`, `/tf` | `imu/data_raw`, `odometry/wheel`, `set_pose` | `enable`, `reset`, `set_pose`, `toggle` |
| `gamepad` | `gamepad/state` | - | - |
| `imu_filter_madgwick` | `imu/data`, `/tf` | `imu/data_raw` | - |
| `mcu` | `emergency`, `log`, `machine_states`, `mcu/status`, `mcu/transition_event`, `/diagnostics` | - | `emergency/release`, `emergency/request`, `mcu/change_state`, `mcu/get_available_states`, `mcu/get_available_transitions`, `mcu/get_state`, `mcu/get_transition_graph`, `mcu/set_animation`, `mcu/set_brightness` |
| `robot_state_publisher` | `robot_description`, `/tf`, `/tf_static` | `joint_states` | - |
| `rosbridge_websocket` | `client_count`, `cmd_vel`, `connected_clients` | `battery_state`, `emergency`, `imu/base_orientation`, `imu/data_raw`, `imu/mag`, `link/raw`, `link/status`, `log`, `machine_states`, `mcu/status`, `odometry/filtered`, `odometry/wheel`, `supervisor/state`, `wheel_odometry` | - |
| `supervisor` | `supervisor/state` | - | `supervisor/release_link`, `supervisor/restart_failed`, `supervisor/take_link` |
<!-- END GENERATED -->

### 5.2 Topics

Names are relative to the namespace of the robot (`/blackjack` on the bench). Units and frames follow REP 103: metres, radians, seconds, x forward, y left, z up. Types are standard messages wherever one exists; the package `blackjack_interfaces` adds only what has no standard type. The meaning of every field is in BJ-ICD-001.

<!-- GENERATED: topics -->
| Topic | Type | Quality of service of the publisher | Published by |
|---|---|---|---|
| `base_driver/transition_event` | `lifecycle_msgs/msg/TransitionEvent` | reliable, volatile, depth 0 | base_driver |
| `battery_state` | `sensor_msgs/msg/BatteryState` | reliable, volatile, depth 0 | base_driver |
| `client_count` | `std_msgs/msg/Int32` | reliable, transient_local, depth 0 | rosbridge_websocket |
| `cmd_vel` | `geometry_msgs/msg/TwistStamped` | reliable, transient_local, depth 0 | rosbridge_websocket |
| `connected_clients` | `rosbridge_msgs/msg/ConnectedClients` | reliable, transient_local, depth 0 | rosbridge_websocket |
| `emergency` | `std_msgs/msg/Bool` | reliable, transient_local, depth 0 | mcu |
| `gamepad/state` | `blackjack_interfaces/msg/GamepadState` | reliable, transient_local, depth 0 | gamepad |
| `imu/base_orientation` | `sensor_msgs/msg/Imu` | best_effort, volatile, depth 0 | base_driver |
| `imu/data` | `sensor_msgs/msg/Imu` | reliable, volatile, depth 0 | imu_filter_madgwick |
| `imu/data_raw` | `sensor_msgs/msg/Imu` | best_effort, volatile, depth 0 | base_driver |
| `imu/mag` | `sensor_msgs/msg/MagneticField` | best_effort, volatile, depth 0 | base_driver |
| `joint_states` | `sensor_msgs/msg/JointState` | reliable, volatile, depth 0 | base_driver |
| `link/raw` | `blackjack_interfaces/msg/LinkLine` | reliable, volatile, depth 0 | base_driver |
| `link/status` | `blackjack_interfaces/msg/LinkStatus` | reliable, volatile, depth 0 | base_driver |
| `log` | `blackjack_interfaces/msg/LogLine` | reliable, transient_local, depth 0 | mcu |
| `machine_states` | `blackjack_interfaces/msg/MachineStates` | reliable, transient_local, depth 0 | mcu |
| `mcu/status` | `blackjack_interfaces/msg/McuStatus` | reliable, volatile, depth 0 | mcu |
| `mcu/transition_event` | `lifecycle_msgs/msg/TransitionEvent` | reliable, volatile, depth 0 | mcu |
| `odometry/filtered` | `nav_msgs/msg/Odometry` | reliable, volatile, depth 0 | ekf_node |
| `odometry/wheel` | `nav_msgs/msg/Odometry` | best_effort, volatile, depth 0 | base_driver |
| `robot_description` | `std_msgs/msg/String` | reliable, transient_local, depth 0 | robot_state_publisher |
| `set_pose` | `geometry_msgs/msg/PoseWithCovarianceStamped` | no publisher at the time of the record | - |
| `supervisor/state` | `std_msgs/msg/String` | reliable, transient_local, depth 0 | supervisor |
| `wheel_odometry` | `blackjack_interfaces/msg/WheelOdometry` | best_effort, volatile, depth 0 | base_driver |
| `/diagnostics` | `diagnostic_msgs/msg/DiagnosticArray` | reliable, volatile, depth 0 | ekf_node, mcu |
| `/tf` | `tf2_msgs/msg/TFMessage` | reliable, volatile, depth 0 | ekf_node, imu_filter_madgwick, robot_state_publisher |
| `/tf_static` | `tf2_msgs/msg/TFMessage` | reliable, transient_local, depth 0 | robot_state_publisher |
<!-- END GENERATED -->

Sensor streams are published best effort with a short queue, the profile ROS 2 calls sensor data: a late sample is worth less than the next one. State that a late joiner must see (log, machine states, description of the robot, state of the gamepad) is published reliable and transient local, so a page that connects later still receives it.

### 5.3 Frames

![Tree of the coordinate frames, after REP 105](figures/fig_frames.svg)

<!-- GENERATED: frames -->
| Parent | Child | Transform |
|---|---|---|
| base_footprint | base_link | static |
| base_link | imu_link | static |
| base_link | left_track_link | dynamic |
| base_link | right_track_link | dynamic |
| odom | base_footprint | dynamic |
<!-- END GENERATED -->

The tree follows REP 105. `odom` to `base_footprint` is published by the fusion node, continuous and drifting, as the standard asks of that frame; the driver can publish it itself when the fusion is not run (`publish_tf`). There is no `map` frame yet: the robot has no absolute position source in this phase.

## 6. Parameters

Values are those in force on the rover at the time of the record. The meaning, the unit and the allowed range of each are in BJ-ICD-001, chapters 3.5 and 3.6; limits of speed above the hard limits are refused at configuration.

<!-- GENERATED: parameters -->
**Node `base_driver`** (37 parameters)

| Parameter | Value in force on the rover |
|---|---|
| `accel_covariance` | `0.01` |
| `accel_level_at_start` | `True` |
| `accel_level_spread` | `0.5` |
| `accel_scale` | `0.001197100830078125` |
| `base_frame` | `base_footprint` |
| `battery_error_voltage` | `9.9` |
| `battery_warn_voltage` | `10.5` |
| `command_max_age` | `0.5` |
| `command_rate` | `10.0` |
| `command_timeout` | `0.5` |
| `drive_wheel_diameter` | `0.08` |
| `feedback_interval_ms` | `50` |
| `gyro_covariance` | `0.0004` |
| `gyro_offset_estimation` | `True` |
| `gyro_offset_limit` | `0.05` |
| `gyro_offset_settle` | `0.5` |
| `gyro_offset_spread` | `0.2` |
| `gyro_offset_window` | `2.0` |
| `gyro_scale` | `0.0010642251536550791` |
| `imu_frame` | `imu_link` |
| `link_lost_after` | `1.0` |
| `mag_scale` | `1.5e-07` |
| `max_angular_speed` | `5.8` |
| `max_linear_speed` | `0.5` |
| `max_track_speed` | `0.5` |
| `metres_per_count` | `0.01` |
| `odom_frame` | `odom` |
| `pose_covariance_per_metre_xy` | `0.001` |
| `pose_covariance_per_metre_yaw` | `0.01` |
| `publish_tf` | `False` |
| `start_type_description_service` | `True` |
| `track_width` | `0.172` |
| `twist_covariance_angular` | `0.09` |
| `twist_covariance_linear` | `0.0025` |
| `twist_window` | `0.2` |
| `use_stamped_cmd_vel` | `True` |
| `volts_per_count` | `0.01` |

**Node `mcu`** (2 parameters)

| Parameter | Value in force on the rover |
|---|---|
| `start_animation` | `scan` |
| `start_type_description_service` | `True` |

**Node `gamepad`** (14 parameters)

| Parameter | Value in force on the rover |
|---|---|
| `angular_axis` | `0` |
| `angular_sign` | `-1.0` |
| `arm_button` | `11` |
| `dead_zone` | `0.3` |
| `device` | `/dev/input/js0` |
| `idle_timeout` | `60.0` |
| `linear_axis` | `1` |
| `linear_sign` | `-1.0` |
| `max_angular` | `5.8` |
| `max_linear` | `0.5` |
| `refusal_lamp` | `/run/blackjack/lamp_red/brightness` |
| `silence_timeout` | `0.0` |
| `start_type_description_service` | `True` |
| `stop_button` | `10` |

**Node `supervisor`** (5 parameters)

| Parameter | Value in force on the rover |
|---|---|
| `max_restarts` | `3` |
| `nodes` | `['mcu', 'base_driver']` |
| `restart_window` | `60.0` |
| `start_released` | `False` |
| `start_type_description_service` | `True` |
<!-- END GENERATED -->

## 7. State machines

Every machine has the states 0 INIT, 10 SETUP, 20 IDLE, its own states between, and 8000 STOPPING, 8100 STOPPED, 9000 EMERGENCY, 10000 FAILURE, 99999 ERROR. The tables list the transitions each machine declares; a change outside its table is refused and reported. The standard states are reachable from any state by the framework (stop request, stop latch, error) and are not repeated in the tables. The first five machines run on Linux, the last three in the sketch: their numbers come from the same file.

<!-- GENERATED: machines -->
**BoardLamp.** States and transitions of BoardLamp. IDLE is the lamp off, waiting.

| From | To (declared) |
|---|---|
| 10 SETUP | 20 IDLE |
| 20 IDLE | 30 LAMP_ON |
| 30 LAMP_ON | 40 LAMP_OFF, 20 IDLE |
| 40 LAMP_OFF | 30 LAMP_ON, 20 IDLE |

![States and declared transitions of BoardLamp](figures/sm_BoardLamp.svg)

**BridgeChannel.** States and transitions of BridgeChannelManager.

| From | To (declared) |
|---|---|
| 10 SETUP | 20 IDLE, 15 WAIT_FOR_LINK |
| 15 WAIT_FOR_LINK | 10 SETUP |
| 20 IDLE | 30 RECEIVE, 40 TRANSMIT, 50 BRIDGE_RESTART |
| 30 RECEIVE | 20 IDLE |
| 40 TRANSMIT | 20 IDLE |
| 50 BRIDGE_RESTART | 20 IDLE |

![States and declared transitions of BridgeChannel](figures/sm_BridgeChannel.svg)

**BridgeLink.** States and transitions of the sketch machine BridgeLink.

| From | To (declared) |
|---|---|
| 10 SETUP | 15 WAIT_FOR_LINUX |
| 15 WAIT_FOR_LINUX | 20 IDLE |
| 20 IDLE | 25 GUARD_BASE, 30 FORWARD_TO_LINUX, 35 FILTER_LINE, 40 RUN_COMMAND, 50 SEND_STATUS, 55 SEND_LOG, 60 BRIDGE_RECOVERY |
| 25 GUARD_BASE | 20 IDLE |
| 30 FORWARD_TO_LINUX | 20 IDLE |
| 35 FILTER_LINE | 20 IDLE |
| 40 RUN_COMMAND | 20 IDLE |
| 50 SEND_STATUS | 20 IDLE |
| 55 SEND_LOG | 20 IDLE |
| 60 BRIDGE_RECOVERY | 20 IDLE |

![States and declared transitions of BridgeLink](figures/sm_BridgeLink.svg)

**Gamepad.** States and transitions of Gamepad. IDLE is the disarmed state.

| From | To (declared) |
|---|---|
| 10 SETUP | 15 WAIT_FOR_DEVICE |
| 15 WAIT_FOR_DEVICE | 20 IDLE |
| 20 IDLE | 50 ARMED, 15 WAIT_FOR_DEVICE |
| 50 ARMED | 20 IDLE, 15 WAIT_FOR_DEVICE |

![States and declared transitions of Gamepad](figures/sm_Gamepad.svg)

**MatrixShow.** States and transitions of the sketch machine MatrixShow.

| From | To (declared) |
|---|---|
| 10 SETUP | 15 WAIT_FOR_LINUX |
| 15 WAIT_FOR_LINUX | 20 IDLE |
| 20 IDLE | 30 RENDER, 40 TEXT_SCROLL, 50 BOOT_LOGO_REPLAY, 60 FRAME_FROM_LINUX |
| 30 RENDER | 20 IDLE |
| 40 TEXT_SCROLL | 20 IDLE |
| 50 BOOT_LOGO_REPLAY | 20 IDLE |
| 60 FRAME_FROM_LINUX | 20 IDLE |

![States and declared transitions of MatrixShow](figures/sm_MatrixShow.svg)

**UartRelay.** States and transitions of the sketch machine UartRelay.

| From | To (declared) |
|---|---|
| 10 SETUP | 20 IDLE |
| 20 IDLE | 30 RECEIVE, 40 TRANSMIT, 50 BAUD_CHANGE, 60 LOOPBACK_TEST |
| 30 RECEIVE | 20 IDLE |
| 40 TRANSMIT | 20 IDLE |
| 50 BAUD_CHANGE | 20 IDLE |
| 60 LOOPBACK_TEST | 20 IDLE |

![States and declared transitions of UartRelay](figures/sm_UartRelay.svg)

**Ugv02DriverBoard.** States and transitions of Ugv02DriverBoard.

| From | To (declared) |
|---|---|
| 10 SETUP | 12 WAIT_FOR_CHANNEL_READY |
| 12 WAIT_FOR_CHANNEL_READY | 14 CONFIGURE_LINK |
| 14 CONFIGURE_LINK | 16 WAIT_FOR_FIRST_FEEDBACK |
| 16 WAIT_FOR_FIRST_FEEDBACK | 20 IDLE |
| 20 IDLE | 50 MOVING, 30 SEND_COMMAND, 60 LINK_LOST, 65 BATTERY_LOCK, 70 IMU_CALIBRATION, 80 MOTOR_PID_CONFIG, 90 HEART_BEAT_CONFIG, 100 OLED_CONTROL, 110 LED_CONTROL, 120 GIMBAL_CONTROL, 130 MISSION_FILES, 140 WIFI_CONFIG, 150 BOARD_INFO, 160 BOARD_REBOOT |
| 30 SEND_COMMAND | 20 IDLE, 50 MOVING, 40 WAIT_FOR_REPLY |
| 40 WAIT_FOR_REPLY | 20 IDLE, 50 MOVING |
| 50 MOVING | 20 IDLE, 30 SEND_COMMAND, 60 LINK_LOST, 65 BATTERY_LOCK |
| 60 LINK_LOST | 20 IDLE |
| 65 BATTERY_LOCK | 20 IDLE, 60 LINK_LOST |
| 70 IMU_CALIBRATION | 20 IDLE |
| 80 MOTOR_PID_CONFIG | 20 IDLE |
| 90 HEART_BEAT_CONFIG | 20 IDLE |
| 100 OLED_CONTROL | 20 IDLE |
| 110 LED_CONTROL | 20 IDLE |
| 120 GIMBAL_CONTROL | 20 IDLE |
| 130 MISSION_FILES | 20 IDLE |
| 140 WIFI_CONFIG | 20 IDLE |
| 150 BOARD_INFO | 20 IDLE |
| 160 BOARD_REBOOT | 20 IDLE |

![States and declared transitions of Ugv02DriverBoard](figures/sm_Ugv02DriverBoard.svg)

**VentunoQMcu.** States and transitions of VentunoQMcu.

| From | To (declared) |
|---|---|
| 10 SETUP | 12 WAIT_FOR_CHANNEL_READY |
| 12 WAIT_FOR_CHANNEL_READY | 14 WAIT_FOR_MCU_STATUS |
| 14 WAIT_FOR_MCU_STATUS | 20 IDLE |
| 20 IDLE | 30 SEND_COMMAND, 40 USER_BUTTON_EVENTS, 50 RGB_LED_CONTROL, 60 SKETCH_VERSION_CHECK |
| 30 SEND_COMMAND | 20 IDLE |
| 40 USER_BUTTON_EVENTS | 20 IDLE |
| 50 RGB_LED_CONTROL | 20 IDLE |
| 60 SKETCH_VERSION_CHECK | 20 IDLE |

![States and declared transitions of VentunoQMcu](figures/sm_VentunoQMcu.svg)
<!-- END GENERATED -->

The current state of every machine on Linux is published on `machine_states` and shown by the console; the log carries every change with its reason number, in four fields: time, module, state, message.

## 8. Safety concept in short

| Layer, from the bottom | What it does | Time |
|---|---|---|
| Base | stops by itself when no command arrives | about 3 s (measured) |
| Sketch | limits every velocity line to 0.50 m/s and 5.8 rad/s; holds the stop latch; sends zero speed when Linux is silent | watchdog 1.0 s |
| Driver | sends the command in force at 10 Hz; drops a command that is not renewed; scales to the limits; accepts one commander at a time | time-out 0.5 s |
| Gamepad | stop button; disarmed when the device is lost or left alone | 60 s without a command |
| Operator | emergency from the console or from the gamepad | - |

The stop latch belongs to the sketch: Linux asks, the sketch decides, and Linux follows what the sketch reports. There is no hardware emergency button and the bench network is not protected: both are declared accepted risks of this phase in BJ-HAZ-001. The method of the analysis is FMEA; no conformity to a functional safety standard is claimed.

## 9. Bring-up and operation

| Step | What happens |
|---|---|
| Power on the board | the container starts by its restart policy; the console application starts in mode ROS; the system waits for the link to the base |
| Open the page | `http://<board>:7000`; mode ROS: the page is a client of the gateway (rosbridge, port 9090) |
| Drive from the page | drive pad, emergency, release |
| Drive from the gamepad | START arms (matrix solid), left stick drives, START disarms (matrix pulse), SELECT is the emergency stop, START during an emergency releases it and arms |
| Mode DIRECT | the console takes the link and talks to the base without ROS, for the bench |

Start by hand, from the workspace on the board: `docker compose -f docker/compose.yaml up -d`. The launch file of `blackjack_bringup` takes the arguments `namespace`, `sim` (simulated base), `gateway` and `fusion`. Health of the container: `ros2 run blackjack_base health`.

Before any motion command on the bench the tracks are off the ground.

## 10. Build, test and proof of a change

| Level | Where | What |
|---|---|---|
| Unit | any computer, no ROS | models and machines, with branch coverage and a floor for each file |
| Component | any computer | a machine against the simulated base; the sketch compiled on the host against fake Arduino interfaces |
| Integration | the test image of the container | nodes, lifecycle, launch |
| Hardware in the loop | the rover on its stand | the procedures HIL of BJ-VVP-001, with a bench record for each |

One command, `ros2_ws/tools/quality_gate.sh`, runs format, lint, types, tests with coverage, coverage floor, sketch tests, sketch lint, the page (strict compiler and its tests), traceability and licence lines. A change is done when the gate is green and, if it touches behaviour on the rover, when its bench record exists.

Every test names the requirements it verifies; the tool `bj_trace` fails when a requirement in scope has no test or a test names a requirement that does not exist. The current counts are printed by the gate and are not copied here, so that they cannot go stale.

## 11. Conventions

| Subject | Convention |
|---|---|
| Units, axes | REP 103 |
| Frames | REP 105: `odom`, `base_footprint`, `base_link`, sensor frames below |
| Node lifecycle | managed nodes for the hardware; a supervisor owns the transitions |
| Names | relative names, so that the namespace of the robot can change; parameters under `/**` |
| Python | ROS 2 style (flake8 with the ROS 2 rules), type hints checked by mypy |
| C++ of the sketch | ROS 2 C++ style, checked by cpplint |
| Licence | Apache-2.0 on every file, SPDX line checked by the gate |
| Quality of the packages | declared against REP 2004 in each package, in its quality declaration |

## 12. Known limits

1. Verified on the stand only: the fused odometry has not been seen on the floor.
2. On Windows the Linux devices of the rover, the gamepad and the whole launch are not tested: chapter 15.
3. The sketch limits linear and angular speed separately, not the speed of one track.
4. No absolute position, no navigation, no perception: this manual covers the base and the console.
5. Versions are below 1.0.0: interfaces may still change, and each change is recorded in BJ-ICD-001 (chapter 13).
6. Firmware 0.6.2 and the console page were compiled and loaded on the VENTUNO Q on 2026-11-29. The release check recorded firmware identification, node startup, configuration and health reporting with the UGV02 base switched off. The matrix animation was also checked visually. Motion, the stop behaviour of this exact firmware revision and floor odometry remain separate hardware acceptance checks.

## 13. Public interface and version policy

The public interface is what a user of the packages may rely on. What is not listed here is internal and may change in any release.

| Package | Public interface | Where it is defined |
|---|---|---|
| `blackjack_interfaces` | every message and service definition of the package, with the names and types of its fields | chapter 5.2 here; BJ-ICD-001 chapter 3.3 |
| `blackjack_base` | the executables `hardware`, `supervisor` and `health`; the node names; the topics with their types and quality of service; the services; the parameters with their defaults; the exit status of `health` | chapters 5 and 6 here; BJ-ICD-001 chapter 3 |
| `blackjack_description` | the file `urdf/blackjack.urdf.xacro`; the names of its links and joints; the frames | chapter 5.3 here; BJ-ICD-001 chapter 3.4 |
| `blackjack_bringup` | the launch file `blackjack.launch.py` with its arguments `namespace`, `sim`, `gateway`, `fusion`; the parameter file `config/blackjack.yaml`; the lists of what the gateway exposes | chapter 9 here; BJ-ICD-001 chapters 3, 6 and 8 |

Not public: the Python modules of `blackjack_base`. The package is used through ROS, not imported; its classes and functions may change in any release. The protocol between the sketch and Linux is an interface of the project (BJ-ICD-001 chapter 5), not of the packages.

| Rule | Statement |
|---|---|
| Version scheme | semantic versioning, `major.minor.patch`, the same number in the manifest of the package and in its change log |
| Below 1.0.0 | a minor release may change the public interface; every change is written in the change log of the package and in the revision history of BJ-ICD-001 |
| From 1.0.0 | no change that breaks the public interface inside one ROS distribution without a new major version; an interface to be removed is first marked as deprecated for one minor release |
| Patch release | corrections only; no change of the public interface |
| Release 0.9.0 | the functions of this manual, verified by the automatic tests and on the stand |
| Release 1.0.0 | after the test on the floor (BJ-SRS-ODO-016) and with the open rows of the bench records closed |

## 14. Features and the tests that cover them

One row for each feature. The requirements of a feature are a chapter of BJ-SRS-001; the tests are those that name its requirements, found by the traceability tool. A requirement without an automatic test is verified by inspection, analysis or a bench procedure, as its row in BJ-SRS-001 says. The files named `test_ros_*` are system tests: they run the real nodes on ROS 2 against the simulated base, in the test image of the container.

<!-- GENERATED: features -->
| Feature | What it does | Where |
|---|---|---|
| Link to the base | one owner of the serial link to the driver board through the router; lines counted, lost link detected and recovered | blackjack_base |
| Motion commands | `cmd_vel` to the base inside the limits, renewed at 10 Hz, dropped when not renewed, one commander at a time | blackjack_base |
| Odometry and sensors | wheel odometry, inertial unit with offset and level reference, battery, frames, fused odometry | blackjack_base, blackjack_description, blackjack_bringup |
| Stop latch and watchdogs | stop latch held by the sketch, watchdog on Linux, time-outs of the commands, stop from every control | blackjack_base, sketch, page of the console |
| Logging | one log line format with module, state and reason, on `/rosout` and on `log` | blackjack_base, blackjack_interfaces |
| State and diagnostics | state of every machine, counters of the link, status of the sketch, `/diagnostics` | blackjack_base, blackjack_interfaces |
| Life cycle and resilience | managed nodes, supervisor with a restart budget, link released and taken, orderly stop | blackjack_base, blackjack_bringup |
| LED matrix | animations and brightness of the matrix of the board, blink while the stop latch is set | blackjack_base, sketch |
| Console and gateway | page of the operator in mode ROS through the gateway, and in mode DIRECT for the bench | blackjack_bringup, page of the console |
| Deployment | one launch file, one container, simulated base, health check | blackjack_bringup, container |
| Gamepad | arming, driving, stop and release from a gamepad, with its authority over the other commanders | blackjack_base, blackjack_interfaces |
| Design constraints | no blocking call, state machines, coverage of the safety logic of the sketch | all |

The tests of each feature. Requirements are named without the prefix `BJ-SRS-`, test files without their extension.

| Feature | Requirements | With an automatic test | Test files |
|---|---|---|---|
| Link to the base | LNK-001 to LNK-014 | 14 of 14 | test_bench_console, test_channels, test_console_app, test_driver_machine, test_first_link, test_link_context, test_models, test_ros_faults_system, test_ros_hardware_process, test_ros_supervisor_system, test_sketch_on_host, test_supervisor_logic |
| Motion commands | DRV-001 to DRV-014 | 14 of 14 | ros_adapter.test, test_bench_console, test_driver_machine, test_first_link, test_gamepad, test_link_context, test_models, test_ros_faults_system, test_ros_gamepad_system, test_ros_hardware_process |
| Odometry and sensors | ODO-001 to ODO-021 | 20 of 21 | test_bench_console, test_deployment, test_driver_machine, test_first_link, test_link_context, test_models, test_ros_faults_system, test_ros_hardware_process, test_ros_launch_system |
| Stop latch and watchdogs | SAF-001 to SAF-022 | 21 of 22 | console_drive.test, test_bench_console, test_console_app, test_driver_machine, test_first_link, test_link_context, test_ros_faults_system, test_ros_gamepad_system, test_ros_hardware_process, test_safety_gate, test_sketch_on_host, test_stop_latch |
| Logging | LOG-001 to LOG-008 | 8 of 8 | test_channels, test_console_app, test_first_link, test_log_sink, test_ros_hardware_process, test_stop_latch |
| State and diagnostics | DIA-001 to DIA-006 | 6 of 6 | test_console_app, test_driver_machine, test_ros_faults_system, test_ros_hardware_process, test_sketch_on_host, test_stop_latch |
| Life cycle and resilience | LCM-001 to LCM-013 | 10 of 13 | test_driver_machine, test_first_link, test_link_context, test_ros_hardware_process, test_ros_launch_system, test_ros_supervisor_system, test_supervisor_logic |
| LED matrix | MCU-001 to MCU-004 | 4 of 4 | test_ros_hardware_process, test_sketch_on_host, test_stop_latch |
| Console and gateway | CON-001 to CON-012 | 11 of 12 | console_drive.test, ros_adapter.test, ros_gateway.test, test_console_app, test_deployment |
| Deployment | DEP-001 to DEP-013 | 5 of 11 | test_deployment, test_link_context, test_ros_launch_system |
| Gamepad | PAD-001 to PAD-018 | 18 of 18 | test_board_lamp, test_gamepad, test_ros_gamepad_system |
| Design constraints | QLT-001 to QLT-011 | 6 of 6 | test_bench_console, test_board_lamp, test_channels, test_driver_machine, test_first_link, test_link_context, test_safety_gate, test_stop_latch |
<!-- END GENERATED -->

## 15. Platforms and dependencies

### 15.1 Platforms

The tier 1 platforms of ROS 2 Jazzy are Ubuntu 24.04 on amd64, Ubuntu 24.04 on arm64 and Windows 10 on amd64 (REP 2000). The rover itself runs one of them: Ubuntu 24.04 on arm64, in a container on the Arduino VENTUNO Q.

| Platform | What runs there | Evidence |
|---|---|---|
| Ubuntu 24.04, arm64 | the robot; every test, on the host and on ROS 2 | test image run on the board, 2026-11-29; bench records of the gamepad and of the base |
| Ubuntu 24.04, amd64 | every test, on the host and on ROS 2, with the simulated base | continuous integration, jobs `gate` and `ros-tests`, at every change |
| Windows, amd64 | the tests of the machines and of the models. Not collected there: the tests of the serial port, of the bench terminal, of the joystick device and of the lamp of the board, which are Linux devices | continuous integration, job `windows`, at every change |
| Windows, amd64, with ROS 2 Jazzy (RoboStack build) | build of the four packages; reading of the model and of the launch file; tests of the nodes against the simulated base. Not run there: the system tests of the gamepad and of the whole launch | continuous integration, job `windows-ros`, seen to pass on 2026-11-29; the nodes of the tests start there without the type description service, in which the client library ended at times with an access violation |

What is tied to Linux, and why: the joystick device (`/dev/input/js*`), the LED of the board (a file of `sysfs`), the socket of the router (a Unix socket) and the serial port of the bench tool (`termios`). They are the hardware of the rover. On another platform the software runs against the simulated base, without gamepad and without lamp, which are both optional at start.

### 15.2 Direct runtime dependencies

Quality level as each package declares it in the quality declaration file of its repository, read on 2026-11-29 on the branch named.

| Dependency | Used by | Declared level | Repository, branch, commit |
|---|---|---|---|
| `std_msgs` | `blackjack_base`, `blackjack_interfaces` | 1 | `ros2/common_interfaces`, jazzy, a941f14 |
| `std_srvs` | `blackjack_base` | 1 | as above |
| `geometry_msgs` | `blackjack_base` | 1 | as above |
| `sensor_msgs` | `blackjack_base` | 1 | as above |
| `nav_msgs` | `blackjack_base` | 1 | as above |
| `diagnostic_msgs` | `blackjack_base` | 1 | as above |
| `lifecycle_msgs` | `blackjack_base` | 1 | `ros2/rcl_interfaces`, jazzy, 7aa3caf |
| `builtin_interfaces` | `blackjack_interfaces` | 1 | as above |
| `rosidl_default_runtime` | `blackjack_interfaces` | 1 | `ros2/rosidl_defaults`, jazzy, 9749b59 |
| `rclpy` | `blackjack_base` | none declared | `ros2/rclpy`, jazzy, f4737a0: no declaration file |
| `tf2_ros` | `blackjack_base` | none declared | `ros2/geometry2`, jazzy, f702874: no declaration file |
| `launch_ros` | `blackjack_bringup` | none declared | `ros2/launch_ros`, jazzy, 97b7584: no declaration file |
| `robot_state_publisher` | `blackjack_description`, `blackjack_bringup` | none declared | `ros/robot_state_publisher`, jazzy, d1b994d: no declaration file |
| `xacro` | `blackjack_description`, `blackjack_bringup` | none declared | `ros/xacro`, ros2, da4b384: no declaration file |
| `robot_localization` | `blackjack_bringup`, option `fusion` | none declared | `cra-ros-pkg/robot_localization`, jazzy-devel, fea7fc3: no declaration file |
| `imu_filter_madgwick` | `blackjack_bringup`, option `fusion` | none declared | `CCNYRoboticsLab/imu_tools`, jazzy, 4b01d08: no declaration file |
| `rosbridge_server` | `blackjack_bringup`, option `gateway` | 3 | `RobotWebTools/rosbridge_suite`, ros2, f904e74 |
| `python3-msgpack` | `blackjack_base` | not a ROS package | library of the distribution of Ubuntu; it encodes the messages for the router of the board, used only on the path to the real hardware |

Consequence for the level of the packages: `blackjack_interfaces` depends only on packages of Level 1. `blackjack_base` cannot avoid `rclpy` and `tf2_ros`, which declare no level: both are parts of the ROS 2 core, released with every distribution and tested by its build farm, but REP 2004 counts the declared level. The fusion and the gateway are options of the launch file: the robot drives without them, and a system test proves it.
