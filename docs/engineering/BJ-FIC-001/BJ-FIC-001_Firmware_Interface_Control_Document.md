# BJ-FIC-001 Firmware Interface Control Document

| Field | Value |
|---|---|
| Document | BJ-FIC-001 |
| Title | Blackjack Rover - Serial interface of the firmware of the base, WV 0.96 BJ 0.9.9 |
| Revision | 0.51.0 |
| Date | 2026-12-12 |
| Status | Public engineering edition |
| Prepared by | Alessandro Pistella |
| Reference | SI units and ISO 80000-1:2022 (quantities and units); JSON, RFC 8259; BJ-ICD-001 chapter 4, of which this document is the detail |
| Checked against | the source SRC-59 at commit 2e7df97, by a tool that reads the command table and the command handler (chapter 8), 2026-12-09, basis: text read. Deviations: the commands of the arm, gimbal, file, mission, ESP-NOW and servo groups are listed from the source and were not exercised on the base |

## Public edition

Technical source revision 0.51.0. Public edition 1, 2026-12-13. Author: Alessandro Pistella.

The firmware source accompanying this edition is WV 0.96 BJ 0.9.9. The study preserves the progression from earlier trials to the later floor evidence; each result belongs to the build and conditions named with it. Acquisition names and clock references use public record identifiers. Times on plotted axes are elapsed times.

## 1. Purpose

This document describes the serial interface of the firmware of the base once and in full: every command the firmware accepts, every line it sends, with names, units and ranges. It has two parts. Chapters 3 to 5 describe the interface of the reference, as written in the source SRC-59 and as seen on the base; the whole command table, checked against the code, is annex A. Chapter 6 describes the lines added by this work. Code and tests of the firmware take names and numbers from here; BJ-ICD-001 chapter 4 stays the summary used by the rest of the project.

## 2. References

| Id | Document |
|---|---|
| BJ-FRS-001 | Requirements of the changed firmware |
| BJ-ICD-001 | Interface control document of the project, chapter 4 |
| SRC-59 | Source of the firmware of the base, commit 2e7df97, version 0.96: files `json_cmd.h` (numbers and example lines written by Waveshare) and `uart_ctrl.h` (the handler that runs the commands) |
| SRC-34 | Data sheet of the supply monitor INA219 |
| EV-1 | Bench record of 2026-11-27 and its six recorded runs |

## 3. Carrier and framing

| Item | Value | Source |
|---|---|---|
| Port | the first serial port of the ESP32 of the driver board | `Serial.begin(115200)` in the sketch |
| Speed and format | 115200 baud, 8 data bits, no parity, 1 stop bit | sketch; BJ-ICD-001 |
| Line sent by the firmware | one JSON object, then carriage return and line feed | `Serial.println` |
| Line accepted by the firmware | one JSON value and surrounding blanks before LF; only a complete T167 is recovered from damaged bytes | function `serialCtrl` |
| A line that is not valid JSON | dropped, with no answer | function `serialCtrl` |
| Field `T` | a whole number that chooses the command; a number with no code is dropped with no answer | handler |
| Echo of a command | off at power-on; command 143 switches it; it needs the information level 1 (command 605) | `uartCmdEcho`, `InfoPrint` |
| Longest line accepted | 4096 bytes before LF; on overflow send 1024 and discard through LF | `serialCtrl`, FW-D-063 and FW-D-064 |

## 4. Lines sent by the reference

### 4.1 Feedback line, `T` 1001

Sent every 50 ms at power-on (command 142 changes the interval, command 131 stops and starts it). Fields and order as in the code and in the 2362 lines recorded in EV-1; the longest recorded line is 159 bytes with its two end characters.

| Field | Meaning | In the code | Unit after conversion |
|---|---|---|---|
| `L`, `R` | reference speed of the left and right side | counts of one pass divided by the time of the pass | m/s; steps of 0.19 m/s |
| `ax`, `ay`, `az` | raw acceleration of the inertial unit | integers | x 9.80665 / 8192 gives m/s^2 (factor from BJ-ICD-001) |
| `gx`, `gy`, `gz` | raw angular rate | integers | x pi / (16.4 x 180) gives rad/s (factor from BJ-ICD-001, not confirmed by a measure) |
| `mx`, `my`, `mz` | raw magnetic field | integers | x 0.15e-6 gives T (factor from BJ-ICD-001, not confirmed by a measure) |
| `odl`, `odr` | travel of each side since power-on | metres times 100, cut to a whole number | x 0.01 gives m; resolution 10 mm |
| `v` | supply voltage of the driver board | volts times 100, cut to a whole number | x 0.01 gives V |

The comment of Waveshare in `json_cmd.h` shows `"v":11.0` and another order of the fields; the code and the base send what is in the table.

### 4.2 Other lines

| T | Sent when | Fields in the code | Note |
|---|---|---|---|
| 1002 | answer to command 126 | `r`, `p`, `y`, `q0`, `q1`, `q2`, `q3` | the reference sends `q0` to `q3` only (EV-1); the comment in `json_cmd.h` shows other fields. WV 0.96 BJ 0.9.4 sends `q0` to `q3` only, as the reference (FW-D-022) |
| 129 | answer to commands 127 and 128 | offsets of the inertial unit | the same number is the command that sets them |
| 139 | answer to command 139 | `L`, `R`: speed rate of each side | |
| 1003, 1004 | ESP-NOW received, ESP-NOW send status | `mac`, `megs`, `status` | not used |
| 1005 | error of a bus servo | `id`, `status` | arm and gimbal, not fitted |
| 1051 | feedback of the arm | joint values | sent by the arm module; the number is not in `json_cmd.h` |
| none | answer to command 405 | a JSON object with no `T`: `ip`, `rssi` and the WiFi settings | |
| none | answer to command 302 | the MAC address as plain text, not JSON | |

### 4.3 Text lines at start

Lines that are not JSON are sent at every start, before and between the first lines 1001. A host shall skip them. Read in `setup` of `firmware/ROS_Driver/ROS_Driver.ino` and in the functions it calls; `InfoPrint` is 1 at power-on in upstream and in WV 0.96 BJ 0.9.4, and 0 in the reference, which sends only the lines marked "always" (start recorded on 2026-12-09, 11 lines before the first line 1001).

| Order | Line | Sent |
|---|---|---|
| 0 | `BJ display ready: <tries> tries, <time> ms, answered <0 or 1>`: how many times the display was asked for its acknowledge before the first picture, the time since the start of the application, and whether it answered (DSP-016). Not in upstream and not in the reference. When a try is refused the I2C driver prints its own error lines before this one | always |
| 1 | `Initialization of the sensor returned: <text>`, `Device connected!`, `DMP enabled!` | always |
| 2 | `Initialize LittleFS for Flash files ctrl.`, then `LittleFS mount succeed.` or `LittleFS mount failed.` | `InfoPrint` 1 |
| 3 | `Initialize the pins used for 12V-switch ctrl.`, `Power up the servos.`, `ServoCtrl init UART2TTL...`, `ServoCtrl init succeed.`, `Bus servos status check...` | `InfoPrint` 1 |
| 4 | `{"T":1005,"id":11,"status":0}` when servo 11 does not answer | `InfoPrint` 1 |
| 5 | `Arm module disabled.` when the check failed and the module type is 0 (CMP-006); `Bus servos status check: failed.` when it failed with another module type; `All bus servos status checked.` when every servo answered. Upstream sends `All bus servos status checked.` in all three cases when `InfoPrint` is 1 | always |
| 6 | `Init failed, skip moveInit.` with no arm; `Reset joint torque to ST_TORQUE_MAX.` | `InfoPrint` 1 |
| 7 | `WiFi init.` and the lines of the WiFi mode stored in the flash (settings file, mode, name and password of the access point, progress of a connection) | `InfoPrint` 1 |
| 8 | `http & web init.`, `Server Starts.`, `ESP-NOW init.`, `IMU Calibrating`, the line 129 of the offsets, `UGV started.`, the MAC address, `Application initialization settings.` | `Server Starts.`, line 129 and the MAC address always; the others with `InfoPrint` 1 |
| 9 | content of the mission `boot`: `---=== File Content ===---` to `^^^ ^^^ ^^^ reading file: boot.mission ends. ^^^ ^^^ ^^^` | always |

The lines of order 7 depend on what is stored in the flash of the base and are not listed one by one; the whole start of WV 0.96 BJ 0.9.4 is recorded at FT-B04.

## 5. Commands of the reference that matter to Blackjack

The whole table is annex A. The commands below are the ones the project uses or must know; their behaviour was read in the code on 2026-12-08 and 2026-12-09.

| Line | Behaviour in the code of SRC-59 | Seen on the reference |
|---|---|---|
| `{"T":13,"X":<m/s>,"Z":<rad/s>}` | left set-point X - Z x 0.172 / 2, right set-point X + Z x 0.172 / 2, in m/s; the command is not applied when a side is outside -2.0 to 2.0 m/s; each side is multiplied by its speed rate; the regulator is switched on. It does not renew the motion time-out | the wheels stop about 3.1 s after one command: the reference renews the time-out (BJ-FRS-001, S1) |
| `{"T":1,"L":<m/s>,"R":<m/s>}` | set-points of the two sides; both fields must be numbers; renews the time-out | not used by Blackjack |
| `{"T":11,"L":<pwm>,"R":<pwm>}` | PWM of the two sides, -255 to 255, regulator off; renews the time-out | not used by Blackjack |
| `{"T":0}` | both set-points to zero; torque of the bus servos off. Nothing is held: the next motion command moves the wheels | as in the code (EV-1) |
| `{"T":999}` | the number is defined and has no code: no effect | no effect (EV-1) |
| `{"T":136,"cmd":<ms>}` | sets the heart-beat delay, the motion time-out; 3000 ms at power-on | not exercised |
| `{"T":2,"P":..,"I":..,"D":..,"L":..}` | gains of both regulators; 20, 2000, 0 at power-on; `L` is stored as the wind-up limit. WV 0.96 BJ 0.9.4 shows the three gains in use in the second line of screen 4, as in `PID  20 500 0` (DSP-021) | not exercised |
| `{"T":138,"L":..,"R":..}` | speed rate of each side, magnitude, at most 1 | not exercised |
| `{"T":126}` | sends line 1002 | quaternion only; WV 0.96 BJ 0.9.4 answers the same (FW-D-022) |
| `{"T":128}` | sends line 129 with `qc0` to `qc3` | as in the code (measured 2026-12-09) |
| `{"T":130}` | sends one line 1001, if the feedback interval has passed | not exercised |
| `{"T":131,"cmd":0 or 1}` | continuous feedback off, on; on at power-on | as in the code |
| `{"T":142,"cmd":<ms>}` | feedback interval, magnitude of the value; 50 ms at power-on | as in the code |
| `{"T":143,"cmd":0 or 1}` | echo of the commands off, on; off at power-on | as in the code |
| `{"T":3,"lineNum":0 to 3,"Text":".."}` | shows a custom text line on the display and stops the default screen | not exercised |
| `{"T":-3}` | display back to the default screen | not exercised |
| `{"T":403,..}`, `{"T":404,..}` | connect to a WiFi network: the loop is held, in steps of 500 ms, for up to 15000 ms; no regulator and no time-out run meanwhile | not exercised; BJ-FHA-001, FH-10 |
| `{"T":604}` | erases the stored settings, then waits 1000 ms | not exercised |
| `{"T":242,..}` | plays a mission from the flash memory: holds the loop while it plays | not exercised |
| `{"T":600}` | restarts the processor | not exercised |

Constants of the base in the code: wheel diameter 0.0800 m, 660 counts per turn, track width 0.172 m, PWM of 8 bits at 100 kHz, least PWM applied 23.

## 6. Lines added by WV 0.96 BJ 0.9.4

Numbers 145 to 199 and 1006 to 1040 are free in the table of SRC-59. Of the commands below only command 163 moves the wheels, under the conditions and with the stops of chapter 6.4 (BJ-FRS-001, CMP-004, SPD-024, SPD-025).

### 6.1 New commands
| `{"T":167}` | latch the wheel emergency from physical UART | line 1023 | SAF-006 |
| `{"T":168}` | rearm the emergency from physical UART, bridge stays cut | line 1023, includes one-use key | SAF-007 |


| Line | Meaning | Answer | Requirements |
|---|---|---|---|
| `{"T":150,"cmd":0 or 1}` | extended feedback off, on; off at power-on | none; with 1, line 1010 follows each line 1001 | EXT-001 |
| `{"T":151,"cmd":0, 1, 2 or 3}` | input of the regulator: 0 reference speed, 1 windowed speed, 2 period-based speed, 3 windowed speed with the feed-forward term of the map and no dead zone (SPD-009, SPD-010); 0 at power-on, and kept from then through an emergency, a stop and a rearm (it is a setting: SPD-004). Accepted only while both set-points are zero, also while the base is latched. What each input does and when a host chooses it: annex B. When taken, also for the input already in use, the display shows screen 4 at once, for 5 s: the screen RAW with input 0, the terrain in use with the number of the input with 1, 2 and 3; a refused command changes nothing on the display (FW-D-067) | line 1013 | SPD-004, SAF-004, SAF-005 |
| `{"T":152}` | ask the version | line 1011 | DIA-001 |
| `{"T":153}` | ask the diagnostic counters | line 1012 | DIA-002 |
| `{"T":154,"cmd":0 to 5}`, with 3 also `"ms":<period>` | diagnostics: 4 start, or start again from zero, the statistics of the pass time of the loop; 5 send them (line 1016), they go on; 1 start a recording of the events of the capture, 2 stop it, 3 send the recorded events, 0 leave the diagnostics. It renews the keepalive. `ms` is the time between two lines 1015, 0 to 1000 ms; 125 when the field is not given (2048 events take 16 s); with 0 the lines are sent as fast as the port reports room, which can hold the loop (FW-OI-028) | line 1014 (and line 1016 before it with `cmd` 5); with 3 accepted, lines 1015 and then a line 1014 with `cmd` 3 and state 40 | DIA-005 to DIA-007, DIA-009 |
| `{"T":155}` | keepalive of the diagnostics: with no command 154 or 155 for 2000 ms the diagnostics end by themselves. Up to four commands 154 and 155 that reach the base in the same pass of its loop are each answered, in their order; a fifth is dropped | line 1014 | DIA-005, DIA-008 |
| `{"T":156,"d":0 or 1,"al":<offset>,"bl":<slope>,"ar":<offset>,"br":<slope>}` | change the map of the output against the speed used by input 3, of the terrain in use, for one direction of motion: `d` 0 forward, 1 backward (forward when the field is missing); `al`, `bl` offset and slope of the left side, `ar`, `br` of the right side; output = offset + slope x size of the speed, output of full scale 255, speed in true m/s, at a supply of 11.32 V (the firmware scales it to the supply of now, SPD-015). Taken whole or not at all: only while both set-points are zero and the wheels are still, every offset from 0 to 60, every slope above 0 and up to 600, the four fields all given, `d` 0 or 1. Kept in the flash (SPD-020) | line 1017 | SPD-011, SPD-012 |
| `{"T":157,"d":0 or 1}` | read the map of the terrain in use for one direction of motion (forward when the field is missing) | line 1017 | SPD-012 |
| `{"T":158,"c":<coefficient>}` | change the coefficient of the terrain, which scales the share of travel a count loses (BJ-FAD-001, 3.4.4): 1 is the floor of the calibration (0.9765 of the nominal travel), 0 is the nominal wheel. Taken only while both set-points are zero, the wheels are still and no calibration cycle runs, from 0 to 3. Lost at the next start. The calibration with the tape (chapter 6.4) is made with 1 | line 1018 | SPD-014 |
| `{"T":159}` | read the adaptation in use | line 1018 | SPD-014, SPD-022 |
| `{"T":160,"cmd":0, 1, 2, 3, 4, 5, 6, 7, 8 or 9}`, with 7 also `"bf":<balance>,"bb":<balance>` | heading hold, fused heading and factory values (BJ-FAD-001, 3.4.5): 0 switch the hold off (the correction is then the value of the table); 1 switch it on (it is on at power-on); 5 switch the fused heading off (a hold then uses the gyro alone); 6 switch it on (it is on at power-on; the encoders are then used in a hold whose set-point is 0.20 m/s or less in size, on a terrain whose side balance for the direction of the hold is known from four legs); 5 and 6 are taken at any time, are kept through an emergency, and act from the next hold; 7 puts in use two side balances given by the host, `bf` for the motion forward and `bb` for the motion backward, whole numbers of parts per hundred thousand from -5000 to 5000 (-1800 is -1.8 percent): while they are in use the fused heading works in every hold with the one of the direction of that hold, whatever the base has found and also when it has found none; with a field missing or beyond its limits the command is refused (`ok` 0) and what was given stays; 8 ends their use; 7 and 8 are taken at any time, act from the next hold, are kept through an emergency and are lost at power-off, and change nothing of what is stored (SPD-031; new in WV 0.96 BJ 0.9.6, a setting for trials on the floor); 9 writes the two balances given by 7 in place of the stored ones of the terrain in use, each as a balance of 4 legs with an uncertainty of 30: it is taken only while balances are given, while both set-points are zero, the wheels are still and no calibration cycle runs, the calibration is then written to the flash, and the given ones stay in use until 8 (SPD-032; new in WV 0.96 BJ 0.9.7); 2 put the factory values back in the two tables of the steering correction of the terrain in use and take their uncertainties and the two side balances away, so that the next runs find them again; 3 put the factory values back in the whole calibration of the terrain in use (correction, travel, maps); 4 in the calibration of the five terrains. 2, 3 and 4 are taken only while both set-points are zero, the wheels are still and no calibration cycle runs, and the calibration is then written to the flash | line 1019 | SPD-020, SPD-021, SPD-029, SPD-031, SPD-032 |
| `{"T":161}` | read the state of the heading hold and the two tables of the terrain in use | line 1019 | SPD-021 |
| `{"T":162,"d":0 or 1,"i":<point>,"k":<travel>}` | set one point of the tables of the travel of one count of the terrain in use: `d` 0 forward, 1 backward; `i` the point, 0 to 5, at 0.02, 0.05, 0.10, 0.15, 0.30 and 0.50 m/s; `k` the travel of one count over the nominal one, in parts per ten thousand, from 9000 to 10500 (9765 is the factory value). Taken only while both set-points are zero, the wheels are still and no calibration cycle runs, the three fields all given. Kept in the flash (SPD-020) | line 1018 | SPD-014, SPD-022 |
| `{"T":163,"cmd":1,"i":<point>,"mm":<length>,"dry":0 or 1}` | start one calibration cycle (chapter 6.4): a leg forward and a leg backward at the speed of the point `i` (0 to 5: 0.02, 0.05, 0.10, 0.15, 0.30, 0.50 m/s), on the terrain in use, each of `mm` millimetres (1000 to 3000; 1000 when the field is missing). A field `i`, `mm` or `dry` that is there and is not a whole number of zero or more is refused (13). THIS COMMAND MOVES THE WHEELS. With `dry` 1 (0 when the field is missing) the cycle is a dry run: it is run whole and nothing is learned or stored (for the rover on its stand). Taken only while no cycle runs, both set-points are zero, the wheels are still, the input of the regulator is 3, the hold is on, the zero of the gyro is valid and the machine of the heading is in IDLE. A start that comes during an emergency or an error is refused at once and is never carried out later | line 1020; then a line 1021 after each leg and a line 1020 at the end | CMP-004, SPD-024, SPD-027 |
| `{"T":163,"cmd":0}` | stop the calibration cycle at once: both set-points to zero. Always taken, never lost: a start read after it and before it is carried out is refused. While a cycle runs every command 163 whose `cmd` is not 1 is this stop, the field missing or malformed included; with no cycle such a command is a start with a wrong field (13) | line 1020 with `cmd` 163 at once, then the line 1020 with `cmd` 0 of the end of the cycle | SPD-025, SPD-027 |
| `{"T":164}` | read the state of the calibration; while a cycle runs it is also its keepalive: with no command 163 or 164 for 500 ms the cycle is stopped | line 1020; two read in one pass of the loop get one line | SPD-025, SPD-027 |
| `{"T":165,"ter":<terrain>}` | choose the terrain in use: 0 HARD FLOOR, 1 CARPET, 2 ASPHALT, 3 GRASS, 4 GRAVEL. Taken only while both set-points are zero, the wheels are still and no calibration cycle runs. Kept in the flash: it is the terrain in use at the next start. When taken, also for the terrain already in use, the display shows screen 4 at once, for 5 s, and then goes on with its turn: with input 1, 2 or 3 the icon and the name of the terrain and the number of the input, with input 0 the screen RAW, where the terrain is named only as the one of the travel (`ODO`); a refused command changes nothing on the display; a custom text of command 3 stays and the terrain is not shown (FW-D-065, FW-D-067) | line 1022 | SPD-023, DSP-021 |
| `{"T":166}` | read the terrain in use and what of it is calibrated | line 1022 | SPD-023 |

### 6.2 Extended line, `T` 1010

Sent after each line 1001 while the extended feedback is on. Fields in this order. The ranges are the ones used for the byte budget of EXT-007 and hold for 24 hours from power-on.

| Field | Meaning | Unit and form | Range for the budget | Requirements |
|---|---|---|---|---|
| `n` | counter of the lines 1010 | whole number, grows by one | 0 to 9999999 | EXT-006 |
| `t` | time of the board since power-on | microseconds, whole number, 64 bit | 0 to 86400000000 | EXT-003 |
| `cl`, `cr` | count of the left and right side | counts, signed whole number; one count is 0.3808 mm | -99999999 to 99999999 | EXT-004 |
| `wl`, `wr` | windowed speed | m/s, four decimals | -2.0000 to 2.0000 | SPD-003 |
| `pl`, `pr` | period-based speed | m/s, four decimals | -2.0000 to 2.0000 | CAP-007 |
| `el`, `er` | time of the last mark (a rising edge of the captured phase that brought the captured count to a new value) | ticks of the capture clock, unsigned 32 bit, starts again from zero after 4294967295; the rate of the clock is in line 1011 | 0 to 4294967295 | CAP-003 |
| `nl`, `nr` | captured count: both edges of the captured phase, decoded as the pulse counter decodes them | signed whole number; one count is 0.3808 mm, as `cl`, `cr`; the difference from `cl`, `cr` stays constant | -49999999 to 49999999 | CAP-002, CAP-003 |
| `mv` | supply voltage of the driver board, last reading | millivolts, whole number | 0 to 16000 | PWR-006 |
| `ma` | supply current, last reading | milliamperes, signed whole number | -32000 to 32000 | PWR-006 |
| `mah` | charge since power-on, not counted while the battery is charged (PWR-014) | milliampere-hours, two decimals | 0 to 99999.99 | PWR-008 |
| `mwh` | energy since power-on, not counted while the battery is charged (PWR-014) | milliwatt-hours, two decimals | 0 to 999999.99 | PWR-008 |
| `ovf` | readings of the supply monitor at the limit of its range | whole number | 0 to 99 | PWR-009 |
| `reg` | input of the regulator | 0, 1, 2 or 3 | 0 to 3 | EXT-008 |
| `ol`, `or` | last output given to the motor driver of the left and right side by the regulator in use | signed whole number, full scale 255; 0 when the side is at rest with a set-point of zero and, with inputs 0, 1 and 2, when the output of the regulator is below the threshold of 23; with input 0 it is the output of the regulator of Waveshare; with input 3 it is the feed-forward term plus the output of the regulator | -255 to 255 | EXT-009 |

Example: `{"T":1010,"n":123456,"t":6172800000,"cl":-123456,"cr":123456,"wl":0.1502,"wr":0.1498,"pl":0.1501,"pr":0.1499,"el":1234567890,"er":1234567891,"nl":61728,"nr":61728,"mv":12034,"ma":1234,"mah":123.45,"mwh":1485.67,"ovf":0,"reg":1,"ol":41,"or":-41}`

Byte budget (EXT-007): the longest line 1010 with the ranges above is 275 bytes with its two end characters, the example is 246; with the longest line 1001 recorded, 159 bytes, 20 pairs per second are 8680 bytes per second, against a limit of 8700 and 11520 carried by the port.

The power is not in the line: it is `mv` times `ma`. The age of the reading is not in the line: the supply monitor is read every 75 ms (FW-D-019).

### 6.3 Answers

| Line | Fields | Requirements |
|---|---|---|
| `{"T":1011,"fw":"WV 0.96 BJ 0.9.9","git":"<commit>","cap":<Hz>,"win":75}` | `fw` name of the version; `git` the commit of the private repository the firmware was built from, 12 characters; `cap` rate of the capture clock in hertz; `win` window of the speed and period of the readings in milliseconds | DIA-001 |
| `{"T":1012,"pmax":<us>,"dl":<n>,"dr":<n>,"ovf":<n>,"chg":0 or 1,"bat":<state>,"rest":<mV>,"pct":<percent>}` | `pmax` longest pass since power-on, microseconds; `dl`, `dr` counted differences between the captured count and the count of the left and right side; `ovf` readings of the supply monitor at the limit of its range; `chg` 1 while the battery is being charged; `bat` state of the machine of the battery: 40 COOLDOWN (also at power-on), 20 IDLE, 30 DISCHARGE, 50 CHARGE; `rest` last sample of the supply voltage taken in IDLE or in CHARGE, millivolts, the median of ten readings, 0 before the first one; `pct` charge left, 0 to 100, from the samples of IDLE on the scale of PWR-015, -1 while not known | DIA-002, CAP-008, PWR-009, PWR-012, PWR-013, PWR-014, PWR-015 |
| `{"T":1013,"cmd":151,"ok":0 or 1,"reg":<input>}` | answer to command 151: `ok` 1 accepted, 0 refused because a set-point is not zero; `reg` the input in use after the command | SAF-005 |
| `{"T":1014,"cmd":154 or 155,"ok":0 or 1,"st":<state>,"n":<events>,"cap":2048,"lost":<events>,"tx":<bytes>,"wmax":<us>}` | answer to commands 154 and 155, and end of a dump (then `cmd` is 3 and `st` is 40): `ok` 1 accepted, 0 refused (not allowed in this state, or no memory); `st` state of the diagnostic machine: 20 IDLE, 30 RECORDING, 40 HOLDING, 50 DUMPING, 60 TIMING; `n` events stored; `cap` events that can be stored; `lost` events that came with the store full; `tx` free bytes that the serial port reports at the moment of the answer; `wmax` longest time one write of a line 1015 took since the last dump began, microseconds | DIA-005, DIA-006 |
| `{"T":1015,"i":<index>,"d":"<hexadecimal>"}` | events of a recording, in their order: `i` index of the first event of the line, from 0; `d` up to 16 events of 14 hexadecimal digits each: 8 digits time of the capture clock, 4 digits lowest 16 bits of the captured count after the event, 2 digits flags (bit 0 side, 0 left and 1 right; bit 1 kind of edge, 1 rising; bit 2 level of the captured phase read; bit 3 level of the other phase read; bit 4 accepted; bit 5 step positive) | DIA-007 |
| `{"T":1016,"n":<passes>,"min":<us>,"max":<us>,"sum":<us>,"w":250,"f":<first bin>,"b":[<count>,...]}` | statistics of the pass time since the last command 154 with `cmd` 4: `n` passes counted; `min`, `max` least and longest pass, microseconds; `sum` sum of the times, microseconds (the mean is `sum` over `n`); `w` width of a bin, microseconds; `f` index of the first bin sent; `b` counts of the bins from `f` to the last that is not empty: bin `k` holds the passes from `k` times 250 us to less than `k + 1` times 250 us, bin 63 those of 15750 us or more. With no pass counted `b` is empty | DIA-010 |
| `{"T":1017,"cmd":156 or 157,"ok":0 or 1,"ter":<terrain>,"d":0 or 1,"al":<offset>,"bl":<slope>,"ar":<offset>,"br":<slope>}` | answer to the commands 156 and 157: `ter` the terrain in use; `d` the direction (0 forward, 1 backward) and the map of that direction in use after the command, one decimal; `ok` 0 when the command was refused (a change not at rest or during a calibration cycle, a value outside its limits, a field missing, or a `d` that is neither 0 nor 1: the line then carries the forward map) | SPD-011, SPD-012 |
| `{"T":1018,"cmd":158, 159 or 162,"ok":0 or 1,"ter":<terrain>,"c":<coefficient>,"kf":[<six values>],"kb":[<six values>]}` | answer to the commands 158, 159 and 162: `ter` the terrain in use; `c` coefficient of the terrain in use after the command, two decimals; `kf` and `kb` the tables of the travel of one count over the nominal one, forward and backward, at 0.02, 0.05, 0.10, 0.15, 0.30 and 0.50 m/s, in parts per ten thousand (9765 as factory value; the travel in use is 1 - c x (1 - k)); `ok` 0 when a change was refused (not at rest, during a calibration cycle, a value outside its limits, or a field missing) | SPD-013, SPD-014, SPD-022 |
| `{"T":1019,"cmd":160 or 161,"ok":0 or 1,"st":<state>,"hold":0 or 1,"zv":0 or 1,"zero":<counts>,"ter":<terrain>,"d":0 or 1,"th":<degrees>,"u":<correction>,"tr":[<six values>],"tb":[<six values>],"saved":0 or 1,"fu":0 or 1,"fz":0, 1 or 2,"gb":<bias>,"ge":<slips>,"kf":<balance>,"uf":<uncertainty>,"nf":<legs>,"kb":<balance>,"ub":<uncertainty>,"nb":<legs>,"bt":0 or 1,"bf":<balance>,"bb":<balance>}` | answer to the commands 160 and 161: `st` state of the machine HEADING when the command was carried out (20 IDLE, 30 HOLD, 40 FREE; the state SAVE lasts one pass and answers in the next); `hold` 1 while the hold is on; `zv` 1 when the zero of the gyro is valid; `zero` the zero, counts of the gyro, two decimals; `ter` the terrain in use; `d` direction of the hold in progress or of the last one (0 forward, 1 backward); `th` its heading, degrees, to the left positive, two decimals; `u` steering correction now (zero at rest and with input 0); `tr` and `tb` the tables of the steering correction of the terrain in use, forward and backward, at 0.02, 0.05, 0.10, 0.15, 0.30 and 0.50 m/s; `u`, `tr` and `tb` in parts per ten thousand of the speed (the right side larger in size when positive); `saved` 1 when the calibration in use is the one in the flash; `bt` 1 while the side balances given by the host are in use (command 160 with 7), `bf` and `bb` those balances, forward and backward, parts per hundred thousand, as last given (0 when none was); `fu` 1 while the fused heading is switched on; `fz` of the hold in progress or of the last one: 0 the encoders not used, 1 used (when that hold began the fused heading was on, the side balance was known to 0.30 percent from two cycles and the set-point was 0.20 m/s or less in size), 2 used and then dropped in that hold, which went on with the gyro alone (the bias stayed at its limit of 0.25 degrees per second for 2 s: the stored balance is not the one of the rover, or the zero of the gyro is off by more than that, or both by less; `th` is from then the heading of the gyro alone; chapter 6.4); `gb` bias of the gyro found in that hold, thousandths of a degree per second (0 after the encoders were dropped); `ge` times the encoders started again in it (a slip); `kf` side balance of the terrain in use for the motion forward, parts per hundred thousand (the right side travels that share more than it counts; 0 when not known); `uf` its uncertainty, parts per ten thousand, 1 to 250, 255 when not known; `nf` the legs behind it, 0 when not known, 8 at most; `kb`, `ub`, `nb` the same for the motion backward (until WV 0.96 BJ 0.9.6 one balance for both: `bal`, `bq`, `bn`); `ok` 0 when a command was refused (a `cmd` that is not 0 to 9; 7 with a field missing or beyond its limits; 9 with no balance given; 2, 3, 4 or 9 while not at rest or during a calibration cycle) | SPD-017 to SPD-021, SPD-028, SPD-029 |
| `{"T":1020,"cmd":163, 164 or 0,"ok":0 or 1,"st":<state>,"ter":<terrain>,"i":<point>,"d":0 or 1,"res":<result>,"n":<cycles>,"mm":<travel>,"tk":0 or 1}` | state of the calibration: answer to the commands 163 and 164, and sent with `cmd` 0, not asked, when a cycle ends. `st` state of the machine CALIB when the line is written (20 IDLE, 30 PREPARE, 40 OUT, 50 REST_OUT, 60 BACK, 70 REST_BACK; the state 80 ABORT lasts one pass and is never in a line; 0 or 10 while the machine starts, 9000 in an emergency, 99999 in an error, 10000 in a failure); `ter`, `i`, `d` terrain, point and direction of the cycle in progress or of the last one; `res` its result: 0 no cycle yet, 1 in progress, 2 completed; a start refused: 10 not at rest, or the end of a cycle that was cut not settled yet (`tk` 1), 11 the input is not 3 or the regulator does not drive the wheels, 12 the hold is off or the zero is not valid, 13 a field outside its limits, 14 a cycle already runs, a stop is being carried out or another start waits, 15 the machine of the heading is not in IDLE (it is writing the flash: send the start again), 20 a stop came before the start was carried out, 22 a command that ends a cycle (see 22 below) was read in the same step of the machine, before or after the start, 27 an emergency or an error of the machine (a UART T167 raises the emergency); a cycle ended before its time: 12 no steady block of the gyro within 16 s of a rest (the rover was handled, or the gyro is not quiet), 20 by command 163 with `cmd` 0, 21 keepalive missing for 500 ms, 22 any command of the reference (`T` not 150 to 166) other than three readings (126, 130, 139) and four settings of the lines that the base sends (131, 142, 143, 605) (the commands 0 and 115 are carried out; every other one is not carried out at all during a cycle, nor after a cycle that was cut until its end is settled), a command of Blackjack that came by the radio, the regulator taken away, or a set-point changed by the time-out, 23 a leg too long in time, 24 heading hold not in force or switched off, 25 a rest not reached in 10 s, 26 the input no longer 3, 27 an emergency or an error of the machine (the line is then sent when the machine works again, with `st` 10), 28 the base did not take the set-point given (the speed rate of command 138 is not 1), 29 a side of the rover does not advance (from 2 s into a leg, less than a quarter of the travel its speed asks), 30 the heading of the hold beyond 5 degrees, 31 the steering correction at its limit over more than 0.3 m; `n` cycles completed since power-on; `mm` travel of the leg in progress or of the last one, millimetres; `tk` 1 while the commands of the reference are not carried out (a cycle runs, or the end of one that was cut is not settled yet: chapter 6.4), 0 otherwise | SPD-024, SPD-025, SPD-027 |
| `{"T":1021,"ter":<terrain>,"i":<point>,"d":0 or 1,"nl":<counts>,"nr":<counts>,"mm":<travel>,"ro":<roll-out>,"ms":<duration>,"vl":<speed>,"vr":<speed>,"ol":<output>,"or":<output>,"mv":<supply>,"u":<correction>,"du":<change>,"hr":<heading>,"ys":<shift>,"zs":<zero shift>,"lrn":0, 1, 2 or 3,"q":<uncertainty>,"th":<heading>,"gy":<heading>,"gb":<bias>,"ge":<slips>,"fz":0, 1 or 2}` | record of one leg of a calibration cycle, sent at the end of the rest that follows it: `d` 0 the leg forward, 1 the leg backward; `nl`, `nr` size of the counts of the left and of the right side from the start of the leg to rest; `mm` travel summed by the base from the start of the leg to rest, millimetres: what a tape reads; `ro` the part of `mm` made after the set-points went to zero (roll-out), millimetres; `ms` duration of the leg to the moment the set-points went to zero, milliseconds; over the part of the leg after its first 0.3 m: `vl`, `vr` mean size of the windowed speed, mm/s, `ol`, `or` mean size of the applied output, `mv` mean supply voltage, millivolts; `u` integral term of the hold at the end of the leg and `du` its difference from the value the table had before the leg, parts per ten thousand of the speed; `hr` root mean square of the heading after the first 0.3 m, hundredths of a degree; `ys` side shift summed from the heading and the travel, millimetres, positive to the left of the forward direction in both legs (so that the same place gives the same sign in the two legs); `zs` change of the zero of the gyro across the leg, thousandths of a degree per second; `lrn` 0 no hold at this speed (below 0.04 m/s), 1 the table took `du` and the uncertainty was stored, 2 nothing learned (the leg was not covered by one hold of 0.98 m or more and of 0.9 of its travel, both counted to where the set-points went to zero, or the encoders were dropped in its hold, `fz` 2), 3 a dry run (nothing learned or stored; `u`, `du`, `hr`, `ys` are those of the leg); `q` uncertainty of the correction (chapter 6.4), parts per ten thousand of the speed, 0 to 250, or 255 when `lrn` is not 1; of the one hold that covered the leg (all zero when no one hold did): `th` heading at its end, hundredths of a degree, to the left positive; `gy` the same as the gyro alone gave it, with the zero of the rest before the leg; `gb` bias of the gyro found in it, thousandths of a degree per second; `ge` times the encoders started again in it; `fz` 0 the encoders not used, 1 used, 2 used and then dropped, as in line 1019 | SPD-026, SPD-029 |
| `{"T":1025,"ter":<terrain>,"i":<point>,"rf":<result>,"ef":<balance>,"rb":<result>,"eb":<balance>,"kf":<balance>,"uf":<uncertainty>,"nf":<legs>,"kb":<balance>,"ub":<uncertainty>,"nb":<legs>,"use":0 to 3}` | what the two legs of a completed calibration cycle found of the side balance of their direction, sent not asked after the line 1021 of the leg backward and before the line 1020 that ends the cycle; a cycle that was cut sends none. `rf` for the leg forward and `rb` for the leg backward: 0 nothing found (the leg not covered by one hold, or a speed with no hold), 1 found and taken into the stored balance of its direction, whose legs go up by one (8 at most), 2 found beyond 5 percent and not stored, 3 found in a dry run and not stored, 4 the encoders started again in the leg (a slip) and nothing stored, 7 found by a leg too slow to count (a point below 0.30 m/s) and not stored, 8 found more than 1.80 percent from a stored balance that has 4 legs or more behind it: held back and remembered, the stored one is as it was and stays in use, 5 found so for the second leg in a row, within 1.80 percent of the one held back: the mean of the two took the place of the stored balance, with 2 legs behind it, and is not used until it has 4 (the rover or the floor has changed; the host does nothing but go on with its cycles). When more than one reason to store nothing holds, the one said is the first of 4, 2, 3, 7, 8. The result 6 of WV 0.96 BJ 0.9.4 to 0.9.6 is no longer given, and the fields `res`, `eps`, `sg`, `gb`, `bal`, `bq`, `bn` of that line are gone. `ef`, `eb` the balance the leg found, parts per hundred thousand, within 99999 in size (zero with 0 and 4); `kf`, `uf`, `nf`, `kb`, `ub`, `nb` the two balances stored for the terrain after the cycle, as in line 1019; `use` which of them the fused heading may use (an uncertainty of 30 or less: 4 legs or more), at 0.20 m/s or less: 0 none, 1 forward, 2 backward, 3 both | SPD-030 |
| `{"T":1022,"cmd":165 or 166,"ok":0 or 1,"ter":<terrain>,"name":"<name>","qf":[<six values>],"qb":[<six values>],"ks":<bits>,"ms":<bits>,"saved":0 or 1,"kf":<balance>,"uf":<uncertainty>,"nf":<legs>,"kb":<balance>,"ub":<uncertainty>,"nb":<legs>}` | answer to the commands 165 and 166: `ter` the terrain in use and `name` its name; `qf`, `qb` uncertainty of the six points of the correction, forward and backward (SPD-026), 255 for a point never calibrated; `ks` which points of the travel were set by command 162: bit 0 to 5 the forward points, bit 6 to 11 the backward ones; `ms` which maps were set by command 156: bit 0 forward, bit 1 backward; `saved` 1 when the calibration in use is the one in the flash; `kf`, `uf`, `nf`, `kb`, `ub`, `nb` the two side balances of the terrain in use, as in line 1019; `ok` 0 when a choice was refused (not at rest, a cycle running, or `ter` not 0 to 4) | SPD-020, SPD-023, SPD-028 |

### 6.4 Calibration: how a host uses it

What is calibrated, per terrain, per direction of motion and per speed (0.02, 0.05, 0.10, 0.15, 0.30, 0.50 m/s): the steering correction that keeps the rover straight (found by the base with its gyro), the travel of one count (found with a tape, sent by the host) and the map of the output (computed by the host from the records of the base). The base keeps everything in its flash. Derivation and limits: BJ-FST-001, chapters 18 to 21. Nothing of this chapter has been run on the rover yet: the numbers of distance and of time are those of the design and of its model, and FT-B22 of BJ-FTP-001 measures them.

What the operator does, before the first cycle:

1. The lane: straight and level, of the terrain to calibrate, free for the length of the leg plus 1 m beyond each end, and 0.5 m to each side. The margin is the stopping distance: in the worst case (the host lost at 0.5 m/s) the base commands the stop after 0.5 s, 0.25 m of travel, and the rover then rolls out: in the records of 2026-12-09 and 2026-12-10 (one run per speed, the travel of the counts after the host sent the zero speed) the rover rolled 178 mm from 0.50 m/s, 103 mm from 0.30, 38 mm from 0.15, 9 to 15 mm from 0.10 (first values, not a measurement of the stopping distance, which FT-B22 makes). To the side: a rover that leaves its line is stopped when the heading of the hold passes 5 degrees or the correction stays at its limit for 0.3 m; before that it can be at most 0.26 m to the side at the end of a leg of 3 m (0.09 m for a leg of 1 m) by the heading that the gyro reads. That bound does not cover an error of the zero of the gyro, which the hold cancels with its correction and neither stop sees. The correction is limited to 10 percent around zero, not around what the rover needs, so the room depends on the sign of the error: with the factory table (0.024 at 0.10 m/s) up to 1.6 x 0.076 = 0.12 per metre of true curvature one way and 1.6 x 0.124 = 0.20 per metre the other, which as plain sums are 0.06 and 0.10 m to the side over a leg of 1 m, and 0.55 and 0.89 m over one of 3 m (the fourth review, with the law of the hold stepped and the stops of the cycle: 0.04 to 0.06 m over 1 m, 0.44 to 0.46 m and 0.67 to 0.72 m over 3 m, with the rover turned by up to 30 degrees): over 3 m more than the lane. So: legs of 1 m (the default) until the zero is known good, which the tool shows for each cycle as half the difference between the two directions; and at 0.02 m/s, where there is no hold and neither stop exists, legs of 1 m only, with the person at the rover watching the line. A start line across the lane, and a mark on the rover (the front edge of the chassis) to read against it.
2. The rover on the start line, square to the lane, all wheels on the terrain, battery above 11 V (line 1001, field `v`). A person stays at the rover, with a hand near its switch, for the whole procedure.
3. The rover at rest and not touched until `zv` is 1 in line 1019: the base finds the zero of its gyro at rest, 3 s after power-on at the earliest (1 s of quiet and 100 readings). A zero that was taken wrong, or that has moved, is found again from 5 s of steady readings at rest, so after the rover was handled wait 11 s (two blocks of a little more than 5 s: the first may hold the handling). It must not be touched during the rests of a cycle either: each rest ends when a whole steady block of 250 readings of the gyro (5 s) has been taken in it, and its mean is the zero for the leg that follows and for the record of the leg that ended. A rover that is handled or shaken in a rest gives no steady block: the rest goes on to the next steady one, and after 16 s continuously at rest without a timely accepted block the cycle ends with result 12. What the block does not see is a slow steady turn of less than 5 degrees per second for its whole 5 s; the check from outside for that is the difference between the two directions that the tool prints.
4. The coefficient of the terrain at 1.00 (line 1018, field `c`; it is 1.00 at power-on) and the speed rate of the reference at 1 (command 138 not used): the sums of the travel below hold for these only, and the base ends a cycle that finds a speed rate that is not 1 (result 28).
5. The gains of the speed regulator: from WV 0.96 BJ 0.9.8 the integral gain of command 2 is the gain at set-points up to 0.075 m/s, and the base uses a quarter of it from 0.30 m/s (SPD-033). The floor runs of 0.9.8 and 0.9.9 were made with P 20, I 2000, D 0, the values the base has at power-on: at 0.30 m/s and above that is the I 500 of the floor runs before 0.9.8, from which the factory map and the answer of the rover come. The tool sends `{"T":2,"P":20,"I":2000,"D":0,"L":255}` before the first cycle and writes it in its log; a host that calibrates does the same or sends no command 2 at all, before the cycle (command 2 during a cycle ends it), and uses the same gains when it drives on that calibration. A host that still sends I 500, as this rule said until revision 0.48.0, gets 125 at 0.30 m/s and above.
6. A tape along the lane, its zero at the start line.

| Step | Host sends | Base answers | Notes |
|---|---|---|---|
| 1. Terrain | `{"T":165,"ter":0}` | line 1022, `ok` 1 | once; kept in the flash; the display shows screen 4 at once, for 5 s |
| 2. Input | `{"T":151,"cmd":3}` | line 1013 | the calibration is made with the input it serves |
| 3. Start, one speed | `{"T":163,"cmd":1,"i":2,"mm":1000}` | line 1020 with `cmd` 163, `ok` 1, `res` 1 | `ok` 0: nothing moves, `res` says why (10 to 15, 20, 22, 27); a line 1020 with `cmd` 164 is the answer to a keepalive, not to the start |
| 4. Keepalive | `{"T":164}` every 200 ms | line 1020: `st` 30, 40, 50, 60, 70 in turn, `mm` growing | with none for 500 ms the base stops the cycle |
| 5. Leg forward done | - | line 1021 with `d` 0 | sent after one accepted gyro block, nominally 5 s after rest begins if the first block passes; read the tape now (L) |
| 6. Leg backward done | - | line 1021 with `d` 1, then line 1020 with `cmd` 0, `res` 2, `st` 20 | the cycle is over; the keepalive may stop; read the tape (r) |
| 7. Decide | - | - | Below 0.15 m/s record one complete pair without a score verdict. From 0.15 m/s use `lrn` 1 and `q` at or below the target in both lines 1021. Repeat as needed, up to eight cycles by default |

A nominal 1 m example with the first block accepted in each phase uses three rests of 5 s (the first from the start, the other two from the moment the rover is at rest) and two legs: about 115 s at 0.02 m/s, 55 s at 0.05, 35 s at 0.10, 28 s at 0.15, 22 s at 0.30 and 19 s at 0.50 m/s, plus the two roll-outs (about 1 s each from 0.50 m/s), by the sum of those times and not by a measurement. During a cycle the display shows screen 4 with the speed and the phase ("RUN  0.10 OUT", "BACK", "REST"). The leg backward is stopped at the travel at which the leg forward was stopped, so that the rover, rolling out as it did forward, comes to rest near the start line and the next cycle starts from about the same place: each stop falls within one step of 20 ms, so the rover rests up to 10 mm behind the line at 0.50 m/s, less at lower speeds, plus any difference between its two roll-outs. Put it back on the line by hand only between cycles, and then wait 11 s. While cycles follow each other the display stays on screen 4: the battery is on line 1001 (field `v`).

The uncertainty `q`. It says how far the steering correction has settled, in parts per ten thousand of the speed: 1.5 times the change the last leg made to the table, plus what the change of the zero of the gyro across the leg is worth. It is a measure of repeatability, not of truth, and it rests on three things that the base cannot check by itself. First, the factor 1.5 bounds the error left after a leg (in the model at most 1.40 times the last change for a hold of 1 m, 1.47 for one of 0.98 m) for an answer of the rover between 0.7 and 3.2 per metre and a hold of 0.98 m or more; the answer is an estimate from one run forward on the hard floor at 0.10 m/s (1.4 to 1.8 per metre, 1.2 to 2.0 with the spread of that run; the study asks three commanded values at two speeds before it is called measured) and is not known on the other terrains, backward or at the other speeds; a leg whose hold is shorter than 0.98 m teaches nothing, so a leg that teaches always has an uncertainty. Second, the term of the zero sees a zero that moved between the rest before the leg and the rest after it; a constant error of the zero is not seen: it moves the forward and the backward value in opposite ways, by the error in radians per second divided by the speed and by the answer (0.01 degrees per second at 0.10 m/s: 11 parts). The tool prints, for each cycle, half the difference between the two directions and the zero error that would give all of it: a value that changes sign with the direction and grows as the speed falls points to the zero, not to the rover. Third, the uncertainty says nothing of the travel per count nor of the map. A `q` of 20 is 0.2 percent of the speed: about 1.6 mm of side shift per metre with the answer estimated on the hard floor. For the fixed-zero model, three or four 1 m cycles from an error of 1 percent bring `q` to 20 for an answer of 0.7 to 3.2 per metre. From 2 percent the model gives four or five cycles (BJ-FST-001 19.3). The observed cross-run drift of 0.042 degrees per second, used as an illustration, would contribute 92, 46 and 31 parts at 0.05, 0.10 and 0.15 m/s. Repeat up to eight times by default at the trial speeds from 0.15 m/s. A plateau can reflect gyro drift, terrain or the controller. Record the two score components and path error to interpret it.

`lrn` 2 means that the leg taught nothing: the hold was lost and taken again in the first second of the leg (later it ends the cycle, result 24), or it began late and covered less than 0.98 m or less than 0.9 of the leg. In the leg forward a hold that begins within 0.05 m moves the end of the leg by as much, so a leg of 1000 mm teaches; the leg backward ends where the leg forward was stopped whatever its own hold did, so a hold that begins some centimetres into the leg backward can leave it below 0.98 m (`lrn` 2 for that leg; on the simulated rovers the hold begins within 4 mm in both directions). A rover that needs more correction than the hold may give does not reach `lrn` 2: the cycle ends with result 31 when the correction has been at its limit of 10 percent for 0.3 m, the cut leg teaches nothing, and the next cycle ends in the same place. In the model this happens from a need of about 8 percent of the speed (7.6 to 9.6 with the answer and the length of the leg): such a rover cannot be calibrated by cycles, look at the wheels, at the tracks and at the floor. At 0.02 m/s there is no hold (`lrn` 0, `q` 255): the cycle gives the counts and the outputs only.

The travel of one count, with a tape, once per speed in the first cycle: L the distance from the start line to the mark of the rover at rest after the leg forward, r how far the mark stands from the start line at rest after the leg backward (positive when it stopped short of the line). With `mm` of the two lines 1021 (the travel at rest: the roll-out is in it, as it is in what the tape reads) and the points `kf`, `kb` in use (line 1018): new forward value = old x L / `mm` forward; new backward value = old x (L - r) / `mm` backward. Sent with `{"T":162,"d":0,"i":2,"k":<value>}` and `{"T":162,"d":1,"i":2,"k":<value>}`, at rest and after the cycle. These sums hold with the coefficient of the terrain at 1.00 only; the tool `test/bench/out_and_back.py` does them, stops before moving when the coefficient is not 1.00, and refuses readings that cannot be. A reading within 1 mm on a leg of 1 m gives the forward value within 0.11 percent and the backward one within 0.15 percent.

The map of the output, after the six speeds: a straight line of `ol` and `or` (scaled by `mv` over 11320) against `vl` and `vr`, each direction and each side, sent with command 156.

An explicit command 163 stop and a foreign command mark are checked on each CALIB management pass before the 20 ms work gate. A missing keepalive is detected in scheduled CALIB work after 500 ms. A stale gyro in a leg also ends the cycle in scheduled work. Result 22 records a foreign stop. The return to zero demand and the applied bridge output are separate measurements. During calibration and its unsettled end only the applicable stop commands, three readings (126, 130, 139) and four feedback settings (131, 142, 143, 605) are allowed.

Fresh decoded gyro fields advance the age even when the value repeats. A gap over 100 ms invalidates the zero and discards a partial block. A calibration leg with a stale zero ends with result 24 in scheduled work unless an earlier stop already ended it. A steady block completed by 16 s of continuous rest may finish the rest, including at the boundary. Result 12 covers a missing or late steady block. Loss of certified rest observed at or after 10 s of any one phase produces result 25. For the host deadline allow both full leg budgets, three 10 s rest-entry windows, three 16 s gyro windows and the 6 s delivery margin.

The confirmed trial target is 20 at and above 0.15 m/s. The lower points
are still available for characterization and the host records their
scores. Divider 3 is the baseline. Compare divider 0 only after the
radio and lost-gyro checks on the stand, with the other settings held
fixed (BJ-FST-001 19.8).

Radio T0 and T115 cut the bridge and clear the previous demand in the
loop. Automatic drive resumes only with a fresh motion command. Local
T0 and T115 retain their reference actions. A T300 or T301 receive-policy
update invalidates older deferred radio entries, including when reception
is disabled then enabled. Already posted stops are still serviced.

A valid zero-speed request may re-arm after a radio stop. Malformed or
over-range requests and leaves of a mission already running at the stop
cannot re-arm. Radio T127, T129, T140 and T900 are serviced only at
certified rest with zero output. Offset commands report success only when
the axis writes and FIFO reset succeed. A failed operation can leave some
biases changed. The gyro zero remains invalid until a successful operation
and subsequent fresh steady data. Cached offset feedback is not readback
from the sensor.

Limits a host shall know. One host runs a calibration: the keepalive is any command 163 or 164 that reaches the loop (serial line, web page, mission step), and the base cannot tell two hosts apart; a second source that sends command 164 keeps a cycle alive that the first has left. The rover on its stand: wheels that turn free sum a travel and the gyro reads no turn, so a cycle there would store values that mean nothing; use `dry` 1, with which nothing is learned or stored. A start is refused with `res` 15 for the one pass in which the base writes its flash: send it again. The radio: with the defaults of the reference (ESP-NOW mode 3, broadcast taken) any device in range can send a command to the base. The reference has two kinds of such messages: one it carries out in the task of the radio, the other it leaves for the loop. The base carries out no command of Blackjack that comes in either way: none is answered, a start of a cycle is not taken, and a cycle that runs is ended (result 22). One effect of the second kind: the reference has one command document, so if a line of the serial port is read in the same pass, the loop carries that line out a second time as the command of the radio; when that line is a command 163 or 164, the second time ends the cycle (result 22). The commands of the reference that come by the radio are carried out by the reference as before, outside a cycle; during a cycle the list above holds for them too. The radio stays on at power-on by decision of the owner (FW-D-042); a host that calibrates in a place with other devices of the same kind can switch it off first with `{"T":301,"mode":0}` (not done by the tool; BJ-FHA-001, F19). The calibration is not written to the flash during a cycle, but 2 s after its end, at rest; the write stops the loop of the base for its time (to be measured, FT-B22), which is why it is made at rest only.

The side balance and the fused heading (SPD-028 to SPD-030, SPD-032; BJ-FST-001, chapters 24 and 25). The two sides of a rover do not travel the same distance per count, and not by the same share forward and backward (-1.8 and -2.3 percent on the rover of the project, hard floor). The base finds the two balances by itself, one from the legs forward and one from the legs backward of its calibration cycles, and says them in line 1025; no tape is needed. Only the legs of the cycles at 0.30 and 0.50 m/s count: the balance of a leg is the one with which its turn by the counts is its turn by the gyro, which over the 2 to 3.5 s of such a leg is good enough and over the 20 s of a leg at 0.05 m/s is not; a slower cycle says what it found (7) and changes nothing. One leg is good to about 0.6 percent, so the base keeps the mean of the legs of a direction and uses it from four legs (`use` in line 1025; uncertainty 30). So on a terrain with no balance yet (`uf` and `ub` 255 in line 1022) a host runs first four cycles at 0.30 or 0.50 m/s, until line 1025 says `use` 3, and then the cycles at the lower speeds; more cycles make the two better, up to 8 legs, after which each new leg counts for an eighth. In a hold at 0.20 m/s or less the base then corrects the heading of the gyro with the difference of travel between the sides, with the balance of the direction of the hold (`fz` 1 in the lines 1019 and 1021), and a zero of the gyro that is a little off no longer turns the rover; above 0.20 m/s a hold uses the gyro alone. What the base does not see: the error of the zero of the gyro in motion is in the balance it finds (0.21 percent for 0.10 degrees per second at 0.30 m/s, with opposite signs in the two directions), and the uncertainty is a number from the legs of 2026-12-11, not a measure of the legs behind a value; a balance that is wrong by a share d turns the rover by d / 0.37 m per metre in a fused hold (1.55 degrees per metre for 1 percent) while looking, to the base, like an error of the zero; the hold drops the encoders by itself (`fz` 2) only when the two sensors disagree by more than 0.25 degrees per second, that is, with a true zero, for a balance wrong by more than 3.2 percent at 0.05 m/s and 0.8 percent at 0.20 m/s, and then only after time and travel (1.0 percent off at 0.20 m/s: 8.1 s and 1.62 m, so not in a run of 1 m); in a leg of a cycle the heading can read beyond 5 degrees after the drop, and the cycle then ends with result 30. `fz` 2 does not say the cause: a zero of the gyro off by more than 0.25 degrees per second gives it with a right balance. After anything that changes the rover or the floor (a wheel, a tyre, the load, another floor under the same terrain) the host does nothing special: the cycles at 0.30 m/s or more that it runs find the balances again. A balance that has moved by less than 1.80 percent is followed by the mean, by a fifth to an eighth of the distance for each leg. One that has moved by more is held back at the first leg (8), replaced at the second leg that agrees with the first (5), and in use again when four legs are behind it, two cycles later; in between, a hold in that direction uses the gyro alone. One leg gone wrong (a skid) is held back and forgotten at the next good leg. Until the second cycle after a change of more than 1.80 percent the old balance stays in use. The remedies, from the lightest: `fz` 2 in a line, or 4 or 8 once in line 1025: run the cycle again; a doubt on a balance: cycles at 0.30 m/s or more; to start from nothing, command 160 with `cmd` 2, at rest. Command 160 with `cmd` 5 switches the fused heading off for a comparison, and 6 on. For a trial a host can give two balances by hand (command 160 with 7) and, when the floor has shown them right, write them in place of the stored ones (9): they then count as four legs and the legs of later cycles move them.

The ramp at the start of a leg (SPD-024; new in WV 0.96 BJ 0.9.8). In a cycle at 0.30 or 0.50 m/s the base raises the set-points of a leg from 0.04 m/s to the speed of the point over 1 s, in steps of 20 ms, so that the wheels do not skid at the start. A host does nothing for it and sees it in the speeds of the feedback and in a longer time of the leg (`ms` of line 1021). The means of line 1021 (`vl`, `vr`, `ol`, `or`, `mv`) are of the part of the leg at its speed: the steps of the two ramps are left out of them, in the builds after 45935e9 (before, the ramp at the end was in them, and a tool that fits the map of command 156 from them would have been misled). From build a0cb314 a command 161 and a command 166 are each answered, after what the base carried out in the same pass of its loop, also when a command 165 or the other of the two is read in that pass (before, only the last of them was answered); and result 28 of line 1020 ends a cycle also when a set-point of a ramp of a leg is not held by the base as given, at the next step of 20 ms, not only for the first set-point of the leg (a command of the speed rate read during a cycle is not this case: it is not carried out and ends the cycle with result 22).

The readings while the base is latched (SPD-021; FW-D-079; in the builds of WV 0.96 BJ 0.9.9 after commit a67ffa0, which line 1011 tells apart by `git`). After power-on the base is latched until a rearm (command 168 and the keyed zero). Commands 161 and 166 are answered all the same, with the calibration the base read from its flash at start: line 1019 then carries `st` 9000 (the machine in its emergency state), no hold and a zero of the gyro that is not valid. A host reads the calibration this way with no rearm. Commands 160 and 165 are refused at once while the base is latched (`ok` 0 in their answer) and are not kept, in the builds after 45935e9 (in 45935e9 and before they were kept with no answer and carried out after the rearm): a host that wants them sends them again after the rearm; commands 157 and 159 were answered while latched before this change too, but said the factory calibration until the first rearm, because the record of the flash was read only then: now they say the calibration of the flash.

The integral gain by the speed (SPD-033; new in WV 0.96 BJ 0.9.8). With input 1, 2 or 3 the integral gain of command 2 is the gain at set-points up to 0.075 m/s; above it the base uses that gain times 0.075 m/s over the size of the set-point of the side, and a quarter of it from 0.30 m/s. A host that gave `I` 500 to run at 0.30 m/s and more now gives 2000, the value at power-on, for the same gain at those speeds. The gains that the base reports and shows are those of command 2.

The ramp at the end of a leg (SPD-024; new in WV 0.96 BJ 0.9.7). In a cycle at 0.30 or 0.50 m/s the base no longer puts the set-points of a leg to zero in one step, from which the rover skids and twists: from where the travel left is half the speed times 1 s it lowers them every 20 ms, by the travel left to the place of the stop (from WV 0.96 BJ 0.9.9; before it, by the time), down to 0.04 m/s at that place, and then to zero. A host does nothing for it and sees it in the speeds of the feedback and in a smaller roll-out in line 1021. Every stop (command 163 with `cmd` 0, the emergency, the keepalive, the time-out) acts at once, as before, with no ramp; cycles at 0.15 m/s and below, and every motion outside a cycle, stop as before.

To read what is stored: `{"T":166}` (terrain, uncertainty of every point, what was set), `{"T":161}` (the two tables of the correction), `{"T":159}` (the two tables of the travel), `{"T":157,"d":0}` and `{"T":157,"d":1}` (the maps). To erase: `{"T":160,"cmd":2}` the corrections of the terrain in use; `{"T":160,"cmd":3}` its whole calibration; `{"T":160,"cmd":4}` all five terrains. Each is written to the flash 2 s later, at rest: `saved` 1 in lines 1019 and 1022 says that it is there.

Example of a cycle at 0.10 m/s on the hard floor (values of a model, not measured):

`{"T":1020,"cmd":163,"ok":1,"st":30,"ter":0,"i":2,"d":0,"res":1,"n":0,"mm":0,"tk":1}`

`{"T":1021,"ter":0,"i":2,"d":0,"nl":2702,"nr":2755,"mm":1012,"ro":10,"ms":10320,"vl":99,"vr":101,"ol":31,"or":34,"mv":11650,"u":262,"du":22,"hr":12,"ys":-3,"zs":4,"lrn":1,"q":37}`

`{"T":1021,"ter":0,"i":2,"d":1,"nl":2700,"nr":2753,"mm":1011,"ro":10,"ms":10210,"vl":99,"vr":101,"ol":32,"or":34,"mv":11640,"u":251,"du":11,"hr":10,"ys":2,"zs":-3,"lrn":1,"q":20}`

`{"T":1020,"cmd":0,"ok":1,"st":20,"ter":0,"i":2,"d":1,"res":2,"n":1,"mm":1011,"tk":0}`

### 6.5 UART emergency, rearm and restart

At boot and after an emergency, the wheel bridge stays in the cut state.
Send one complete newline-terminated JSON object per command directly on
the physical UART. The sequence uses one open UART session: an adapter
that reboots the board will invalidate a prior key. The host on the other
processor also has to hold its own emergency as required by BJ-HAZ-001.

| Command | Meaning |
|---|---|
| `{"T":167}` | Latch emergency and withdraw traction on both sides. Repeat safely. No arm/servo action is implied by this wheel command. |
| `{"T":168}` | Request rearm. The bridge cut must have been programmed and both encoder counts unchanged for 500 ms. A successful response returns a new one-use key and leaves the bridge cut. |
| `{"T":1,"L":0.0,"R":0.0,"arm":<key>}` | Deliberate separate keyed start on UART. A zero command is recommended for the stand. T11 or T13 may use the same one-use field with their valid normal fields. |

The response is `{"T":1023,"cmd":167,"ok":1,"st":1,"key":0}` for an
accepted latch request. In line 1023, `cmd` echoes 167, 168 or the accepted
wheel command answered (1, 11 or 13). `st` is 1 latched, 2 rearmed and
still cut, or 0 latch released. `ok` is 0 for a refused rearm and for a
wheel command that did not start. A
successful T168 is the only response that carries a nonzero `key`.
The latch acknowledgement indicates command acceptance. FT-B23 measures
the physical bridge effect.

An old or missing key cannot enable drive, and a T167 or reboot cancels
it. A repeated keyed start is discarded. HTTP, radio and mission paths
cannot supply the emergency handshake. After authorized start, send
ordinary wheel commands without the `arm` field. Calibration bench tools
ask the operator for rearm and keyed zero on their own open connection.
A stopped or disconnected loop may be unable to receive T167. The
independent physical stop must remain available.

Answers to wheel commands (FW-D-057). An accepted keyed start is answered
with `ok` 1 and `st` 0. Every UART wheel command that carries a nonzero unsigned 32-bit `arm`
and does not start is answered with `ok` 0 and the state in force: no rearm
before it, a wrong or used key, a demand that is not valid, a start
repeated. A UART wheel command with no valid `arm` that the latch refuses is
answered the same way at most once per second: a host that sends motion
to a latched base sees `st` 1 or 2 within a second. No command only reads
the state. `st` is the authority: with `st` 0 the latch is released, also
when a stop of the radio took the wheels in the same step, and
any source can then command motion.

A key is a nonzero unsigned integer of 32 bits. `"arm":1.0`, a string, a
negative value, 0 or a value above 4294967295 is no key: such a command
is a wheel command with no key.

At an accepted start, and at the first wheel write after any stop that
lowered the direction inputs (FW-D-058), the firmware puts both PWM inputs
of the bridge to zero and waits three PWM periods (30 us at 100 kHz)
before a direction input can rise. The first output then carries nothing
of the cut, which holds the PWM inputs high, nor of the motion before a
stop, which leaves them as they were. In those periods the direction and
the PWM inputs are low: a state the truth table of the bridge does not
give, recorded in FT-B23. A PWM write refused there drives nothing and
latches the emergency again.

Before the first output or demand write, the wheel owner checks again
for a stop posted during PWM settling. A keyed start interrupted at
that check receives `ok` 0, `st` 2. It can be requested again with the
same key. UART T167 still cancels that key. Once a wheel write has been
admitted, its bounded action completes before the pending stop applies.

Within the UART byte limit, a complete T167 takes priority anywhere on the line
(FW-D-059, FW-D-061, FW-D-062). The firmware tells a whole line from a
damaged one. A line is whole when it holds one object or array that
parses and, before and after it, nothing but blanks (space, tab,
carriage return, line feed). In a whole line only the command itself
can be a stop: nested objects, array entries and quoted text, in double
or in single quotes, cannot supply one. Any other line is damaged: a
command cut at any byte, a stray byte before or after a command, two
commands joined by a lost newline. In a damaged line every complete
object with T 167 is a stop wherever it begins, also where it could be
read as a nested value or as part of a text. An embedded NUL does not
end the search.

Only a complete stop can act on a damaged line. A complete wheel
command or T168 followed by partial stop bytes is discarded together
with that suffix. If every stop byte is missing and the first command
is whole, the receiver sees only that command. Closing bytes can also
make a truncated command and T167 into one valid object with nested
data, for example `{"T":1,"L":0.5,"R":0.5,"v":[1,{"T":167}]}`. That
packet follows the ordinary command rules. A recognizable T167 in a
damaged line may latch even when it was intended as data. The host
starts each T167 attempt with LF and repeats it until line 1023 reports
`st` 1.

The fixed buffer accepts 4096 bytes before LF, counting a CR if present. On the first excess
byte it emits `{"T":1024,"err":"uart_line_too_long","max":4096}` once.
The whole oversized line is discarded through LF, including any
embedded command. The receiver leaves demand, PWM, latch and rearm key as they are and
neither renews nor resets the watchdog. The host can report the diagnostic
or send a separate emergency command. A T167 on the next line receives
its regular 1023 response. Line 1024 carries only `T`, `err` and `max`.
Its arrival reports a receive framing error. Only a separate 1023
with `cmd` 167 and `st` 1 confirms a T167 request. The ordinary watchdog
continues on its existing schedule. Delivery latency for 1024 under
UART load remains to be measured with FT-B23.

A damaged line can invoke the JSON parser once per opening brace. The
previous host experiment observed up to 30 times the input bytes
examined by the parser in its tested cases. The new capacity bounds
the input to one recovery search. It does not measure work in
microseconds or peak parser memory on the ESP32. FT-B23 covers both.

A whole line that is not an object, or has no `T`, is read as command 0
by the handler of the maker, which is its stop with no latch:
`[{"T":167}]` stops the wheels and leaves the latch as it was.

"Parses" and "T 167" mean what the JSON library of the build does
(ArduinoJson 7.4.3). A line that is a bare text is not a whole line: a
stop that parses inside it latches (`'{"T":167}'`), one with escaped
quotes does not (`"{\"T\":167}"`). A valid line that the library
refuses, with more than 10 levels of nesting or a number of more than
63 characters, is damaged. The library reads `{"T":167.9}`,
`{"T":"167"}`, `{'T':167}`, `{T:167}` and `{"T":1,"T":167}` as stops,
and `{"T":167,"T":1,"L":0.5,"R":0.5}` as a wheel command: the last key
wins. The host sends `{"T":167}` and nothing else.

T167 is read by the loop. A mission step with a delay, a WiFi connection
or any other command that holds the loop delays it for as long as that
lasts, with the output as it was. Rearm trusts the two encoder counts: a
wheel whose encoder gives no counts is taken as still.


### 6.6 Effect on the host side: the sketch and Linux

The driver of the Linux side passes a line with an unknown `T` on as a reply and does not count it as invalid (read in the driver machine on 2026-12-08). The 1024 response defined in section 6.5 requires its own handling if the host uses it to notify or initiate a separate T167. The use of the new lines by the Linux side is a change of BJ-ICD-001 and of BJ-SRS-001, proposed to the lead of the project and not part of this document.

With WV 0.96 BJ 0.9.4 every phase of the initialisation ends with an outcome that stays on the display for 1 s (BJ-FRS-DSP-012): the initialisation lasts 13 s more than in upstream. Commands are read and lines 1001 are sent only by the loop, which starts when the initialisation is complete; a host shall not take the silence of those seconds for a fault.

What stands between Linux and the base (project record of the project engineering workflow, 2026-12-10; read by that side in its own files, not by this work). On the rover the device on the UART of the base is the microcontroller of the VENTUNO Q, not Linux. Its sketch, 0.7.0 today, filters every line: it discards T167 and T168 while its own stop latch is set or its watchdog is tripped, writes every T13 again with `X` and `Z` only, so that a field `arm` never reaches the base, never relays T1 or T11, and sends by itself a T13 with zero every 0.5 s while its watchdog is tripped. With WV 0.96 BJ 0.9.4 and that sketch the base stays latched: the sketch changes with the Linux side (0.8.0), and until both are changed nothing that side sends moves the rover.

Order of the owner to that side, 2026-12-10 R044: the gamepad and the console work for the operator as they do today, the change between ROS and manual included, and every message passes through the raw JSON of the console too. The design of the project engineering workflow follows from it and is to be written in BJ-ICD-001 1.2.0 and BJ-SRS-001; the table gives it as stated in project record and project record, beside what the base does. This table replaces the one of revision 0.30.0: the two separate consents for rearm and start, and the choice on the console, were a recommendation of this work and are superseded by that order. Nothing of the base changes for it (project record).

| # | The host side (sketch and Linux) | What the base does about it (chapter 6.5) |
|---|---|---|
| 1 | Own emergency: T167 after a line feed, before every line that waits, repeated until line 1023 with `cmd` 167 and `st` 1. The sketch relays T167 in every state and sends it by itself when its latch is set | latches, cuts the bridge and answers; a T167 is confirmed by that line only |
| 2 | Rearm and start only on a request that a person makes: the gamepad armed (START with the stick at rest); a drive control of the console page held by a person, in mode DIRECT as a drive message and in mode ROS as a call of a service of the driver; a command typed at the bench terminal. Then T168 and, on `ok` 1 and `st` 2, the keyed zero `{"T":13,"X":0.0,"Z":0.0,"arm":<key>}` at once | asks no time between the two and does not know who sends them; before T168 it asks 500 ms of unchanged counts with the cut applied; it takes the key from T1, T11 or T13 |
| 3 | No T168 by a recovery alone: the link back, the battery lock over, a restart of the process, a reboot of the base, the release of the host latch. A velocity that a node publishes (`cmd_vel`) never rearms: a node drives only a base that a person has started since its last latch, and under a base that rebooted its commands are refused by the driver, counted and shown (project record, which closes the question of project record) | cannot tell a person from a node; after a reboot it is latched and stays so until T168 and the key |
| 4 | The key stays in memory, is used once, is not logged. A keyed start answered `ok` 0, `st` 2 is sent again with the same key | keeps the key through a start that a stop crossed, through a wrong key and through a line 1024; a T167 cancels it |
| 5 | Lines 1023 and 1024 read as messages of their own. `st` is the authority: 0 released, 1 latched, 2 rearmed and cut | answers every wheel command with a key; one with no key that the latch refuses, at once the first time after a stop, a rearm or a boot, then once per second at most |
| 6 | A base found latched again (it rebooted) is shown to the operator and logged. To learn the state with no effect: a wheel command with a number that is not a key of the host, `{"T":13,"X":0.0,"Z":0.0,"arm":<number>}`, sent when the driver does not know the state (its start, the link back) and never while it holds a key | answers that line at once with `ok` 0 and `st` 0, 1 or 2 and changes nothing; if the number is by chance the key in force, one in 2 to the 32, it starts with a zero demand. The T13 with zero that the sketch repeats are refused with one line 1023 per second while latched: they are not answers to a T167 |
| 7 | Every message passes through the raw JSON of the operator console, T167, T168 and `arm` included (word of the owner) | takes them as from any sender on its UART |
| 8 | The sketch is the only device on the UART of the base | the USB socket and the header are the same port; an adapter that resets the board latches it |
| 9 | No line longer than 512 bytes, one object per line, `{"T":167}` never as data inside another command | carries out no ordinary command from a line that is not whole; discards a line over 4096 bytes with one line 1024 |
| 10 | Line 1024: the operator is told and it is counted; a separate T167 only when the command in force is not zero (recommendation of the project engineering workflow to the owner) | changes nothing by itself at an overflow |

The recommended keyed start of chapter 6.5 is written with T1 for the stand, where this work talks to the base directly; on the rover it is the T13 of row 2. Not verified by this work: the files of the host side, and anything on the board. This chapter is checked again against chapter 4 of BJ-ICD-001 1.2.0 when that is issued.


## 7. Differences found

Between the comments of Waveshare in `json_cmd.h` and the code, found by the tool of chapter 8 and by reading:

| # | Where | Comment or table | Code |
|---|---|---|---|
| 1 | command 999 | reset of the emergency flag | no code for the number |
| 2 | commands 113, 114 | switch and light control | the code is commented out |
| 3 | command 227 | fields `stepNum`, `delay` | reads `name`, `stepNum`, `spd`: the delay is taken from `spd` |
| 4 | number 129 | used twice: command that sets the offsets, and their answer | one number, two meanings |
| 5 | line 1001 | `"v":11.0`, another order of the fields | whole number of centivolts; order of chapter 4.1 |
| 6 | line 1002 | `gx` to `mz` | `r`, `p`, `y`, `q0` to `q3` |
| 7 | line 1051 | not in the table | sent by the arm module |
| 8 | command 13 | (m/s, rad/s) | the set-points are written before the check of the range -2.0 to 2.0; to read in full before the code is touched |

Between the reference and upstream, known so far (BJ-FRS-001, chapter 4): the time-out on command 13, and the fields of line 1002.

Measured on the base on 2026-12-09 with upstream flashed unchanged: command 126 is answered with `r`, `p`, `y`, `q0` to `q3` all at zero, and command 128 with `qc0` 1 and the rest 0. In `loop()` of upstream the lines that compute the orientation are commented out. The reference answers 126 with a quaternion of norm 1. WV 0.96 BJ 0.9.4 computes it again (BJ-FRS-CMP-007) and answers as the reference: `q0` to `q3` only.

## 8. How the table of annex A is made and checked

A tool of the firmware work reads `json_cmd.h` (number, name and example line of every command) and the handler in `uart_ctrl.h` (for every number: whether it has code, which fields the code reads, which functions it calls) and writes a data file; a second tool writes annex A from it. The comparison of the fields of the example with the fields read by the code gives the rows of chapter 7. Result on SRC-59: 105 names for 104 numbers; 96 with code; no code with a number that is not in the table.

## Annex A. Command table of SRC-59, checked against the code

Columns: `T`, the number; the name in the source; the example line written by Waveshare; the fields the code reads; the group; the use on Blackjack and what was found.

<!-- BEGIN generated: command table -->
| T | Name in the source | Example line of Waveshare | Read by the code | Group | On Blackjack, and what was found |
|---|---|---|---|---|---|
| -3 | `CMD_OLED_DEFAULT` | `{"T":-3}` | no field | display | display back to the default screen |
| 0 | `CMD_EMERGENCY_STOP` | `{"T":0}` | no field | stop | used (BJ-ICD-001, 4.1); both set-points to zero, nothing held |
| 1 | `CMD_SPEED_CTRL` | `{"T":1,"L":0.5,"R":0.5}` | `L`, `R` | motion | known, never relayed by the sketch; renews the time-out |
| 2 | `CMD_SET_MOTOR_PID` | `{"T":2,"P":200,"I":2500,"D":0,"L":255}` | `D`, `I`, `L`, `P` | motion settings | gains of both regulators |
| 3 | `CMD_OLED_CTRL` | `{"T":3,"lineNum":0,"Text":"putYourTextHere"}` | `Text`, `lineNum` | display | custom text on the display |
| 4 | `CMD_MODULE_TYPE` | `{"T":4,"cmd":0}` | `cmd` | type of vehicle and module | not used |
| 11 | `CMD_PWM_INPUT` | `{"T":11,"L":164,"R":164}` | `L`, `R` | motion | known, never relayed by the sketch; regulator off; renews the time-out |
| 13 | `CMD_ROS_CTRL` | `{"T":13,"X":0.1,"Z":0.3}` | `X`, `Z` | motion | used (BJ-ICD-001, 4.1); does not renew the time-out in this source; renewed in WV 0.96 BJ 0.9.4 |
| 100 | `CMD_MOVE_INIT` | `{"T":100}` | no field | arm, not fitted | not used |
| 101 | `CMD_SINGLE_JOINT_CTRL` | `{"T":101,"joint":0,"rad":0,"spd":0,"acc":10}` | `acc`, `joint`, `rad`, `spd` | arm, not fitted | not used |
| 102 | `CMD_JOINTS_RAD_CTRL` | `{"T":102,"base":0,"shoulder":0,"elbow":1.57,"hand":1.57,"spd":0,"acc":10}` | `acc`, `base`, `elbow`, `hand`, `shoulder`, `spd` | arm, not fitted | not used |
| 103 | `CMD_SINGLE_AXIS_CTRL` | `{"T":103,"axis":2,"pos":0,"spd":0.25}` | `axis`, `pos`, `spd` | arm, not fitted | not used |
| 104 | `CMD_XYZT_GOAL_CTRL` | `{"T":104,"x":235,"y":0,"z":234,"t":3.14,"spd":0.25}` | `spd`, `t`, `x`, `y`, `z` | arm, not fitted | not used |
| 105 | `CMD_SERVO_RAD_FEEDBACK` | `{"T":105}` | no field | arm, not fitted | not used |
| 106 | `CMD_EOAT_HAND_CTRL` | `{"T":106,"cmd":1.57,"spd":0,"acc":0}` | `acc`, `cmd`, `spd` | arm, not fitted | not used |
| 107 | `CMD_EOAT_GRAB_TORQUE` | `{"T":107,"tor":200}` | `tor` | arm, not fitted | not used |
| 108 | `CMD_SET_JOINT_PID` | `{"T":108,"joint":3,"p":16,"i":0}` | `i`, `joint`, `p` | arm, not fitted | not used |
| 109 | `CMD_RESET_PID` | `{"T":109}` | no field | arm, not fitted | not used |
| 110 | `CMD_SET_NEW_X` | `{"T":110,"xAxisAngle":0}` | `xAxisAngle` | arm, not fitted | not used |
| 111 | `CMD_DELAY_MILLIS` | `{"T":111,"cmd":3000}` | `cmd` | arm, not fitted | not used |
| 112 | `CMD_DYNAMIC_ADAPTATION` | `{"T":112,"mode":1,"b":60,"s":110,"e":50,"h":50}` | `b`, `e`, `h`, `mode`, `s` | arm, not fitted | not used |
| 113 | `CMD_SWITCH_CTRL` | `{"T":113,"pwm_a":-255,"pwm_b":-255}` | no code for this number | 12 V switch outputs | no effect: the code is commented out |
| 114 | `CMD_LIGHT_CTRL` | `{"T":114,"led":255}` | no code for this number | 12 V switch outputs | no effect: the code is commented out |
| 115 | `CMD_SWITCH_OFF` | `{"T":115}` | no field | 12 V switch outputs | the four direction pins of the motors low |
| 121 | `CMD_SINGLE_JOINT_ANGLE` | `{"T":121,"joint":1,"angle":0,"spd":10,"acc":10}` | `acc`, `angle`, `joint`, `spd` | arm, not fitted | not used |
| 122 | `CMD_JOINTS_ANGLE_CTRL` | `{"T":122,"b":0,"s":0,"e":90,"h":180,"spd":10,"acc":10}` | `acc`, `b`, `e`, `h`, `s`, `spd` | arm, not fitted | not used |
| 123 | `CMD_CONSTANT_CTRL` | `{"T":123,"m":0,"axis":0,"cmd":0,"spd":3}` | `axis`, `cmd`, `m`, `spd` | arm, not fitted | not used |
| 124 | `CMD_EOAT_TYPE` | `{"T":124,"mode":0}` | `mode` | arm, not fitted | not used |
| 125 | `CMD_CONFIG_EOAT` | `{"T":125,"pos":3,"ea":0,"eb":20}` | `ea`, `eb`, `pos` | arm, not fitted | not used |
| 126 | `CMD_GET_IMU_DATA` | `{"T":126}` | no field | inertial unit | used (BJ-ICD-001, 4.1); answer 1002 |
| 127 | `CMD_CALI_IMU_STEP` | `{"T":127}` | no field | inertial unit | answer 129 |
| 128 | `CMD_GET_IMU_OFFSET` | `{"T":128}` | no field | inertial unit | answer 129 |
| 129 | `FEEDBACK_IMU_OFFSET` | `{"T":129,"gx":0,"gy":0,"gz":0,"ax":0,"ay":0,"az":0,"cx":0,"cy":0,"cz":0}` | sent, not read | inertial unit | the same number as the command that sets the offsets |
| 129 | `CMD_SET_IMU_OFFSET` | `{"T":129,"gx":0,"gy":0,"gz":0,"ax":0,"ay":0,"az":0,"cx":0,"cy":0,"cz":0}` | `ax`, `ay`, `az`, `cx`, `cy`, `cz`, `gx`, `gy`, `gz` | inertial unit | not used |
| 130 | `CMD_BASE_FEEDBACK` | `{"T":130}` | no field | feedback | one line 1001, if the feedback interval has passed |
| 131 | `CMD_BASE_FEEDBACK_FLOW` | `{"T":131,"cmd":0}` | `cmd` | feedback | used (BJ-ICD-001, 4.1) |
| 132 | `CMD_LED_CTRL` | `{"T":132,"IO4":255,"IO5":255}` | `IO4`, `IO5` | outputs IO4 and IO5 | not used |
| 133 | `CMD_GIMBAL_CTRL_SIMPLE` | `{"T":133,"X":45,"Y":45,"SPD":0,"ACC":0}` | `ACC`, `SPD`, `X`, `Y` | gimbal, not fitted | not used |
| 134 | `CMD_GIMBAL_CTRL_MOVE` | `{"T":134,"X":45,"Y":45,"SX":300,"SY":300}` | `SX`, `SY`, `X`, `Y` | gimbal, not fitted | not used |
| 135 | `CMD_GIMBAL_CTRL_STOP` | `{"T":135}` | no field | gimbal, not fitted | not used |
| 136 | `CMD_HEART_BEAT_SET` | `{"T":136,"cmd":3000}` | `cmd` | motion settings | the motion time-out, 3000 ms at power-on |
| 137 | `CMD_GIMBAL_STEADY` | `{"T":137,"s":0,"y":0}` | `s`, `y` | gimbal, not fitted | not used |
| 138 | `CMD_SET_SPD_RATE` | `{"T":138,"L":1,"R":1}` | `L`, `R` | motion settings | not used |
| 139 | `CMD_GET_SPD_RATE` | `{"T":139}` | no field | motion settings | answer 139 with L and R |
| 140 | `CMD_SAVE_SPD_RATE` | `{"T":140}` | no field | motion settings | writes the speed rates as a step of the boot mission |
| 141 | `CMD_GIMBAL_USER_CTRL` | `{"T":141,"X":0,"Y":0,"SPD":300}` | `SPD`, `X`, `Y` | gimbal, not fitted | not used |
| 142 | `CMD_FEEDBACK_FLOW_INTERVAL` | `{"T":142,"cmd":0}` | `cmd` | feedback | used (BJ-ICD-001, 4.1) |
| 143 | `CMD_UART_ECHO_MODE` | `{"T":143,"cmd":0}` | `cmd` | feedback | used (BJ-ICD-001, 4.1) |
| 144 | `CMD_ARM_CTRL_UI` | `{"T":144,"E":100,"Z":0,"R":0}` | `E`, `R`, `Z` | arm, not fitted | not used |
| 200 | `CMD_SCAN_FILES` | `{"T":200}` | no field | files in the flash memory | not used |
| 201 | `CMD_CREATE_FILE` | `{"T":201,"name":"file.txt","content":"inputContentHere."}` | `content`, `name` | files in the flash memory | not used |
| 202 | `CMD_READ_FILE` | `{"T":202,"name":"file.txt"}` | `name` | files in the flash memory | not used |
| 203 | `CMD_DELETE_FILE` | `{"T":203,"name":"file.txt"}` | `name` | files in the flash memory | not used |
| 204 | `CMD_APPEND_LINE` | `{"T":204,"name":"file.txt","content":"inputContentHere."}` | `content`, `name` | files in the flash memory | not used |
| 205 | `CMD_INSERT_LINE` | `{"T":205,"name":"file.txt","lineNum":3,"content":"content"}` | `content`, `lineNum`, `name` | files in the flash memory | not used |
| 206 | `CMD_REPLACE_LINE` | `{"T":206,"name":"file.txt","lineNum":3,"content":"Content"}` | `content`, `lineNum`, `name` | files in the flash memory | not used |
| 207 | `CMD_READ_LINE` | `{"T":207,"name":"file.txt","lineNum":3}` | `lineNum`, `name` | files in the flash memory | not used |
| 208 | `CMD_DELETE_LINE` | `{"T":208,"name":"file.txt","lineNum":3}` | `lineNum`, `name` | files in the flash memory | not used |
| 210 | `CMD_TORQUE_CTRL` | `{"T":210,"cmd":0}` | `cmd` | arm, not fitted | not used |
| 220 | `CMD_CREATE_MISSION` | `{"T":220,"name":"mission_a","intro":"test mission created in flash."}` | `intro`, `name` | missions | not used |
| 221 | `CMD_MISSION_CONTENT` | `{"T":221,"name":"mission_a"}` | `name` | missions | not used |
| 222 | `CMD_APPEND_STEP_JSON` | `{"T":222,"name":"mission_a","step":"{\"T\":104,\"x\":235,\"y\":0,\"z\":234,\"t\":3.14,\"spd\":0.25}"}` | `name`, `step` | missions | not used |
| 223 | `CMD_APPEND_STEP_FB` | `{"T":223,"name":"mission_a","spd":0.25}` | `name`, `spd` | missions | not used |
| 224 | `CMD_APPEND_DELAY` | `{"T":224,"name":"mission_a","delay":3000}` | `delay`, `name` | missions | not used |
| 225 | `CMD_INSERT_STEP_JSON` | `{"T":225,"name":"mission_a","stepNum":3,"step":"{\"T\":104,\"x\":235,\"y\":0,\"z\":234,\"t\":3.14,\"spd\":0.25}"}` | `name`, `step`, `stepNum` | missions | not used |
| 226 | `CMD_INSERT_STEP_FB` | `{"T":226,"name":"mission_a","stepNum":3,"spd":0.25}` | `name`, `spd`, `stepNum` | missions | not used |
| 227 | `CMD_INSERT_DELAY` | `{"T":227,"stepNum":3,"delay":3000}` | `name`, `spd`, `stepNum` | missions | the comment says delay; the code reads name, stepNum and spd |
| 228 | `CMD_REPLACE_STEP_JSON` | `{"T":228,"name":"mission_a","stepNum":3,"step":"{\"T\":114,\"led\":255}"}` | `name`, `step`, `stepNum` | missions | not used |
| 229 | `CMD_REPLACE_STEP_FB` | `{"T":229,"name":"mission_a","stepNum":3,"spd":0.25}` | `name`, `spd`, `stepNum` | missions | not used |
| 230 | `CMD_REPLACE_DELAY` | `{"T":230,"name":"mission_a","stepNum":3,"delay":3000}` | `delay`, `name`, `stepNum` | missions | not used |
| 231 | `CMD_DELETE_STEP` | `{"T":231,"name":"mission_a","stepNum":3}` | `name`, `stepNum` | missions | not used |
| 241 | `CMD_MOVE_TO_STEP` | `{"T":241,"name":"mission_a","stepNum":3}` | `name`, `stepNum` | missions | not used |
| 242 | `CMD_MISSION_PLAY` | `{"T":242,"name":"mission_a","times":3}` | `name`, `times` | missions | holds the loop while the mission plays |
| 300 | `CMD_BROADCAST_FOLLOWER` | `{"T":300,"mode":1}` | `mac`, `mode` | ESP-NOW | not used |
| 301 | `CMD_ESP_NOW_CONFIG` | `{"T":301,"mode":3}` | `mode` | ESP-NOW | not used |
| 302 | `CMD_GET_MAC_ADDRESS` | `{"T":302}` | no field | ESP-NOW | answer in plain text, not JSON |
| 303 | `CMD_ESP_NOW_ADD_FOLLOWER` | `{"T":303,"mac":"FF:FF:FF:FF:FF:FF"}` | `mac` | ESP-NOW | not used |
| 304 | `CMD_ESP_NOW_REMOVE_FOLLOWER` | `{"T":304,"mac":"FF:FF:FF:FF:FF:FF"}` | `mac` | ESP-NOW | not used |
| 305 | `CMD_ESP_NOW_GROUP_CTRL` | `{"T":305,"dev":0,"b":0,"s":0,"e":1.57,"h":1.57,"cmd":0,"megs":"hello!"}` | `b`, `cmd`, `dev`, `e`, `h`, `megs`, `s` | ESP-NOW | not used |
| 306 | `CMD_ESP_NOW_SINGLE` | `{"T":306,"mac":"FF:FF:FF:FF:FF:FF","dev":0,"b":0,"s":0,"e":1.57,"h":1.57,"cmd":0,"megs":"hello!"}` | `b`, `cmd`, `dev`, `e`, `h`, `mac`, `megs`, `s` | ESP-NOW | not used |
| 401 | `CMD_WIFI_ON_BOOT` | `{"T":401,"cmd":3}` | `cmd` | WiFi | not used |
| 402 | `CMD_SET_AP` | `{"T":402,"ssid":"RoArm-M2","password":"12345678"}` | `password`, `ssid` | WiFi | not used |
| 403 | `CMD_SET_STA` | `{"T":403,"ssid":"JSBZY-2.4G","password":"waveshare0755"}` | `password`, `ssid` | WiFi | holds the loop for up to 15 s (BJ-FHA-001, FH-10) |
| 404 | `CMD_WIFI_APSTA` | `{"T":404,"ap_ssid":"RoArm-M2","ap_password":"12345678","sta_ssid":"JSBZY-2.4G","sta_password":"waveshare0755"}` | `ap_password`, `ap_ssid`, `sta_password`, `sta_ssid` | WiFi | holds the loop for up to 15 s (BJ-FHA-001, FH-10) |
| 405 | `CMD_WIFI_INFO` | `{"T":405}` | no field | WiFi | answer with no T |
| 406 | `CMD_WIFI_CONFIG_CREATE_BY_STATUS` | `{"T":406}` | no field | WiFi | not used |
| 407 | `CMD_WIFI_CONFIG_CREATE_BY_INPUT` | `{"T":407,"mode":3,"ap_ssid":"RoArm-M2","ap_password":"12345678","sta_ssid":"JSBZY-2.4G","sta_password":"waveshare0755"}` | `ap_password`, `ap_ssid`, `mode`, `sta_password`, `sta_ssid` | WiFi | not used |
| 408 | `CMD_WIFI_STOP` | `{"T":408}` | no field | WiFi | not used |
| 501 | `CMD_SET_SERVO_ID` | `{"T":501,"raw":1,"new":11}` | `new`, `raw` | set-up of the bus servos | not used |
| 502 | `CMD_SET_MIDDLE` | `{"T":502,"id":11}` | `id` | set-up of the bus servos | not used |
| 503 | `CMD_SET_SERVO_PID` | `{"T":503,"id":14,"p":16}` | `id`, `p` | set-up of the bus servos | not used |
| 600 | `CMD_REBOOT` | `{"T":600}` | no field | system | restarts the processor |
| 601 | `CMD_FREE_FLASH_SPACE` | `{"T":601}` | no field | system | not used |
| 602 | `CMD_BOOT_MISSION_INFO` | `{"T":602}` | no field | system | not used |
| 603 | `CMD_RESET_BOOT_MISSION` | `{"T":603}` | no field | system | not used |
| 604 | `CMD_NVS_CLEAR` | `{"T":604}` | no field | system | erases the stored settings, then waits 1 s |
| 605 | `CMD_INFO_PRINT` | `{"T":605,"cmd":1}` | `cmd` | system | not used |
| 900 | `CMD_MM_TYPE_SET` | `{"T":900,"main":1,"module":0}` | `main`, `module` | type of vehicle and module | not used |
| 999 | `CMD_RESET_EMERGENCY` | `{"T":999}` | no code for this number | stop | used (BJ-ICD-001, 4.1); no effect: the number has no code |
| 1001 | `FEEDBACK_BASE_INFO` | `{"T":1001,"L":0,"R":0,"gx":0,"gy":0,"gz":0,"ax":0,"ay":0,"az":0,"mx":0,"my":0,"mz":0,"odl":0,"odr":0,"v":11.0}` | sent, not read | line sent by the firmware | line sent by the firmware (chapter 4.1) |
| 1002 | `FEEDBACK_IMU_DATA` | `{"T":1002,"gx":0,"gy":0,"gz":0,"ax":0,"ay":0,"az":0,"mx":0,"my":0,"mz":0}` | sent, not read | line sent by the firmware | line sent by the firmware; fields in the code differ from the comment (chapter 7) |
| 1003 | `CMD_ESP_NOW_RECV` | `{"T":1003,"mac":"FF:FF:FF:FF:FF:FF","megs":"hello!"}` | sent, not read | line sent by the firmware | line sent by the firmware |
| 1004 | `CMD_ESP_NOW_SEND` | `{"T":1004,"mac":"FF:FF:FF:FF:FF:FF","status":1,"megs":"xxx"}` | sent, not read | line sent by the firmware | line sent by the firmware |
| 1005 | `CMD_BUS_SERVO_ERROR` | `{"T":1005,"id":1,"status":1}` | sent, not read | line sent by the firmware | line sent by the firmware |
| 1041 | `CMD_XYZT_DIRECT_CTRL` | `{"T":1041,"x":235,"y":0,"z":234,"t":3.14}` | `t`, `x`, `y`, `z` | arm, not fitted | not used |
| 150 | BJ extended feedback | `{"T":150,"cmd":1}` | `cmd` | new in WV 0.96 BJ 0.9.4 | chapter 6.1 |
| 151 | BJ input of the regulator | `{"T":151,"cmd":1}` | `cmd` | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1013 |
| 152 | BJ version | `{"T":152}` | no field | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1011 |
| 153 | BJ diagnosis | `{"T":153}` | no field | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1012 |
| 154 | BJ diagnostics | `{"T":154,"cmd":1}` | `cmd` | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1014 |
| 155 | BJ keepalive of the diagnostics | `{"T":155}` | no field | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1014 |
| 156 | BJ map of the output, change | `{"T":156,"d":0,"al":11.5,"bl":205.8,"ar":12.7,"br":207.9}` | `d, al, bl, ar, br` | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1017 |
| 157 | BJ map of the output, read | `{"T":157,"d":0}` | `d` | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1017 |
| 158 | BJ adaptation of the sides, coefficient of the terrain | `{"T":158,"c":1.0}` | `c` | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1018 |
| 159 | BJ adaptation of the sides, read | `{"T":159}` | no field | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1018 |
| 160 | BJ heading hold: off, on; fused heading: off, on; factory values; side balances given, written | `{"T":160,"cmd":1}` | `cmd, bf, bb` | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1019 |
| 161 | BJ heading hold, read | `{"T":161}` | no field | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1019 |
| 162 | BJ tables of the travel, one point | `{"T":162,"d":0,"i":2,"k":9765}` | `d, i, k` | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1018 |
| 163 | BJ calibration cycle, start and stop | `{"T":163,"cmd":1,"i":2,"mm":1000}` | `cmd, i, mm, dry` | new in WV 0.96 BJ 0.9.4 | chapter 6.1 and 6.4; MOVES THE WHEELS; answer 1020 |
| 164 | BJ calibration, state and keepalive | `{"T":164}` | no field | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1020 |
| 165 | BJ terrain in use, choice | `{"T":165,"ter":0}` | `ter` | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1022 |
| 166 | BJ terrain in use, read | `{"T":166}` | no field | new in WV 0.96 BJ 0.9.4 | chapter 6.1; answer 1022 |
| 167 | BJ latch motion emergency | `{"T":167}` | no field | new in WV 0.96 BJ 0.9.4 | physical UART; chapter 6.5; answer 1023 |
| 168 | BJ rearm motion | `{"T":168}` | no field | new in WV 0.96 BJ 0.9.4 | physical UART; chapter 6.5; answer 1023 |
| 1010 | BJ extended line | chapter 6.2 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1011 | BJ version answer | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1012 | BJ diagnosis answer | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1013 | BJ answer to 151 | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1014 | BJ answer of the diagnostics | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1015 | BJ events of a recording | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1016 | BJ statistics of the pass time | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1017 | BJ map of the output | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1018 | BJ adaptation of the sides | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1019 | BJ heading hold | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1020 | BJ state of the calibration | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1021 | BJ record of a leg of the calibration | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1022 | BJ terrain in use | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |
| 1023 | BJ motion emergency handshake reply | chapter 6.5 | no field | new in WV 0.96 BJ 0.9.4 | physical UART; line sent by the firmware |
| 1024 | BJ UART framing diagnostic | chapter 6.5 | no field | new in WV 0.96 BJ 0.9.4 | physical UART; line sent by the firmware, with `err` and `max`, when an oversized line is discarded |
| 1025 | BJ side balance found by a calibration cycle | chapter 6.3 | no field | new in WV 0.96 BJ 0.9.4 | line sent by the firmware |

105 names for 104 numbers in the table of SRC-59; 96 with code; 35 rows added by WV 0.96 BJ 0.9.4.
<!-- END generated: command table -->

## Annex B. The inputs of the regulator: what each one does and when a host chooses it

This annex is written for the host side (BJ-ICD-001): it says what command 151 changes inside the base, with the formulas the firmware computes and with records of the floor, and what a host has to do to drive with an input other than 0. Sources: the code of WV 0.96 BJ 0.9.4 (`bj_logic.hpp`, `bj_motion_sampler.hpp`, `movtion_module.h`); BJ-FRS-001 (S5, CMP-003, SAF-004, SAF-005, SPD-001 to SPD-010, SPD-013, SPD-015, SPD-016, SPD-018, CAP-004 to CAP-006); BJ-FAD-001, 3.4.1; BJ-FST-001, chapter 11. Basis: the formulas are read in the code and are checked by the host tests of BJ-FTP-001; the records are runs on the hard floor of 2026-12-09 and 2026-12-10 with WV 0.96 BJ 0.6.0 and 0.9.1. When this annex was first written, WV 0.96 BJ 0.9.4 had not yet run on the rover. Later build-specific floor evidence is recorded in BJ-FST-001 chapters 25 and 26.

### B.1 What an input is

The base regulates the speed of each side: it compares the speed asked with a speed measured from the encoder and gives the motor driver an output from -255 to 255. The input, chosen by command 151, is which measured speed feeds the regulator and what stands between the regulator and the motor driver. Figure 1 shows one side.

![One side of the base: what command 151 changes](fic_figb1_inputs.svg)

Figure 1. The path from the speed asked to the motors, for one side. The speed asked comes from command 13 or command 1 (chapter 5).

| | Input 0 | Input 1 | Input 2 | Input 3 |
|---|---|---|---|---|
| Name in this document | reference speed | windowed speed | period-based speed | windowed speed with the map |
| Speed that feeds the regulator | counts of one pass of the loop divided by the time of that pass | counts of a window of 75 ms divided by its measured length | travel between two captured marks divided by the time between them | as input 1 |
| Step of that speed | 0.19 m/s at a pass of 2 ms (BJ-FRS-001, S5) | 5.1 mm/s (one count in 75 ms) | set by the capture clock, not by a count | 5.1 mm/s |
| Who computes the output, and how often | the regulator of Waveshare, every 100 ms | the regulator of Blackjack, every 75 ms | the regulator of Blackjack, every 75 ms | the map plus the regulator of Blackjack, every 75 ms |
| Feed-forward term of the map | no | no | no | yes |
| Output below 23 | not applied | not applied | not applied | applied |
| Steering correction and heading hold (SPD-018) | no: `u` is zero | yes | yes | yes |
| Calibration cycle (command 163) | refused | refused | refused | taken |
| State of the machine MOTION | IDLE, 20 | WINDOWED, 30 | PERIOD, 40 | MAPPED, 50 |
| Field `reg` of lines 1010 and 1013 | 0 | 1 | 2 | 3 |

What does not change with the input: the commands of the speed (13 and 1) and their time-out; the travel of one count, which is the one of the terrain in use for every input (SPD-013, SPD-016); line 1001, whose fields `L` and `R` are the reference speed and `odl`, `odr` the travel with every input; line 1010, which carries the windowed speed (`wl`, `wr`), the period-based speed (`pl`, `pr`) and the applied output (`ol`, `or`) with every input (SPD-008, EXT-009); the emergency and the rearm of chapter 6.5.

### B.2 The formulas

Written for one side. `k` is the travel of one count on the terrain in use (0.3808 mm nominal, times the value of the table of the travel).

Speed asked, after the steering correction (inputs 1, 2 and 3, only while the two sides are asked to go the same way; `u` is the steering correction of the machine HEADING, from -0.10 to 0.10, in line 1019; with input 0 and in a turn on the spot the speeds asked are not changed):

`w_left = v_left x (1 - u / 2)` and `w_right = v_right x (1 + u / 2)`

Measured speed `m`:

- input 0: `m = counts of the pass x k / time of the pass`. With a pass of 2 ms one count is 0.19 m/s: the value jumps between zero and a multiple of 0.19 m/s, and the regulator, every 100 ms, takes the value of that pass alone (BJ-FRS-001, S5).
- inputs 1 and 3: `m = counts of the window x k / length of the window`, the window being 75 ms long and every count entering one window and one only (SPD-001, SPD-002).
- input 2: `m = travel between the last mark before the previous close and the last mark before this one / time between the two marks`; with no new mark its size is kept under `2 x k / time since the last mark`, and it is zero after 500 ms with no mark (CAP-004 to CAP-006). A mark is a rising edge of the captured phase: two counts.

Regulator (the same law with every input; `P`, `I`, `D` are the gains of command 2, `T` is the time since the previous computation in seconds, 0.100 with input 0 and the measured length of the window, about 0.075, with the others; the sum `S` and the output `y` are kept from -255 to 255):

`e = w - m`, then `S = S + I x T x e`, then `y = P x e + S - (D / T) x (m - m of the previous computation)`

Output given to the motor driver with inputs 0, 1 and 2:

`applied = 0` when the size of `y` is below 23, or when the speed asked is zero and the measured speed is zero; otherwise `applied = y` rounded

Output given to the motor driver with input 3 (`a` and `b` are the offset and the slope of the map of the terrain in use for the side and for the direction of `w`; `mV` is the mean of the supply voltage):

`f = sign of w x (a + b x size of w) x 11320 / mV`, with `f = 0` when `w` is zero and `11320 / mV` kept from 0.85 to 1.30 (SPD-009, SPD-015)

`applied = f + y` rounded and kept from -255 to 255; `applied = 0`, and the sum `S` put to zero, only when the speed asked is zero and the measured speed is zero (SPD-010)

With the factory map (left 11.5 + 205.8 x speed, right 12.7 + 207.9 x speed, at 11.32 V) the feed-forward term is 15.6 and 16.9 at 0.02 m/s, 21.8 and 23.1 at 0.05 m/s, 32.1 and 33.5 at 0.10 m/s, 114.4 and 116.7 at 0.50 m/s. With input 3 the regulator only has to give the difference between the map and the floor of the day; with the other inputs its sum `S` has to grow to the whole output.

### B.3 Why the threshold makes the rover jerk at low speed

![Output the map gives against the speed asked, and the threshold of the reference](fic_figb2_dead_zone.png)

Figure 2. The factory map of WV 0.96 BJ 0.9.4 (forward, 11.32 V) and the threshold of 23 under which inputs 0, 1 and 2 apply nothing. The map crosses the threshold at `(23 - a) / b`: 0.056 m/s on the left side and 0.050 m/s on the right. Drawn by `fic_annex_b_figures.py` from the numbers of the source.

Below that speed the output a steady motion needs is one the threshold does not let through. The sum of the regulator grows while the wheels stand; when the output reaches 23 it is applied whole, which is more than the speed asked needs; the wheels go faster than asked, the sum falls, the output goes under 23 and is cut to zero; the wheels stop and the cycle starts again (BJ-FST-001, chapter 11). Figures 3 and 4 show it in the records.

![Applied output of four runs on the floor: input 1 and input 3 at 0.02 and 0.05 m/s](fic_figb3_applied_output.png)

Figure 3. Field `ol` of line 1010, left side, first 10 s of motion of four runs on the hard floor, forward, gains P 20, I 500, D 0. Left column: input 1, WV 0.96 BJ 0.6.0, 2026-12-09. Right column: input 3, WV 0.96 BJ 0.9.1, 2026-12-10. One run per panel: the firmware versions differ between the columns, so the figure shows the mechanism, it is not a measure of the difference. No floor record with input 0 carries the applied output; its threshold is the same line of code as the one of input 1.

![Windowed speed of the same four runs](fic_figb4_windowed_speed.png)

Figure 4. Field `wl` of line 1010 of the same runs. The steps of 5.1 mm/s are the resolution of the window. Numbers of BJ-FST-001, chapter 11, on these records: with input 1, 253 and 246 of 577 lines with output zero at 0.02 m/s, 51 and 32 of 378 at 0.05 m/s, none from 0.10 m/s; the first count came 2.41, 0.93 and 0.48 s after the command at 0.02, 0.05 and 0.10 m/s, and 0.11, 0.10 and 0.05 s with input 3. At 0.02 m/s the motion is still uneven with input 3 (open, BJ-FST-001, chapter 16).

### B.4 When each input is the right one

| Use | Input | Why |
|---|---|---|
| The base as Waveshare made it: a comparison, or a doubt that a fault comes from the additions of Blackjack | 0 | the regulator of Waveshare drives, on its own speed; nothing of the calibration of the straight motion acts |
| Driving, when the rover has to go straight and to move at low speed | 3 | the only input with no threshold; the heading hold and the tables of the steering correction act; the map gives the right output from the first window |
| A calibration cycle (command 163, chapter 6.4) | 3 | the base refuses the cycle with any other input |
| A measure that needs the threshold of the reference with the speed of Blackjack (the runs of the map of 2026-12-09 were made so) | 1 | the windowed speed, the regulator every 75 ms, the threshold still there |
| A study of the period-based speed (FT-B10) | 2 | refused until the capture of the edges is ready; one record on the floor, at 0.05 m/s |

What follows from the table of B.1 for a host that drives with input 0, which is what the base does after power-on until it is told otherwise: the steering correction is zero, so the heading hold does not act and what the calibration cycles stored in the tables of the steering correction is not used; the map is not used; below about 0.05 m/s the motion is in jerks. The travel of one count found by the calibration is used with every input.

### B.5 What a host does to drive with an input other than 0

The input is a setting, as the terrain and the gains: the base has input 0 at power-on (CMP-003) and from then keeps the input it is given, through every emergency of chapter 6.5 (the latch, command 167, a fault of the bridge), every rearm and an error of the machine MOTION (SPD-004; host test FT-H33). After a rearm the base drives with the input it had. A host sets the input once after a start of the base; it does not have to ask again after a stop.

The display says which input is in use, with no host at hand (DSP-021): screen 4 is the screen RAW with input 0 (title `RAW`, the terrain named only as the one of the travel, `ODO`) and shows the terrain with the number 1, 2 or 3 at the right of its title with the other inputs; its second line is the gains in use, as in `PID  20 500 0`.

| Step | Host sends | Base answers | Notes |
|---|---|---|---|
| 1. Input | `{"T":151,"cmd":3}` | line 1013, `ok` 1, `reg` 3 | once after a start of the base, at rest, before or after the rearm: the base takes it also while latched. `ok` 0: a speed asked is not zero or a wheel still moves; ask again at rest |
| 2. Gains | `{"T":2,"P":20,"I":2000,"D":0,"L":255}`, or nothing | no answer | once after a start of the base, or not at all: they are the values of power-on. From WV 0.96 BJ 0.9.8 the base uses a quarter of the integral gain from 0.30 m/s (SPD-033); I 500, which this row said before, must no longer be sent |
| 3. Rearm | `{"T":168}` | line 1023, `ok` 1, `st` 2 | chapter 6.5 |
| 4. Start | the keyed wheel command of chapter 6.5 | line 1023, `st` 0 | |
| 5. Watch | nothing | line 1010, field `reg` | `reg` not the input wanted means that the base started again (power, restart): repeat from step 1 |

Rules that hold for the whole of it:

1. Command 151 is taken only while both speeds asked are zero and the windowed speed of both sides is zero (SAF-004). A change in motion is refused and answered with `ok` 0 and the input still in use (SAF-005). A host never changes the input while it drives.
2. The terrain in use (command 165) is the one under the wheels: map, tables of the steering correction and travel of one count are per terrain. It is kept in the flash, also across a power-off.
3. The heading hold is on at power-on (command 160); it acts only with inputs 1, 2 and 3, on two equal speeds asked of at least 0.04 m/s (SPD-018).
4. While the base is latched the commands of the machine MOTION are carried out and answered at once: the input (151), the map (156, 157), the coefficient of the terrain (158), the travel (159, 162). The machine HEADING answers read commands 161 and 166 while latched; setting commands 160 and 165 are refused while latched and must be sent after rearm (section 6.3).
5. A host that goes back to the behaviour of Waveshare sends `{"T":151,"cmd":0}` at rest and the gains of power-on, `{"T":2,"P":20,"I":2000,"D":0,"L":255}`.

### B.6 Historical status when this annex was first written

This subsection records the original WV 0.96 BJ 0.9.4 planning status. Later floor trials, including higher speeds, backward motion, heading hold and calibration cycles, are documented by build in BJ-FST-001 chapters 23 to 26. The statements below describe that earlier stage.

Decided by the owner: input 0 at power-on (BJ-FRS-001, CMP-003, D-140); the inputs 0, 1 and 2 stay as they are (FW-D-031).

Open, of the owner: whether the host drives with input 3 as a rule, and from when; whether input 3 and the gains P 20, I 500 become those of power-on (FW-D-031, point 3: after input 3 is verified on the floor).

On the rover with WV 0.96 BJ 0.9.4, wheels raised, 2026-12-11: the start, the latch at power-on, a rearm with no wheel start, the commands 151 and their answers, a stop; no motion yet. Never verified: WV 0.96 BJ 0.9.4 moving the wheels, with any input. Input 3 on the floor was run forward only, on the hard floor only, at 0.02, 0.05 and 0.10 m/s, one run each with WV 0.96 BJ 0.9.1, and one more at 0.10 m/s with 0.9.2; nothing above 0.10 m/s, nothing backward, no turn, no other terrain. The heading hold and the calibration cycles have run only in the host tests and in the model of BJ-FST-001. Input 3 with the gains of power-on (I 2000) was never run. The procedures that close these points are FT-B20 and FT-B22 of BJ-FTP-001, with the owner present.
