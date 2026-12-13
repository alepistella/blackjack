# BJ-FAD-001 Firmware Architecture Description

| Field | Value |
|---|---|
| Document | BJ-FAD-001 |
| Title | Blackjack Rover - Architecture of the additions to the firmware of the base, WV 0.96 BJ 0.9.9 |
| Revision | 0.59.0 |
| Date | 2026-12-12 |
| Status | Public engineering edition |
| Prepared by | Alessandro Pistella |
| Reference standard | ISO/IEC/IEEE 42010:2022, architecture description (stakeholders, concerns, views); structure of BJ-SAD-001 |
| Checked against | ISO/IEC/IEEE 42010:2022, 2026-12-09, basis: working knowledge. Deviations: one view is complete, the view of the initialisation (chapter 4); the structure of the additions is given as a summary (chapter 3); the views of the loop, of the capture of the edges and of the supply monitor are not written yet (chapter 6) |

## Public edition

Technical source revision 0.59.0. Public edition 1, 2026-12-13. Author: Alessandro Pistella.

The firmware source accompanying this edition is WV 0.96 BJ 0.9.9. The study preserves the progression from earlier trials to the later floor evidence; each result belongs to the build and conditions named with it. Acquisition names and clock references use public record identifiers. Times on plotted axes are elapsed times.

## 1. Purpose and scope

This document says how the additions of Blackjack to the firmware of the base are built, so that a change is made in the right place and in the same way as what is there. The requirements are in BJ-FRS-001; this document does not add any. It describes WV 0.96 BJ 0.9.4.

Who reads it and for what: the owner, to know how the start works and how it reports a fault; whoever adds a phase, an outcome or a blocking fault to the initialisation, to do it by the standard of chapter 4.

## 2. References

| Id | Document |
|---|---|
| BJ-FRS-001 | Firmware requirements specification, revision 0.53.0 |
| BJ-FTP-001 | Firmware test plan, revision 0.57.0 |
| BJ-FIC-001 | Firmware interface control document, revision 0.51.0 |
| BJ-FHA-001 | Firmware hazard analysis, revision 0.36.0 |
| BJ-FST-001 | Straight-motion study, revision 0.29.0 |
| SRC-59 | Source of Waveshare, `ugv_base_ros` at commit 2e7df97, in `upstream/` |
| FW-D-024 to FW-D-029 | Decisions of the owner on the start, on the screens, on the capture and on the diagnostics, in the register of the decisions of this work (`state/DECISIONS`) |

## 3. Structure of the additions, in short

The code of Waveshare is kept as it is; every line of it that calls the additions is marked with a comment that starts with "BJ:".

| File of `firmware/ROS_Driver` | Role |
|---|---|
| `bj_hooks.hpp` | The functions that the code of Waveshare calls. Included before its headers |
| `bj_blackjack.hpp` | Composition root: the only file of ours that names the variables and functions of Waveshare. It builds the machines and defines the functions of `bj_hooks.hpp` |
| `bj_logic.hpp` | Logic with no dependency on the board: names, texts, sums, geometry. Built and tested on the host |
| `bj_state_machine.hpp`, `bj_state_machine.cpp`, `bj_states.hpp` | Base of the machines and their states |
| `bj_edge_capture.hpp`, `bj_motion_sampler.hpp`, `bj_power_monitor.hpp`, `bj_battery.hpp`, `bj_display_turn.hpp`, `bj_diagnostics.hpp`, `bj_heading.hpp`, `bj_calibrator.hpp` | The eight machines: capture of the encoder edges, speed and regulator input, supply monitor, state of the battery, display, diagnostics, heading hold, calibration cycle |
| `bj_wordmark.hpp` | Bitmap of the wordmark, written by a tool |
| `bj_icons.hpp` | Bitmaps of the icons of the screens, written by a tool from the pictures in `spec/display` |
| `bj_sketch_log.hpp`, `bj_sketch_log.cpp` | Log of the machines |
| `bj_build_info.hpp` | Commit of the build, written by the build tool |

Rule that every addition follows: what can be computed without the board goes in `bj_logic.hpp` and gets a host test; what draws goes in the machine of the display; what touches the variables of Waveshare, the operating system or the bus goes in `bj_blackjack.hpp`.

### 3.1 Screens of the loop

Once the loop runs the display shows five screens in turn, 5 s each (BJ-FRS-DSP-002). The four screens with values have one layout (BJ-FRS-DSP-018):

| Columns | Rows | Content |
|---|---|---|
| 0 to 27 | 0 to 31 | Icon of the screen: a frame of 28 by 32 pixels with a drawing inside; columns 28 to 31 stay dark, so that the text does not touch the icon |
| 32 to 127 | 0 to 7 | Title, at most 16 characters. On the WiFi screen the number of clients is at its right |
| 32 to 127 | 9 | Rule |
| 32 to 127 | 15 to 22 | First line: label in a column of 5 characters, then the value |
| 32 to 127 | 25 to 31 | Second line, the same. Its letters stand on row 31, the lower edge of the icon (word of the owner of 2026-12-10); the eighth row of the font, used only by the tail of g, j, p, q and y, falls off the display |
| 116 to 127 | 15 to 31 | On screens 1 and 2, only while the battery is charged: the bolt, 12 by 18 pixels (3.5) |
| 116 to 125 | 0 to 13 | On screen 4 with input 1, 2 or 3 of the regulator: the number of the input, at twice the size of the text; the rule then ends at column 111. The cell of a character at that size is 12 columns: from column 118 it passed the right edge and the display library drew the number on the next line, over the icon (seen on the board, FW-D-069) |

| Screen | Icon | Title | Lines |
|---|---|---|---|
| 1 system | processor | name of the version | UP minutes since power-on; BAT charge left as a percentage, "--" while not known |
| 2 power | battery | POWER | BAT supply voltage; USED energy since power-on |
| 3 WiFi | waves | WIFI, and CLIENTS with their number | AP name of the access point; KEY its password |
| 4 terrain, with input 1, 2 or 3 of the regulator | the terrain in use: tiles, loops of a carpet, a road, blades of grass, stones | name of the terrain: HARD FLOOR, CARPET, ASPHALT, GRASS, GRAVEL; at its right the number of the input | CAL points calibrated of the five from 0.05 m/s, forward and backward, and the largest uncertainty of those points as a percentage of the speed, as in "F5 B3 0.24%", "--" with none; PID the three gains of the regulator in use, as in "20 500 0"; during a calibration cycle the second line is RUN with the speed and the phase (OUT, BACK, REST) |
| 4 RAW, with input 0 | a broken line, a signal as it comes | RAW | ODO the name of the terrain in use, whose travel of one count is all that acts of its calibration; PID the three gains |
| 5 wordmark | none | none | the wordmark over the whole width |

How to add or change a screen: the requirement first (BJ-FRS-DSP-002 to DSP-005, DSP-021); the text of every line is a function of `bj_logic.hpp` with its host test (FT-H11); the icon is a picture of 32 rows of 32 characters in `spec/display`, turned into `bj_icons.hpp` by `docs/tools/export_icons_header.py`; `DisplayTurn::compose` only places them. A value is read when the screen is drawn, never kept. The screen is sent 16 bytes per pass as every picture (BJ-FRS-DSP-006).

### 3.2 Capture of the edges

What the board gives (analysis of 2026-12-09, record of FW-OI-026 in the evidence folder): each encoder phase reaches the processor through 10 ohm and nothing else; the motor wires run in the same cable and switch 12 V in tens of nanoseconds, 100 thousand times a second; a Hall output is strong when low and weak when high. Short spikes, and trembling when a wheel rests at the switching point of a sensor, reach the pins. The capture unit of the processor has no filter.

The pulse counter of the reference is not disturbed because it has a filter and because it counts both edges of a phase with the level of the other as direction: a spike is one count up and one down. The capture follows the same rule, in the interrupt, so that it is right for the same reason:

| Step | What the interrupt does on every edge of the captured phase |
|---|---|
| 1 | It reads the level of the captured phase and of the other phase |
| 2 | Level of the captured phase as remembered: the event changed nothing (a spike already over). Counted as rejected, nothing else |
| 3 | Otherwise the level is remembered and the captured count changes by one: plus one when the two levels are equal, minus one when they differ. The unit is the count of the pulse counter |
| 4 | Mark: on a rising edge that brings the count to a value different from the one of the previous mark, the time latched by the hardware and the count are kept. The period-based speed is computed between marks |
| 5 | While a recording of the diagnostics is on, the event is stored |

Consequences: after an event lost by the hardware the decoder is not left in the wrong phase, because the levels are read and not assumed (the counts that the lost event cost are seen by CAP-008); a spike while the phase is high ends with a rising edge at the count of before, so the mark does not move; the marks are all rising edges, so the duty cycle of the sensor does not enter the speed. The pulse counter stays the authority for the travel; at every window the two counts are compared (CAP-008).

Rule for a change: nothing that counts edges of one kind only, and nothing that trusts the kind of edge reported by the hardware in place of the levels. The logic is `EdgeDecoder` in `bj_logic.hpp`, tested on the host with spikes, trembling and lost events (FT-H20).

### 3.3 Diagnostics

The diagnostics are part of the firmware, not a build of their own, so that they can be used on any rover when needed. One machine, DIAG, in `bj_diagnostics.hpp`; its logic (store of the events, texts of the lines, keepalive) is in `bj_logic.hpp`.

| State | Number | What it does | Leaves to |
|---|---|---|---|
| IDLE | 20 | normal operation: no memory held, the interrupt stores nothing | RECORDING on command 154 with 1; TIMING on 154 with 4 |
| RECORDING | 30 | the interrupt stores every event of the capture | HOLDING when the store is full or on 154 with 2; IDLE on 154 with 0 or with the keepalive |
| HOLDING | 40 | the events are held for the host | DUMPING on 154 with 3; RECORDING on 154 with 1; IDLE on 154 with 0 or with the keepalive |
| DUMPING | 50 | one line 1015 per pass, only with room in the transmit buffer | HOLDING after the last line; IDLE on 154 with 0 or with the keepalive |
| TIMING | 60 | the time of every pass of the loop is counted in bins; line 1016 on command 154 with 5 | IDLE on 154 with 0 or with the keepalive; starts again from zero on 154 with 4 |

Standard, for this and for every diagnostic function added later:

- a diagnostic function is a state of this machine, entered by command 154 and answered by line 1014;
- every state but IDLE ends by itself 2000 ms after the last command 154 or 155 (keepalive): a host that goes away leaves the rover in normal operation;
- memory is taken on leaving IDLE and freed on entering it;
- a diagnostic state never writes a set-point, the motion time-out or the input of the regulator. The owner allowed the diagnostics to be exclusive; the edge trace did not need it, so nothing of the normal operation is suspended. A later function that needs to be exclusive says so in its row and suspends only what it names;
- nothing waits: a dump is paced by time, one line every 125 ms unless the host asks another period. The period comes from the byte budget of the port (11520 bytes per second carried, 8700 for the feedback, 2016 for the dump). Asking the port for room before every line was not enough: with 512 and with 1024 bytes of room asked, passes of 33 to 83 ms were measured on 2026-12-09 and the port was saturated; why the room reported did not prevent the wait is not known (FW-OI-028). Line 1014 reports the room and the longest write, so that it can be measured with a period of 0;
- the commands are kept in a queue of four and served one per pass: two commands that come in the same pass are both carried out.

### 3.4 Regulator of the speed, and its calibration

#### 3.4.1 How it is built

The machine MOTION (`bj_motion_sampler.hpp`) owns the speed of the two sides. Its state is the input of the regulator, chosen by command 151:

| State | Number | Input | Who computes the output | Period |
|---|---|---|---|---|
| IDLE | 20 | 0, the speed of Waveshare | the regulator of Waveshare, unchanged | 100 ms |
| WINDOWED | 30 | 1, the windowed speed | the regulator of Blackjack (`bj::Regulator`) | 75 ms |
| PERIOD | 40 | 2, the period-based speed | the regulator of Blackjack | 75 ms |
| MAPPED | 50 | 3, the windowed speed with the map | the map of the output (`bj::OutputMap`) plus the regulator of Blackjack | 75 ms |

A change of state is accepted only at rest (SAF-004, SAF-005), from any of the four states to any other. The input is a setting, kept by the machine apart from its state (`select_`): an emergency or an error takes the machine out of these states and does not change the input (SPD-004). The formulas of each input, figures from the records and what a host does with them are in annex B of BJ-FIC-001. In every state:

- the gains are the ones of Waveshare, set by command 2 (`{"T":2,"P":20,"I":2000,"D":0,"L":255}` at start) and lost at the next start;
- in IDLE, WINDOWED and PERIOD two rules stand between the regulator and the motor driver (`bj::appliedOutput`): an output below the threshold of 23 is not applied, and nothing is applied at rest with a set-point of zero. In MAPPED only the second rule stands (`bj::mappedOutput`);
- what is applied is carried by line 1010 in the fields `ol` and `or` (EXT-009), with every input.

The threshold is a dead zone: near it the applied output jumps between zero and 23. At low speed, where the output needed is close to the threshold, this is seen as motion in jerks (runs of 2026-12-09, in the record of the bench session of that day, folder `evidence/` of the firmware work).

The integral gain by the speed (SPD-033; FW-D-076). At every computation of the regulator of Blackjack of a side the machine MOTION gives it the proportional and the derivative gain of command 2 as they are, and the integral gain times `integralShare` of the set-point of the side (`bj_logic.hpp`): 1 up to 0.075 m/s, 0.075 m/s over the size of the set-point up to 0.30 m/s, 0.25 from there. The sum of the regulator is not touched when the factor changes. The regulators of Waveshare (input 0) are not given this factor.

#### 3.4.2 Procedure of calibration on the floor

The regulator is calibrated on the floor, with the rover complete, never with the wheels in the air: with no friction and no load the answer is not the one of the rover. The input and the gains are frozen before any data of a study are taken (project record).

What is needed: a straight lane at least 2 m long with a start line (the one used on 2026-12-09 is in `evidence/floor_track_2026-12-09.jpg`: 2 m long, lanes of 0.5 m, marks at 0.5 m and 1.5 m); a rule that reads the millimetre; the serial cable long enough to follow the rover; the owner present, ready to lift the rover.

1. Read the supply voltage. No run below 11.0 V.
2. Place the rover on the start line, straight in the lane. Mark the point of the rover that is on the line: every travel is measured to that point.
3. Start one run: `test/bench/pass_times.py <port> <record> --x=<speed> --input=<input> --extended --seconds=<n>`, with `--pid=<P>,<I>,<D>,<limit>` when the gains are not the ones of the start. Choose the seconds so that the travel stays below 1.5 m. The tool opens the port, which restarts the base: the wheels move about 30 s later. It repeats the command every 0.25 s; when it ends, it sends a command of zero speed.
4. The owner reads and says: the travel to the millimetre; the side shift at the front and at the rear wheel; whether the motion was smooth or in jerks, and how often.
5. From the record (lines 1010) take, for each side, away from the first and the last second: the mean of the windowed speed; how many times it fell below half the set-point; the delay between the first command and the first count; the mean of the applied output (`ol`, `or`) and the share of lines in which it is zero; the travel by the counts against the travel measured.
6. Write the run in the state file and in the session record: version of the firmware (line 1011), input, gains, speed, what was measured in 4 and 5.
7. Repeat 2 to 6 for each speed of the set: 0.02, 0.05, 0.10, 0.15, 0.30 and 0.50 m/s.
8. The map: for each side, the mean applied output against the mean speed at each speed of the set, and the straight line through them (output = a + b x speed). It says what output each speed needs on that floor, and how far the two sides are from each other.
9. A set of gains is accepted when, at every speed of the set: the mean speed is the set-point within 2 percent; the windowed speed does not fall below half the set-point; the first count comes within 0.5 s of the first command; the owner sees a smooth motion; the side shift over 1 m is below 10 mm. These limits are proposed during implementation and are to be confirmed by the owner.
10. Freeze: the input, the gains and the map are written as a decision in the register of decisions of the firmware work, with the version of the firmware. After it, a change of any of them makes the data taken before not comparable.

Done so far (2026-12-09, WV 0.96 BJ 0.5.0, which did not carry the output): input 1 and input 2 at 0.05 m/s; input 1 at 0.05 m/s with the integral gain at 2000, 500 and 125. With a lower integral gain the motion is smoother and the start is later (about 3 s at 125); input 2 is worse than input 1 on the floor. One gain for every speed does not give a ready start and a smooth motion together.

#### 3.4.3 The input with the map (state MAPPED)

The map says what output each speed needs on the floor: one straight line per side, output = offset + slope x speed. The offset is the output that only overcomes the friction; the slope is the output per metre per second. At power-on the map is the one measured on 2026-12-09 with the procedure of 3.4.2:

| Side | Offset | Slope, per m/s |
|---|---|---|
| left | 11.5 | 205.8 |
| right | 12.7 | 207.9 |

The speed of the map is in true metres (from WV 0.96 BJ 0.9.2; the slopes measured with the nominal travel per count, 201.3 and 203.3, divided by 0.978), and the map is the one of a supply of 11.32 V, read while moving (mean of the four runs from 0.10 m/s). The motor driver gives the motors a share of the supply, so the same output is a higher voltage with a fuller battery: the firmware multiplies the value of the map by 11320 mV over the supply voltage, a slow mean of the readings (SPD-015; `bj::supplyFactor`, `bj::SupplyMean`). Measured on 2026-12-10 at 12.06 V while moving: output 29.8 at 0.10 m/s on the left side; the map scaled by 11.32 / 12.06 gives 29.7.

In MAPPED the output of a side is the value of the map at the set-point (the feed-forward term, with the sign of the set-point, zero at a set-point of zero) plus the output of the regulator fed by the windowed speed. The motion starts from the right output at once, and the regulator is left with the difference between the map and the floor of the day. There is no dead zone: an output of 12 to 22, which is what 0.02 to 0.05 m/s need, is applied as it is. At rest with a set-point of zero nothing is applied and the regulator is put back to zero, so the next motion starts from the map alone.

Command 157 reads the map (line 1017). Command 156 changes it, whole or not at all, only at rest and within its limits (offset 0 to 60, slope above 0 and up to 600); the change is lost at the next start. A new calibration is therefore tried with no flash; when it is accepted, its values become the ones of the start in the next version, with a decision.

Since WV 0.96 BJ 0.9.4 the map has one line per side for each direction of motion, and each terrain has its own (3.4.6): the feed-forward term of a backward set-point comes from the backward map. Until a backward map is measured it holds the forward values: nothing says that the drive train asks the same output both ways (BJ-FST-001, chapter 18).

Where each thing is: the map and its limits, `bj::OutputMap` in `bj_logic.hpp`; the rule of the output, `bj::mappedOutput` there; the state, the commands and line 1017, `bj_motion_sampler.hpp`; the transitions, `bj_states.hpp`. Host tests FT-H22, FT-H25 and FT-H16.

#### 3.4.4 Adaptation of the sides to the speed and to the terrain

What was wrong. On the floor the rover travelled 2 to 3 percent less than its counts said, and drifted to the right in every run, also with the two counts equal. Neither is a matter of the regulator: the regulator makes the counts right, and the counts are not the path.

The data (2026-12-09 and 2026-12-10; table in the session records and in BJ-FST-001): 14 runs from 0.02 to 0.50 m/s; in 12 the owner measured the travel by tape and the side shift at the front and at the rear wheel; every record holds the rate gyro of line 1001 at 20 Hz and the counts of line 1010.

1. Travel of one count. Travel by tape over travel by the counts: 0.9765 on the seven smooth runs (standard deviation 0.0027). A value per speed was tried in WV 0.96 BJ 0.9.2 and taken away: four of its six points rested on one run each, and the five runs at 0.05 m/s alone span 0.968 to 0.976, as much as the whole table.
2. Drift. Curvature of the path with equal counts, from two measures that do not share an error: the side shift (2 x shift / travel squared) and the change of heading by the rate gyro (bias from the rest before and after the run; 16.4 counts per degree per second). They agree: 0.037 per metre from the gyro within the runs (standard error 0.006), 0.030 as the mean of the runs; radius about 30 m. Per speed, smoothed over the neighbours: 0.026, 0.029, 0.038, 0.043, 0.038, 0.031 per metre.
3. How much a difference between the sides turns the rover. Deduced at first from the same records (differences that were not commanded): 0.585 per metre. WRONG: those differences were the noise of the counts. One run with a commanded difference (2026-12-10, R016) gave 2.4 to 3.0 per metre per unit of difference achieved, an effective track of 0.33 to 0.41 m, and 1.4 to 1.8 per unit commanded (BJ-FST-001, chapter 13).
4. Trim. The fixed tables of WV 0.96 BJ 0.9.2 (4.5 to 7.4 percent) came from the wrong value of point 3 and turned the rover to the left by 50 mm in 1.27 m. They are taken away in WV 0.96 BJ 0.9.3: the difference between the sides is now found by the base itself (3.4.5).

How it is used (SPD-013, SPD-014, SPD-022; `bj::Adaptation` and `bj::TravelTable` in `bj_logic.hpp`, used by the machine MOTION in the states WINDOWED, PERIOD and MAPPED). The speed of a side is its counts times the nominal travel times (1 - c x (1 - k)); k is the value of the table of the travel of the terrain in use, for the direction in which the count moved in the window and at the size of the last set-point of the side that was not zero (six points per direction, 0.9765 until measured: with them the factor is 1 - c x 0.0235 as before); c is the coefficient of the terrain, 1 on the floor of the calibration, 0 for the nominal wheel; command 159 reads it (line 1018), command 158 changes it at rest, with no flash; lost at the next start. The set-point of the right side is multiplied by 1 + u / 2 and the one of the left by 1 - u / 2 when the two have the same sign; u is the steering correction of the machine HEADING.

How to measure the travel again (another floor, other wheels, a different load): the runs of 3.4.2 at the six speeds with the hold on; per run the travel by tape over the travel of the counts. The travel per count moved by about 1 percent between runs with and with no difference between the sides (BJ-FST-001, chapter 12): it is measured with the control that will be used.

The reference (state IDLE, input 0) uses the same travel of one count as the speed windows, with the coefficient of the terrain: its regulator and line 1001 take every step of the count times the nominal travel times 1 - c x (1 - k), k being the value of the direction of the step (SPD-016; until the review of 0.9.4 the coefficient was left out here, and the two travels of the base differed whenever it was not 1; the lines marked "BJ:" in `movtion_module.h`). The travel of line 1001 is the sum of the steps: upstream multiplied the whole count by one scale, which would move the travel already made at every change of k.

Why the direction of the count and not of the command: during a reversal the wheels still roll the old way for some counts, and those counts belong to the table of the way they roll.

Not measured: anything going backward (travel per count, drift, answer, output); anything on a terrain other than the hard floor; the answer of the rover at other speeds than 0.10 m/s; a turn on the spot. The calibration of 3.4.6 and 3.4.7 is how they get measured.

#### 3.4.5 Heading hold (machine HEADING)

Why. A fixed correction between the sides is right for one floor, one load and one day, and its size could not be deduced from records (3.4.4). The base has a rate gyro: it can see by itself how much it turns, keep the line, and find what each side needs at each speed. Idea of the owner (2026-12-10, R014); derivation, choice of the gains and simulation in BJ-FST-001, chapter 15.

![The machine HEADING: its states and transitions](heading_machine.svg)

The machine HEADING (`bj_heading.hpp`) is called at every pass of the loop and works every 20 ms.

| State | Number | What it does |
|---|---|---|
| INIT | 0 | goes to SETUP |
| SETUP | 10 | reads the record of the calibration from the flash; factory values when it is missing or fails its check |
| IDLE | 20 | the rover is at rest: after 1 s with no reading refused, the zero of the gyro is updated at every reading; a reading farther than 8 counts from the zero (the rover moved by hand) is refused and the second starts again; every reading at rest, taken or refused, also goes to a block of 250 (5 s, `GyroZero::watch`), dropped when the rover moves: when a whole block is steady (standard deviation of 4 counts or less), its mean is no larger in size than 82 counts and is more than 3 counts from the zero, the zero starts again from that mean and is valid at once (a zero that truly moved or was taken wrong: without this the gate would keep it for ever; the rule of the round before, 250 refused readings in a row, never fired for a zero 6 to 12 counts off, where the spread of the gyro puts some readings inside the gate: third review); a changed calibration is sent to SAVE after 2 s at rest and 2 s after the change was seen |
| HOLD | 30 | straight command: heading from the gyro, steering correction from the law of SPD-018; the table learns when the hold ends |
| FREE | 40 | the rover moves and the hold does not apply: the correction is the value of the table |
| SAVE | 50 | the record is written to the flash, once, and the machine goes back to IDLE |

| From | To | When |
|---|---|---|
| INIT 0 | SETUP 10 | at once |
| SETUP 10 | IDLE 20 | table read, or factory values taken |
| IDLE 20 | HOLD 30 | the rover moves and the conditions of the hold are met |
| IDLE 20 | FREE 40 | the rover moves and a condition of the hold fails |
| IDLE 20 | SAVE 50 | the calibration changed (a table learned, a command of 3.4.6, the uncertainty of a leg), the rover has been at rest for 2 s and the change was seen 2 s ago |
| HOLD 30 | IDLE 20 | at rest (the table learns first) |
| HOLD 30 | FREE 40 | a condition of the hold fails (the table learns first) |
| FREE 40 | HOLD 30 | the conditions of the hold are met |
| FREE 40 | IDLE 20 | at rest |
| SAVE 50 | IDLE 20 | written, or the write refused |

Conditions of the hold, all of them: the input is 1, 2 or 3; the hold is on (command 160); the zero of the gyro is valid; the two set-points are equal and at least 0.04 m/s in size (below, the error of the zero bends the path more than the drift does); the wheels do not roll against the command (after a reversal the hold waits for them). A change of the set-point during a hold ends that hold (the table may learn for the old speed) and begins another, with the heading at zero again: a host that changes the speed at every command is held on its heading rate, and teaches nothing to the table.

The law (SPD-018), per metre of travel so that it behaves the same at every speed: u = I - d x 2.0 x f x heading; I changes by -d x 2.0 x f x heading x step of travel; f is the factor of the set-point of the hold (`holdFactor`, taken at `HeadingHold::begin`): 1 from 0.20 m/s, 0.20 over the speed below, at most 2, because the correction is a share of the speed and with fixed gains a degree asks less and less between the sides as the speed goes down; d is 1 going forward and -1 going backward; heading in radians, to the left positive. I starts at the value of the table. At regime the heading is zero and I is what the rover needs. The side balance the fused heading works with is the one the base has stored for the terrain and for the direction of the hold, or, while the host has given two (command 160 with 7; SPD-031), the one given for the direction of the hold: the machine HEADING keeps the two values and the switch as settings of its own, beside the switch of the fused heading, and hands the balance to `HeadingFusion::begin` when a hold begins; nothing of it is in the record of the calibration. There are two tables for each terrain, one per direction of motion: a hold going forward starts from the forward table and teaches it, a hold going backward the backward one (WV 0.96 BJ 0.9.3 had one table and learned nothing going backward). The point of the table nearest to the speed takes it only when the hold ended settled (SPD-019): at 0.045 m/s or more in size, after at least 0.5 m, the last 0.3 m with the heading within 0.2 degrees, I not at its limit, and a change of 0.001 or more. After 0.5 m from a table that is far the integral has done a quarter of its way (model of BJ-FST-001): the table gets there over a few runs, each starting from where the last one ended. The hold keeps the heading, not the line: the side shift made while it converges stays, which is why it starts from the table.

The heading that the law uses (SPD-029; `bj::HeadingFusion` in `bj_logic.hpp`; BJ-FST-001, chapters 23 and 24). In the first cycles on the floor the gyro and the counts of the two sides disagreed. By the reading of those records on which this design rests (the first of the two of the study, chapter 23.3; the records cannot tell them apart) the zero of the gyro while the rover moves is not the one taken at rest, by up to 0.19 degrees per second in a leg: with the gyro alone the hold then steers the rover off its line to cancel a turn that is not there, 2 degrees in a leg of 20 s. The encoders of the two sides do not drift in time: with the side balance of the terrain for the direction of motion (3.4.6) the difference of travel between the sides is the turn of the rover. So the heading of a hold is a fused one. Each step of 20 ms it goes on by the rate of the gyro less a bias; the heading of the encoders goes on by ((1 + balance) x step right - step left) over the effective track of 0.37 m; the difference of the two corrects the heading by 1.0 per second and the bias by 0.25 per second squared (a filter of the second order, critically damped, natural frequency 0.5 rad/s: the gyro for the changes faster than about 2 s, the encoders for the slower ones). A difference beyond 0.5 degrees is a wheel that slipped: the heading of the encoders starts again from the heading, nothing is corrected and the event is counted. The bias stays within 0.25 degrees per second (0.19 is the largest error of the zero in motion by that reading) and starts from zero in every hold. A bias that stays at its limit says that the two sensors disagree steadily by more than it may take. After 2 s there without a break, or at a difference beyond 0.5 degrees while the bias is at its limit, the object drops the encoders for the rest of the hold (`drop()`): the heading is put to the sum of the gyro alone, which the object keeps, and goes on with it; the bias is put to zero, no slip is counted, and the lines 1019 and 1021 say it (`fz` 2). The cause is not known to the hold: a side balance that is not the one of the rover, a zero off by more than 0.25 degrees per second, or both by less. Putting the heading to the gyro alone is right for the first (what the encoders had put in the heading, 2.4 to 2.6 degrees in the probe of the second review, is taken out, and the hold steers the rover back) and costs little for the second (the hold is then the one it would have been without the encoders, wrong by its zero as before this function existed). The step of the drop returns that change of the heading to the law of the hold as any other. The object is one per machine, begun with the hold (`beginHold`), which decides there, for the whole hold, whether the encoders are used: the fused heading switched on (command 160 with `cmd` 6 and 5; a member of the machine, kept through an emergency as the switch of the hold is), a side balance of the direction of the hold with an uncertainty of 0.30 percent or less, which is four legs or more behind it (`balanceUsable(direction)`), and a set-point of 0.20 m/s or less in size (`fuseSpeed`: compared in tenths of a millimetre per second with 0.2005, because the machine of the motion carries it in single precision; `holdSpeed` does the same for the least speed of a hold, 0.04 m/s, which in single precision is 0.0399999991 and had no hold before) (above it an error of the balance costs more per metre than the zero of the gyro: BJ-FST-001, 24.2); `begin` itself refuses a balance that is not a number or beyond its limit, and the steering correction of a value that is not a number is zero (`steerLimit`). When the encoders are not used the same object gives the heading of the gyro alone, so the hold has one path. What the filter cannot see: the two sensors disagree by the error of the balance times the speed over the track, and below 0.25 degrees per second that is taken for an error of the zero (a balance 1 percent off at 0.05 m/s: 0.08 degrees per second, 1.55 degrees of turn per metre). A cycle at 0.30 m/s or more stops the use of a balance that is more than 0.30 percent from what that cycle finds (3.4.7): a distance between two values found, each with its own error, so that a move of 0.30 percent is stopped by 50 cycles in 100, of 0.40 by 73, of 0.50 by 89, of 0.60 by 97 (model of the third review); a balance within about 0.5 percent of the true one can stay in use. A hold that began in a leg of a calibration cycle goes on, with the gains and the heading it began with, when the set-point becomes smaller in size with the same sign: that is the ramp at the end of a leg at 0.30 or 0.50 m/s (3.4.7), which would otherwise be a chain of holds of 20 ms, each starting from the table; any other change of the set-point ends the hold and begins another, as before. Command 160 with 9 (SPD-032) writes the two balances given by the host into the calibration of the terrain in use, as balances of four legs, at rest and outside a cycle (`carryOut`), and counts the change so that the record is written. The object also sums what the gyro alone said, the time and the travel of each side over the hold: the machine CALIB takes them from the result of the hold for the side balance (3.4.7). HEADING asks MOTION for the travel of each side to this moment (`travelNow`, the one the machine CALIB ends its legs on), by a function given at the construction.

A table is six values in parts of the speed. The tables are part of the calibration, kept in the flash in one record (3.4.6), in the file `/bj_trim.bin` of the file system of the base, the one the missions of Waveshare use. Writing is done only in SAVE, at rest; how long it takes is not measured. A write that fails is not tried again by itself (`saved` 0 in line 1019). The record is read once: a second SETUP after an error keeps the table in use. Command 160 with `cmd` 2 puts the factory values back in the two tables of the terrain in use and has them written: the next straight runs find them again. The cycle that finds them on purpose, one speed at a time, is the machine CALIB (3.4.7).

How the heading hold and the other parts meet: the machine MOTION asks HEADING for u at every computation (a function given at the construction, as for the supply voltage) and gives it to `bj::Adaptation::setpoint`; HEADING asks MOTION whether the rover is at rest, for the two set-points, for the windowed speeds, for the travel of each side and for the input. Neither holds a pointer to the other.

Where each thing is: zero, table, law and fused heading, `bj::GyroZero`, `bj::TrimTable`, `bj::HeadingHold`, `bj::HeadingFusion` in `bj_logic.hpp`; the machine, `bj_heading.hpp`; states and transitions, `bj_states.hpp`; commands 160 and 161 and the file of the flash, `bj_blackjack.hpp`. Host tests FT-H26, FT-H27, FT-H36 and FT-H38; bench procedures FT-B20, FT-B21 and FT-B24.

Limits known before any run (BJ-FST-001, chapter 14): the zero moved by 0.04 degrees per second on the mean across a run of the night (0.11 at most), which bends the path by 0.007 per metre at 0.10 m/s and by 0.015 at 0.05 m/s, above the limit of FT-B20 there; nothing is measured going backward: the backward tables start from the forward factory values, on the reasoning of BJ-FST-001 chapter 18 that the cause of the drift stays on its side; nothing of the machine has run on the board; the scale of the gyro is read in the source of the library and in the datasheet, not yet checked against a known angle (FT-B21).

The emergency state of the machine HEADING (SPD-020, SPD-021; FW-D-079). The base starts latched, so the machine goes to its emergency state before its set-up. In that state it reads the record of the flash, once (the same reading as in the set-up, which does nothing when the record was read already), and answers a pending command 161 or 166; a command 160 or 165 is refused at once (`ok` 0) and not kept, so that it is not carried out at the release (review of 45935e9, R99-02). Commands 161 and 166 have a place each, apart from the one of command 165 and the one of command 160: each is answered after what was carried out in the pass (R99-27). Nothing is driven and nothing is written. Before this change the record was read at the first release of the emergency only, and until then the calibration in memory, which the machines MOTION and DISPLAY use too, was the factory one.

#### 3.4.6 The calibration: terrains, directions, record

What the calibration is (`bj::Calibration` in `bj_logic.hpp`, one object built in `bj_blackjack.hpp` and given to the machines MOTION, HEADING and CALIB and to the display):

| Per terrain (five) | Per direction (forward, backward) | Size | Found by | Read with | Changed with |
|---|---|---|---|---|---|
| Table of the steering correction | six points | 12 values | the base, from its holds (3.4.5), in any straight run and in the cycles of 3.4.7 | command 161, line 1019 | the holds; command 160 with 2 (factory) |
| Uncertainty of each point of the correction | six points | 12 bytes | the base, at the end of each leg of a cycle (3.4.7) | command 166, line 1022 | the cycles |
| Table of the travel of one count | six points | 12 values | the owner with a tape, in the first cycle of each speed | command 159, line 1018 | command 162 |
| Map of the output | one line per side | 8 values | the host, from the records of the legs | command 157, line 1017 | command 156 |
| Side balance, uncertainty and supporting legs | one per direction | 2 values and 4 bytes per terrain | the base, from qualifying fast legs after a completed cycle (3.4.7) | lines 1019, 1022 and 1025 | the cycles; command 160 with 2, 3 or 4 clears learned values; 7/8 select or remove volatile host values; 9 stores them |

Five terrains, chosen for where a rover of this size is driven (BJ-FST-001, chapter 20, with the literature): 0 HARD FLOOR, the floor of every measurement so far; 1 CARPET; 2 ASPHALT; 3 GRASS; 4 GRAVEL. One is in use: every table read or changed is the one of the terrain in use, command 165 chooses it at rest (never during a cycle), command 166 reads it, and it is kept in the record. A terrain never calibrated holds the factory values of the hard floor and says so: uncertainty 255, nothing set. The coefficient of the terrain of 3.4.4 stays as a quick scale of the loss of travel on the terrain in use, and is 1 at every start.

The record (SPD-020; `bj::encodeCalibration`, `bj::decodeCalibration`): 782 bytes, the mark "BJC3", the terrain in use, five blocks of 154 bytes, each with the side balances forward and backward as its 33rd and 34th values and, in its last four bytes, the uncertainty and the count of the legs of the balance forward and then of the balance backward (a balance with an uncertainty of zero, a balance known with no leg or with more than 8, and one not known with a value or a leg are refused); a record of the form of 0.9.4 to 0.9.6 (752 bytes, mark "BJC2", blocks of 148 bytes with one balance) is read whole but for its balance, which is not carried: both balances are then not known (FW-D-075); a record of the form before the side balance (732 bytes, mark "BJC1", blocks of 144 bytes) is read whole with no side balance (`decodeTerrain` reads a block of each of the three forms) and is written again in the form of now at the first rest; a check sum (the CRC-32 of the bytes before it, which sees every error of up to 32 bits in a row and every exchange of two different bytes; the first form of this record had a rotating sum, which the review showed blind to two bytes exchanged 32 apart). Read once, in the first SETUP of HEADING; written by HEADING in its state SAVE, at rest, 2 s after a change was seen, to a second file that is read back and compared and then takes the name of the first (`trimSave` in `bj_blackjack.hpp`): a loss of power during the write leaves the old record, and a write that the file system did not complete (no room) is seen before the good record is replaced. Where the file system does not let a file take the name of one that exists (the example of the maker of the chip removes the old file first; not yet tried on this board, FT-B22), the old file is removed and the name given again, and a loss of power between those two steps leaves the second file, whole, which `trimLoad` reads when the first is missing. The write holds the loop for its time (not yet measured, FT-B22), which is why it is made at rest only, never during a cycle, and why a cycle is not started in the pass of the write. The commands that change the calibration (156, 158, 162, 165, 160 with 2 to 4) are refused during a cycle: a cycle is run on one calibration from its start to its end. Every machine that changes the calibration counts the change (`Calibration::touch`); HEADING sees the count move and writes. A record of the form of 0.9.3 (32 bytes) is read as the forward table of terrain 0 and written again in the new form. A record that fails any check (the sum, a value outside its limits, an uncertainty that is neither 0 to 250 nor 255, a bit with no meaning, a byte that shall be zero) gives the factory values for everything: a calibration is never half read.

Screen 4 of the display (3.1) shows the terrain in use from the same object: nothing is copied. The object also counts the choices of the host: the machine HEADING calls `choose()` when it takes command 165, and the machine of the display, which sees the count move in its state IDLE (`chosenTerrain`), shows screen 4 at once and holds it for the 5 s of a screen, unless the custom text is shown (DSP-021, FW-D-065). A terrain read from the record uses `select()` and is not counted. The machine MOTION counts in the same way the commands 151 it takes (`inputChoices()`), and the display adds the two counts. Input and gains are read when screen 4 is drawn and kept only to see a change: while screen 4 is shown, a gain changed by command 2, or an input that is no longer the one drawn, draws it again (`changedDrive`), and its 5 s go on (FW-D-067).

#### 3.4.7 Calibration cycle (machine CALIB)

Why a machine of the base. The owner (2026-12-10, R023 and R026): the calibration has a leg forward and a leg backward at each speed; the host starts the procedure for one speed and repeats it; the base learns and says how uncertain the result is; it can be stopped at once. A leg must end at a travel, not at a time, and must stop when the host is gone: both belong to the base, which counts the travel and keeps the time-out.

![The machine CALIB: its states and transitions](calib_machine.svg)

The machine CALIB (`bj_calibrator.hpp`) is called at every pass of the loop and works every 20 ms. It is the only addition that writes a set-point, and it does so through one function given at its construction (`bjCalibrationDrive` in `bj_blackjack.hpp`, which calls `setGoalSpeed` of Waveshare), once at the start of each leg and once at its end.

| State | Number | What it does |
|---|---|---|
| INIT | 0 | goes to SETUP |
| SETUP | 10 | if a cycle was cut by an emergency or an error, says so with line 1020 (result 27); then IDLE |
| IDLE | 20 | waits for command 163 with `cmd` 1; checks the conditions of the start |
| PREPARE | 30 | rest before the leg forward: the block of the gyro in progress is dropped (`zero_restart`) and the rest ends when one steady block was taken (5 s); its mean is the zero kept for the leg; no steady block in 16 s: result 12 |
| OUT | 40 | leg forward: set-points given once below 0.20 m/s; at 0.30 and 0.50 m/s raised in a ramp of 1 s from the start and lowered by the travel left before the stop; sums of the leg, taken only in the steps at the speed of the leg; a far leg remembered is forgotten on another terrain and after a command that took the balances away or wrote them (a count kept in the calibration, moved by the machine HEADING when it carries out 160 with 2, 3, 4 or 9); every set-point of a ramp is compared with what the base then holds, and one not taken ends the cycle with result 28; ends at the length of the leg, counted from where the hold came in force when that is within 0.05 m of the start |
| REST_OUT | 50 | rest to one steady block of the gyro from the moment the rover is at rest; then the record of the leg forward (line 1021) and the uncertainty; no steady block in 16 s: result 12 |
| BACK | 60 | leg backward, to the travel of the leg forward |
| REST_BACK | 70 | rest of the same kind; then the record of the leg backward, the end of the cycle (line 1020) |
| ABORT | 80 | both set-points to zero, the reason sent in line 1020, then IDLE |

| From | To | When |
|---|---|---|
| INIT 0 | SETUP 10 | at once |
| SETUP 10 | IDLE 20 | at once |
| IDLE 20 | PREPARE 30 | command 163 with `cmd` 1 and every condition of the start met |
| PREPARE 30 | OUT 40 | at rest, and one steady block of the gyro taken in the rest |
| OUT 40 | REST_OUT 50 | the travel of the leg reached its length |
| REST_OUT 50 | BACK 60 | at rest, and one steady block of the gyro taken in the rest |
| BACK 60 | REST_BACK 70 | the travel backward reached the travel at rest of the leg forward less the roll-out of that leg |
| REST_BACK 70 | IDLE 20 | at rest, and one steady block of the gyro taken in the rest: cycle completed |
| PREPARE 30, OUT 40, REST_OUT 50, BACK 60, REST_BACK 70 | ABORT 80 | any stop of the list below; from the three rests also no steady block of the gyro within 16 s of rest (result 12) |
| ABORT 80 | IDLE 20 | set-points at zero and reason sent |

The machine MOTION after an emergency or an error starts again in the state of the input it had (`stateOfInput()`, from SETUP), with its own regulators from zero: the input is a setting and is not touched (FW-D-070; until then the machine started again in IDLE and put the input back to 0, sixth review, so that the input said agreed with the regulator that drove). While the emergency is in force the machine is in EMERGENCY and drives nothing; it still carries out the commands that wait (input, map, coefficient, travel: `carryOutCommands()`) and closes the speed windows, so that the condition of rest is true to the wheels; a new input taken then changes `select_` only, and the state follows when the machine works again. The regulators of the reference are started again, once, when IDLE is entered after another input was in use: by command 151 with 0, also when it came during an emergency. The radio callback uses the atomic calibration phase and admission flag. Cycle start owns the flag before reading its mutable preconditions. Wheel demand, settings, watchdog, geometry and IMU calls belong to the loop. Direct missions keep their original wheel and policy tickets when they delegate wheel leaves. T300 and T301 publish a new receive snapshot. An older queued entry is discarded, including after re-enable. Already posted stops are serviced. The Wi-Fi callback can cut the bridge when the short output gate is free. If a wheel output owns the gate, its bounded completion path services the pending stop. The loop clears demand and controller sums and inhibits automatic drive until a valid fresh motion command. A mission running at the radio cut cannot issue further motion. Slow radio maintenance runs only at certified rest with zero applied output. This radio behavior is separate from local T0 and T115 and from the latched UART MOTION emergency. Direct T0 releases servo torque outside the output gate. Queued top-level T0 delegates servo release to the loop. Radio reads and feedback settings run in the loop. Each callback uses its own notification JSON. The ESP-NOW receive callback runs in the Wi-Fi task (Espressif, ESP-IDF 5.4.2). Legacy non-wheel callbacks may still block in that task. FW-D-057 and FW-D-058: every stop that lowers the direction inputs raises one mark (`bj_bridge_pwm_stale`, written under the wheel ownership); the first wheel write after it, in the wheel command or in the drive pass, calls `bjSettleBridgePwm()`, which puts both PWM inputs to zero and waits three PWM periods before the wheel writers of the maker, which raise a direction input before they write the PWM, are called; when the PWM driver refuses, `bjLatchOnBridgeFault()` latches. It is the one wait of the loop (TIM-001). `bjDispatchUartCommand()` answers every keyed wheel command and, at most once per second, an unkeyed one that the latch refused. `bjDispatchUartLine()` gives a complete T167 of a line priority over every other byte of it, by the rule of the paragraph on the UART front door below (the `bjRecoverUartStop()` of FW-D-057 no longer exists). The gate on the drive pass is doubled on purpose (the latch, and the flag the cut clears): the host test tells both removed, not one. T167 and T168 are dropped in the radio receive function and at the head of the command handler; past that head the handler has no code for them. FW-D-056: T167 or boot latches MOTION emergency and holds the wheel outputs in the bridge stop state. The loop clears demand and both regulators and rejects older work. MOTION and CALIB use the existing emergency state, with no reference fallback output while inhibited. Direct UART T168 can release the machine emergency after 500 ms without encoder count changes and an applied cut. A separate valid keyed wheel command releases the output inhibit and invalidates earlier tickets. The key is one use. Physical stop remains available independently; FT-B23 measures the bridge and stalled-loop cases. Known and left: the rest of SAF-004 reads zero in the first window after a set-point is given, so a change of input asked in those 75 ms is taken; the 150 ms of the settled end cover it for the commands of the reference.

The UART front door checks each newline-delimited buffer within capacity
for a complete T167 before echo or ordinary dispatch. The line is whole when the
parser of the build accepts it and it is one object or array with
nothing but blanks beside it (`bj::uartLineIsOneValue`, by the length
of the buffer, with text in double and single quotes). A whole line is
a stop only when its own `T` is 167. Any other line is damaged: every
opening brace is offered to the parser with the bytes that follow it
(`bj::visitUartOpenings`), and an object with T 167 found there is a
stop (FW-D-061, FW-D-062). The recovery search dispatches no ordinary
command. The physical UART uses one fixed 4098-byte array for up to
4096 bytes before LF, including any CR, plus LF and a terminator. On
the first excess byte the loop publishes
`{"T":1024,"err":"uart_line_too_long","max":4096}` on the same UART and
enters discard mode until LF. The entire frame is excluded from
dispatch and recovery. The diagnostic changes neither demand, PWM,
latch nor one-use key and performs no watchdog update. LF clears the
discard state so the next standalone T167 follows the regular stop
path and replies with 1023 (FW-D-063 and FW-D-064, BJ-FIC-001 6.5). The
pinned core is ESP32 3.2.1. ArduinoJson 7.4.3 still parses candidate
objects. The 256 of `StaticJsonDocument<256>`, the document of a command
and of a candidate, is no limit of a line: in this version of the
library the class is kept for old code, the number is not used and the
memory of a document comes from the heap (`ArduinoJson/compatibility.hpp`
of 7.4.3; FT-H35 takes whole lines of 4096 bytes with it). How much heap
a long line takes on the board is of FT-B23. The previous host byte ratio is a workload observation;
FT-B23 measures timing and memory on the installed board. The
wheel owner checks pending stops after the PWM settle and before a
first write. A keyed start consumes its key only after that check
(FW-D-059, FW-D-060). FT-B23 still measures physical timing.

The rests (SPD-024, FW-D-046 and FW-D-049). HEADING uses blocks of 250 polls at rest. Each successful gyro FIFO decode refreshes the sample age. A gap beyond 100 ms invalidates the zero and discards a partial block. Both machines check for a loss of rest on each management pass, before the 20 ms work gate. A break discards the partial block and its timer. A break at or after 10 s of that phase ends the cycle with result 25. A valid block records its counter, exact mean and completion time. CALIB accepts a block completed by 16 s of continuous rest, including the boundary. It uses that mean for the leg and its uncertainty record even if the running estimate has advanced. The age and block checks apply at both endpoints. Three blocks fit when the actual HEADING period allows it. The recorded periods are in BJ-FST-001. FT-H30 uses a block stand-in for many cases; FT-H27 and FT-H32 use HEADING itself.

Conditions of the start, all of them (SPD-024): no cycle running and no stop waiting; the rover at rest; input 3 and the regulator driving the wheels; the hold on and the zero of the gyro valid; the machine HEADING in IDLE (not in the one pass in which it writes the flash, not in an error); point 0 to 5; length 1000 to 3000 mm; `dry` 0 or 1. A start that is refused writes nothing and answers with its reason.

Commands that wait. A command 163 or 164 is kept by the machine and carried out in its next step, one slot for each kind: a stop, a start, a reading. A stop is never replaced: it stays until it is carried out, a start that waited when it came is answered as refused (result 20), and a start that comes before it is carried out is refused (14). While the machine does not work (INIT, SETUP, EMERGENCY, ERROR, FAILURE) nothing is kept: a start is answered at once as refused (27), a reading and a stop are answered at once; the slots are emptied at INIT, through which the machine passes after every emergency and error. A start read in the same step of the machine as a command that ends a cycle, before it or after it, is refused (22): the mark that such a command leaves lasts until the next step of the machine in IDLE when no cycle runs, and ends the cycle when one runs (after a cycle that the mark ended it is still up in ABORT and in the first step of IDLE: a start read there is refused, never passed). Of two starts in one step the second is refused (14). The reader of the commands gives -2 for a field `cmd`, `i`, `mm` or `dry` that is there and is not a whole number of zero or more (`bj::wholeField`), which no limit accepts. So no start is ever carried out later than the next step of the machine after it was read (the machine runs at every pass of the loop, at most once per millisecond), and none over a stop of the same step. The mark is read and cleared at the head of the step in IDLE, before the start is looked at: one raised later, from another task, stays and ends the cycle in its first step. The commands of Blackjack are not carried out when they come by the radio of the reference: kind 1 retains the task of the radio, with an atomic admission check. Kind 2 is left for the loop. A private command raises the foreign mark without being executed (BJ-FHA-001, F19). The slot of command 160 of the machine HEADING is not emptied when that machine starts again after an emergency or an error: a command 160 read just before is carried out then.

Stops (SPD-025). A stop by command (20) and a command not of the cycle (the first row 22) are acted on at every pass of the machine. At every step of 20 ms, in every state of a cycle, one function looks at all the others, in this order, before anything else is done; only when none holds is the time-out of the base renewed, and then the work of the state is done. The result code of line 1020:

| Code | Stop | Where | Why it is there |
|---|---|---|---|
| 20 | command 163 with `cmd` 0, or with any `cmd` that is not 1 (missing and malformed included) | every state | the stop of the host; carried out at the next pass, not at the next step. A command 163 written wrong would otherwise be answered as refused and keep the cycle alive |
| 22 | any command of the reference but three readings (126, 130, 139) and four settings of the lines (131, 142, 143, 605) was read (`bj::cycleLets`) | every state | someone else took the wheels, or would hold the loop. One line at the head of the command handler of `uart_ctrl.h` asks `bjCycleTakes()`, which is `Calibrator::takes()`: during a cycle it raises the mark and the handler returns, so the command is not carried out at all; after a cycle that was cut (a mark of the end set where the set-points are put to zero) it goes on returning so until the end is settled (`settle()`, called by the loop only, in every pass: by the step of the machine, and by `bjLoop()` so that it runs also while the machine does not work; `takes()` settles nothing, because the handler is also called from the task of the radio, whose `millis()` can be 1 ms ahead of the `now` of the loop: with unsigned times that read as 49 days passed, sixth review; times are compared with `since()`, which gives zero for a time behind its stamp): the rover at rest with no output applied to either side (`applied` of the machine MOTION), without a break, for 150 ms, or 10 s after the cut. In the pass after the one that ended the cycle the machine is in ABORT, the output of the leg is still on the motors, and the wheels then roll out (fourth review). The rest alone is not asked because it reads the speed of the last window of 75 ms: zero in the first window of a leg and with the wheels blocked (fifth review, which found a cycle cut 2 to 80 ms into a leg let the next command through). While a cycle is active the command is taken also in the one pass between an error of the machine and its release. A start is refused while the end is not settled (result 10); line 1020 carries the state as `tk`. The rule is in the machine so that the host tests run it, FT-H30 with stand-ins and FT-H32 with the real machine MOTION; of the commands that end a cycle only 0 and 115 are let through, and their own hook lines (`bjMotionCommand()`) raise the mark. The stop does not depend on what the command asks, and no list of the commands that hold the loop has to be complete (the list of the round before missed 100, 110, 135 and others, and the command was carried out before the cycle ended: third review). The hook lines in the other cases stay: outside a cycle they mark a start read in the same step |
| 22 | the regulator no longer drives the wheels; a set-point is not the one the cycle gave | every state | the same, seen from the state of the base: the time-out of the base, which no command announces |
| 21 | no command 163 or 164 for 500 ms | every state | the host or its cable is gone: at 0.50 m/s the rover travels 0.25 m more before the stop is commanded, then rolls out |
| 26 | the input is no longer 3 | every state | another command changed the regulator |
| 24 | the hold switched off | every state | a leg without it teaches nothing |
| 28 | the set-point read back after it was given differs from it by more than 0.000001 m/s | legs | the reference scales its set-points by the speed rate of command 138: the leg would run at another speed than the point it teaches. The reference keeps set-points in single precision, hence the tolerance |
| 23 | a leg lasts more than twice its length over its speed plus 3 s | legs | a rover that advances too slowly |
| 29 | from 2 s into a leg, the travel of either side is below a quarter of the speed times the time | legs | wheels blocked or held, counts that do not come: found in 2 to 3 s, not at the time limit. Each side by itself: with one side blocked the mean of the two is half of what the speed asks, above the quarter, and the rover would turn on the blocked side for twice the time of the leg |
| 24 | from 0.04 m/s: the hold not in force 1 s after the start of the leg, or lost later | legs | a leg with no hold is not straight |
| 30 | from 0.04 m/s: the heading of the hold beyond 5 degrees | legs | the rover has left its line and the hold, limited to 10 percent, cannot bring it back |
| 31 | from 0.04 m/s: the steering correction at its limit for more than 0.3 m of the leg | legs | the same, seen before the heading has grown: the rover needs more than the hold may give |
| 25 | a loss of certified rest on any loop pass at or after 10 s into the phase | rests | the rover does not stop, or is being moved |

A stop puts both set-points to zero through the one function that writes them. The command of the reference that ends a cycle is not carried out; the next one, after the cycle, is. An emergency or an error of the machine puts both set-points to zero at once (the release of the machine), with result 27, said with line 1020 when the machine works again. Outside a cycle the time-out of the base is what it was.

What a leg measures (SPD-026; `bj::LegSums` and `bj::LegRecord` in `bj_logic.hpp`): counts of each side and travel from the start of the leg to rest; the roll-out, the part of that travel made after the set-points went to zero; the duration to that moment; after the first 0.3 m, the means of speed, output and supply (the points of the map); from the hold, the integral term at the end and its difference du from the value of the table before the leg, the root mean square of the heading, the side shift summed from heading and travel; from the two rests around the leg, the change of the zero of the gyro. The travel is taken at rest because the tape reads the rover at rest: taken at the stop it would be short by the roll-out. The travel that CALIB looks at is `MotionSampler::travelNow()`: the travel summed at the windows plus the counts that came after the last window, so that a leg is stopped within one step of 20 ms of its length (10 mm at 0.50 m/s) and not within one window of 75 ms (37 mm). The leg backward is stopped at the travel at which the leg forward was stopped, so that the rover rests near its start line and the cycles can be repeated from about the same place.

Who teaches the table in a cycle. In ordinary driving the machine HEADING teaches its table when a hold ends. During a cycle it teaches nothing by itself: it keeps what the hold found (`bj::HoldResult`), and the machine CALIB gives it to the table at the end of the rest that follows a completed leg, with the rule of the cycle (the integral term is taken whatever the size of the change; the conditions on the last 0.3 m and on the least change of SPD-019 are for the holds of ordinary driving, where a run may be disturbed: with them a table 2 percent away would never learn from legs of 1 m, as the model showed), and only when exactly one hold began and ended in the leg, in its direction, over at least 0.9 times its travel to the stop and at least 0.98 m: a leg in which the hold was lost and taken again is not the leg of the model. The travel of the hold is taken by CALIB on the travel of the leg, from the step in which it first sees the hold in force to the step in which the set-points go to zero (the hold ends there; counted to rest, as in the round before, a hold that began late was made long by the roll-out: third review). A hold comes in force some centimetres into a leg (the set-point must pass 0.04 m/s and the wheels follow): when that is within 0.05 m the leg forward is made longer by as much, so that a leg of 1000 mm has a hold of 1000 mm; the travel that HEADING sums from the windowed speeds is one window late and is not used for this. HEADING marks a hold that began in a leg (`of_cycle_`): such a hold never teaches by the rule of ordinary driving, also when the cycle is cut and the mark of the cycle is gone before the hold ends at rest (a test of the second review round found that it did). A leg that is cut, by any stop, never reaches that point and so teaches nothing, whatever ended it and whichever machine saw it first. In a dry run nothing is given to the table and no uncertainty value is stored. The record is not written to the flash during a cycle: its rests are for the zero of the gyro.

The uncertainty q of a leg, in parts per ten thousand of the speed: q = 1.5 x |du| + |change of the zero, rad/s| / (speed x 1.6 per metre), at most 250; every leg that teaches has one, and 255, none, is for a leg that did not teach. It measures how far the value has settled, not how true it is. First term: each leg of 1 m leaves 38 to 58 percent of the error for an answer of the rover from 3.2 down to 0.7 per metre (BJ-FST-001, chapter 19); the error left is then at most 1.40 times the change of the leg (1.47 for a hold of 0.98 m), and 1.5 covers it; below 0.98 m it does not, hence no uncertainty value there. Second term: a zero of the gyro that moved across the leg is a turn that was not there; the hold cancelled it with a correction that the rover does not need, of that size. What q does not see: a zero wrong by the same amount before and after the leg; an answer of the rover other than 1.6 per metre in the second term; anything of the travel and of the map. The side shift read by the owner in the confirmation runs (FT-B20) is the check from outside.

What the host does and what the base does: the base runs one cycle and answers; the host decides whether to repeat or to go on, asks the owner for the tape, sends travel and map. The steps, with an example, are in BJ-FIC-001, chapter 6.4.

The side balance (SPD-028, SPD-030; `bj::legBalance`, `bj::legRefused`, `bj::learnLegBalance` in `bj_logic.hpp`; BJ-FST-001, 25.10). At the end of the rest that follows each leg the machine CALIB keeps, from the result of the one hold that covered the leg, what that hold saw of the turn of the rover: the heading as the gyro alone gave it, taken with the mean of the zero of the rest before and of the rest after the leg, the travel of each side and the time. When the cycle is completed, each leg that has it gives the balance of its own direction (`sendBalance`): the one with which the turn of the leg by the counts is its turn by the gyro (`legBalance`). Until WV 0.96 BJ 0.9.6 the two legs were solved together for one balance and for the error of the zero of the gyro; the floor showed that the two directions have different balances (-1.8 and -2.3 percent, BJ-FST-001, 25.9), and with two balances the two legs no longer give the error of the zero, which is now left in the balance: at 0.30 m/s and above it is small against the spread of a leg. What refuses a leg is one function (`legRefused`), with the order of the reasons when more than one holds: a slip counted by the fused heading in the leg, a value beyond 5 percent, a dry run, a point below 0.30 m/s (in whose legs the encoders are used, and whose 20 s let the zero of the gyro weigh too much). `learnLegBalance` then takes the leg into the balance of its direction for the terrain of the cycle: the mean of the legs, each with one weight, 8 at most behind it, after which a leg moves it by an eighth. A leg more than 1.80 percent from a stored balance of four legs or more is far: it is held back, and the machine CALIB remembers its value for the direction (a member of the machine, not in the record); a second far leg in a row within 1.80 percent of the remembered one replaces the stored balance with the mean of the two, as two legs, so that a balance that has truly moved is found again with no command, and one leg gone wrong changes nothing: a leg that is not far forgets the remembered one; the uncertainty is 0.60 percent over the root of the legs, the 0.60 being the spread of one leg measured on the floor. The fused heading uses a balance from four legs. The distance of 1.80 percent is taken in parts per hundred thousand, the units of line 1025. A leg stored makes the calibration a changed one by itself (`touch`). Line 1025 says what each leg found and what is stored for each direction, after the line 1021 of the leg backward and before the line 1020 of the end. A cycle that is cut reaches none of this. A leg in which the encoders were dropped teaches nothing to its table (`sendLeg`).

The ramp at the start (SPD-024; FW-D-077). A leg at 0.20 m/s or more begins with the set-points at 0.04 m/s and gives them again at every step of 20 ms, at the speed of the point times the time since the start of the leg over 1 s (`riseSetpoint` of `bj_logic.hpp`), until that time is 1 s. The machine CALIB gives the machine HEADING the speed of the leg when the leg begins; a hold that begins in such a leg takes that speed as its own (its gains, the start of its table, the choice of the encoders, what its end learns) and goes on through every set-point of the same sign that is smaller in size.

The ramp at the end (SPD-024; FW-D-074, FW-D-075). In a leg of a point at 0.20 m/s or more the machine CALIB does not put the set-points to zero in one step. In its step of 20 ms (`leg`), when the travel left to the place of the stop is half the speed of the point times 1 s, it begins to give the two set-points again at every step, at `brakeSetpoint` of `bj_logic.hpp`: the square root of twice the travel left to the place of the stop times the speed of the leg over 1 s (the deceleration that takes the leg from its speed to zero in 1 s), not above the speed of the point and not below 0.04 m/s; when the place of the stop is reached it changes to the rest, which gives zero as before. The set-point follows where the rover is and not the time (FW-D-078), so a rover that runs behind its set-points comes to the place of the stop at 0.04 m/s all the same. The travel at which the leg was stopped is the one at that zero, and the leg backward aims its stop at the one of the leg forward, so the two ramps mirror each other. The set-point the machine compares with the one read back (a foreign set-point ends the cycle) is the one of the last step. The hold of the leg goes on through the ramp (3.4.5), so the rule of one hold from the start of the leg to the zero of its set-points is as before. Every stop of SPD-025 goes to ABORT at once, with no ramp.

Where each thing is: terrains, calibration, record, uncertainty, side balance, sums of a leg, texts of the lines 1020 to 1022 and 1025 and of screen 4, `bj_logic.hpp`; the machine, `bj_calibrator.hpp`; states and transitions, `bj_states.hpp`; commands 162 to 166 and the function that drives, `bj_blackjack.hpp`; the line that tells the machine of a command of the reference, `uart_ctrl.h`; icons of the terrains, `spec/display/icon_terrain_*.txt` and `bj_icons.hpp`. Host tests FT-H28 to FT-H33, FT-H37, FT-H39, FT-H42 and FT-H43; bench procedures FT-B22, FT-B24 and FT-B27.

Measured on the board: the stand cases on the serial port and three cycles on the hard floor at 0.05 m/s with the candidate 44e1985, on 2026-12-11 (test report of 2026-12-10, chapters 29 to 31; BJ-FST-001, chapter 23). Later floor evidence for fused heading, directional side balances and ramped motion is recorded in BJ-FST-001 chapters 25 and 26, with build-specific results. Those trials supplement the earlier stand and simulation checks; they do not complete every step of FT-B24 or FT-B27.

The input at power-on stays 0 (SPD-004) until the input with the map is verified on the floor with the procedure of 3.4.2; the change is a decision of the owner.

### 3.5 State of the battery (machine BATTERY)

#### 3.5.1 What can be measured

The supply monitor of the driver board reads the current the board takes, not the current that goes into the battery. Measured on 2026-12-09 with the charger connected and the rover at rest: the supply current stayed at 80 to 89 mA, as with no charger, while the supply voltage grew. A charge is therefore seen only in the supply voltage, and the energy charged cannot be counted. The supply monitor reads the voltage in steps of 4 mV.

The machine is the one the owner set, state by state, on 2026-12-10 (FW-D-033, FW-D-034). It is in `bj_battery.hpp`; its states and transitions are declared in `bj_states.hpp`.

#### 3.5.2 States

![The machine BATTERY: four states and their transitions](battery_machine.svg)

| State | Number | Meaning | Sums of charge and energy (line 1010) | Charge left | Bolt on the display |
|---|---|---|---|---|---|
| COOLDOWN | 40 | the wheels have stopped; the voltage recovers from the load | grow | kept | no |
| IDLE | 20 | at rest; the machine looks for a charger | grow | updated at every sample | no |
| DISCHARGE | 30 | the wheels move; no charge is possible | grow | kept | no |
| CHARGE | 50 | the battery is on its charger | held | kept | yes |

At power-on the machine goes through INIT and SETUP, as every machine of the sketch, and enters COOLDOWN.

#### 3.5.3 Transitions, all of them

"Motion" is: a set-point is not zero, or the windowed speed of a side is not zero (the same question that guards a change of the input of the regulator, SAF-004). "At rest" is the contrary.

| From | To | When | What is done at the change |
|---|---|---|---|
| power-on | COOLDOWN | at the end of the set-up of the machine | nothing |
| COOLDOWN | DISCHARGE | motion | nothing |
| COOLDOWN | IDLE | 15 s spent in COOLDOWN at rest, and ten readings of the supply monitor held | the sample of that moment becomes the reference and the first of the window; the charge left is computed from it; the count of the samples starts from zero |
| IDLE | DISCHARGE | motion | nothing |
| IDLE | CHARGE | a sample is 8 mV or more above the reference (looked at every sample) | the sample of that moment becomes the first of the window of CHARGE; the count starts from zero |
| IDLE | CHARGE | ten samples taken, and the last is not below the first of the ten, not even by 1 mV | the same |
| IDLE | IDLE | ten samples taken, and the last is below the first | no change of state: the last sample becomes the first of ten more; the reference stays |
| CHARGE | DISCHARGE | motion | nothing |
| CHARGE | IDLE | a sample is 15 mV or more below the first of its window (looked at every sample) | as on every entry to IDLE: reference, first of the window, charge left |
| CHARGE | CHARGE | ten samples taken with no such fall | no change of state: the last sample becomes the first of ten more |
| DISCHARGE | COOLDOWN | at rest | the 15 s start |

Every other change is not in the table of `bj_states.hpp`, and the base class refuses it.

#### 3.5.4 Samples and numbers

A sample is the median of the last ten readings of the supply monitor (one reading every 75 ms): a peak of current moves one reading or two, not the median. The median moves in steps of 2 mV.

In IDLE the reference follows the lowest sample taken since the entry, so that a battery that falls and then grows is seen from its lowest point.

| Constant of `bj_logic.hpp` | Value | Meaning | Who set it |
|---|---|---|---|
| `BATTERY_COOLDOWN_MS` | 15000 | time at rest before IDLE | owner |
| `BATTERY_IDLE_SAMPLE_MS` | 5000 | time between two samples in IDLE | owner |
| `BATTERY_CHARGE_SAMPLE_MS` | 15000 | time between two samples in CHARGE | owner |
| `BATTERY_WINDOW` | 10 | samples in a window, in IDLE and in CHARGE | owner |
| `BATTERY_READINGS` | 10 | readings of the supply monitor in one sample | design input (ten values), implementation (the last ten readings) |
| `BATTERY_RISE_MV` | 8 | growth over the reference that leads to CHARGE | owner said 15; 8 proposed during implementation from the measures (his charger moves the voltage by 1.6 to 12 mV per minute) and accepted by him |
| `BATTERY_FALL_MV` | 15 | fall from the first sample of the window that ends CHARGE | owner |

The three rules are three functions of `bj_logic.hpp`, each with its host test: `chargerSeen` (growth), `heldByCharger` (not fallen over a window), `chargerGone` (fall). In CHARGE the fall is looked at every sample and not only at the tenth, so that the end of a charge is seen within 15 s.

Not kept, and why: WV 0.96 BJ 0.8.0 used windows of 30 s compared 60 s apart and did not see the charger in 285 s. WV 0.96 BJ 0.9.0 carried a limit of 12.5 V, put during implementation, under which a voltage that did not fall was not taken as a charge; with it the charger was not seen in 150 s at 12.30 V. Both were against what the owner had asked, and the second was taken away on his word.

#### 3.5.5 Charge left

The charge left (PWR-015) is a whole percentage taken from the samples of IDLE alone, by proportion between the points of a general scale of the voltage of three lithium-ion cells in series:

| Supply voltage, mV | 9000 | 10500 | 11100 | 11400 | 11700 | 12000 | 12300 | 12600 |
|---|---|---|---|---|---|---|---|---|
| Charge left, percent | 0 | 10 | 50 | 60 | 70 | 80 | 90 | 100 |

It is not the curve of one model of cell: the cells of the pack may change (word of the owner). Under load and on the charger the voltage says nothing of the charge left, so in COOLDOWN, DISCHARGE and CHARGE the last value is kept. Before the first sample of IDLE it is not known: -1 in line 1012, "--" on the display.

#### 3.5.6 What the machine drives

- The sums: the machine POWER asks the machine BATTERY at every reading; in CHARGE the reading is taken and the sums of charge and energy are left as they are (`EnergyMeter::add` with its last argument).
- The display: screen 1 shows the charge left ("BAT  87%"); screens 1 and 2 show the bolt in CHARGE. The bolt is 12 by 18 pixels at columns 116 to 127, from row 15; its drawing is `spec/display/bolt.txt`, approved by the owner on the display on 2026-12-10.
- Line 1012 (answer to command 153): `chg` 1 in CHARGE; `bat` the number of the state; `rest` the last sample taken in IDLE or in CHARGE; `pct` the charge left.

The machine never touches a set-point, the time-out or the input of the regulator.

#### 3.5.7 Measured on the rover (2026-12-10, WV 0.96 BJ 0.9.1, rover at rest)

| What | Seen | Record |
|---|---|---|
| Start with the charger connected | COOLDOWN at the first line; IDLE 15 s later at 12325 mV, 91 percent; CHARGE 65 s after the first line, at the end of the first window, the voltage not fallen; the energy steady at 18.28 mWh for the 65 s left | `evidence/acq-a61e10fc79` |
| Start with no charger, just after it was taken away | IDLE 15 s after the first line at 12233 mV, 88 percent; the voltage fell to 12221 mV in 60 s: IDLE kept, the energy growing | `evidence/acq-8ddc25f9f2` |
| Charger connected while in IDLE | CHARGE at the next sample, within 5 s: 12221 to 12317 mV; the energy steady at 22.63 mWh for the 75 s of the charge | the same |
| Charger taken away while in CHARGE | IDLE at the next sample, within 15 s: 12329 to 12237 mV; the energy growing again; the owner: the bolt went away at once | the same |
| Charger connected again | CHARGE within 5 s: 12229 to 12317 mV; the energy steady at 29.70 mWh | the same |
| The display | the percentage on screen 1, the bolt and its place, the two lines at the lower edge of the icon: approved by the owner by eye ("fulmine perfetto, posizione perfetta, righe allineate") | his word of R007 |

NOT MEASURED: a long rest with no charger and far from a charge (whether the voltage falls by one step of the supply monitor in every window of 50 s, or the machine takes the battery as held by a charger); the states in motion. Both are seen in the runs on the floor.

Known limits: the machine starts again from COOLDOWN at every start of the base, and with this serial adapter opening the port restarts the base; a charge is not seen while the rover moves; the growth and the fall are steps of the voltage, so a charger that is connected or taken away while the base is off is seen only from the next window.

Host tests: FT-H23 (sample, the three rules, the sums held, the scale, the text of the percentage, the bolt) and FT-H24 (the machine, with stand-ins of the supply monitor). Bench procedure FT-B19.

## 4. View of the initialisation

### 4.1 Phases

The initialisation is `setup()` of the sketch. It is cut in 13 phases, in the order in which Waveshare does the work. A phase starts with a call of `bjStartPhase(n)` and ends with a call of `bjStartOutcome(...)` (for the arm check, `bjStartArmResult(...)`).

| n | Name | Work of the reference in the phase | Outcome |
|---|---|---|---|
| 1 | IMU | the sensor is started and tried again every 500 ms until it answers; the motion processor is configured | ERR while the sensor does not answer; then OK when every step of the configuration answered, FAIL otherwise |
| 2 | SUPPLY | supply monitor started and read once; main and module type set | DONE |
| 3 | FILES | file system mounted | OK when mounted, FAIL otherwise |
| 4 | MOTOR PINS | pins of the motors and of the 12 V switch | DONE |
| 5 | SERVO PWR | wait of 500 ms for the supply of the servos | DONE |
| 6 | SERVO BUS | serial bus of the servos | DONE |
| 7 | ARM CHECK | check of the arm servos, then the moves of the arm of the reference | OK every servo answered; OFF check failed and module type 0; FAIL check failed with another module type |
| 8 | WIFI | Wi-Fi | DONE |
| 9 | WEB | web server | DONE |
| 10 | ESP-NOW | ESP-NOW | DONE |
| 11 | IMU CAL | calibration of the IMU of the reference | DONE |
| 12 | ENCODERS | address of the board, encoders, regulators | DONE |
| 13 | SETTINGS | the mission "boot" is created and played | DONE |

### 4.2 Standard of the outcomes

Every phase ends with exactly one outcome word. The word says what the firmware knows, not more.

| Word | Meaning | The initialisation |
|---|---|---|
| OK | the phase checked its result and the result is good | goes on after 1 s |
| DONE | the phase has no result to check: its work was run | goes on after 1 s |
| OFF | what the phase checks is not fitted on this rover | goes on after 1 s |
| FAIL | the phase checked its result and the result is bad | goes on after 1 s; the function that failed is missing until the next start |
| ERR | the phase cannot end and is being tried again | does not go on; see 4.3 |

A phase whose function returns nothing ends with DONE, never with OK. When a function of the reference is given a result that can be checked, its phase changes from DONE to OK or FAIL: in `setup()`, in the table of 4.1 and in BJ-FRS-DSP-011.

The outcome is shown as the name of the phase, a colon and the word ("ARM" for phase 7). It stays 1 s (`START_OUTCOME_HOLD_MS`), so that it can be read. The serial lines of the reference for the same event are not changed: the display adds to them.

### 4.3 Standard of a phase that cannot end (blocking fault)

A blocking fault is a condition in which the initialisation waits and tries again without a limit. In WV 0.96 BJ 0.9.6 there is one: the IMU does not answer (phase 1). The standard holds for any that is added.

1. Inside the loop that tries again, at every failed try, the code calls `bjStartOutcome(bj::START_ERR)`.
2. The start screen then shows the name of the phase, a colon and ERR, as in "IMU: ERR". There is no hold of 1 s: the call returns at once and the try goes on.
3. The time of the phase is not stopped: it shows for how long the fault has lasted. The segment of the phase in the bar blinks.
4. The serial lines of the reference for the fault are still printed at every try.
5. When the phase at last ends, the code calls `bjStartOutcome` with OK, DONE, OFF or FAIL as for any phase; the time stops there.
6. The next phase is never started while the outcome is ERR.

No blocking fault is added without this display. A fault that stops the initialisation with nothing on the display is a defect.

### 4.4 Start screen

The display has 128 by 32 pixels: four text rows of 8 pixels.

| Rows | Content |
|---|---|
| 0 to 15 | Progress bar: a ruler on row 1 with 14 ticks down to row 3; 13 slanted segments on rows 6 to 13, one every 10 pixels, 6 pixels wide. Whole: phase ended. Outline with one row moving inside: phase in progress. Outline that blinks: the phase in progress while it shows FAIL or ERR. Two short marks: phase to come |
| 16 to 23 | Number and name of the phase, "7/13 ARM CHECK" |
| 24 to 31 | Outcome at the left, "ARM: OFF", empty while the phase is in progress. Time of the phase at the right, "12s", whole seconds, at most 999 |

The texts and the geometry are computed in `bj_logic.hpp` (`startHeadline`, `startDetail`, `startPhaseSeconds`, `startSegmentState`, `startSegmentRowLeft`); `DisplayTurn::drawStartScreen` only draws them. The longest outcome has 16 characters and the longest time 4: with one space they fill the 21 characters of a row.

### 4.5 Task of the start screen and lock

`setup()` waits inside the functions of the reference, so it cannot redraw the display while a phase runs. The start screen is therefore redrawn by a task of its own.

| Item | Value |
|---|---|
| Created | at the first call of `bjStartPhase`, pinned to the core of the sketch, priority 1, stack of 4096 bytes |
| Period | 200 ms (`START_REDRAW_MS`): draws the start screen from the state of the phase and sends the whole picture (512 bytes) |
| State shared with `setup()` | number of the phase, outcome, time of the start of the phase, time of the outcome |
| Lock | one mutex. The task takes it for one redraw. `bjStartPhase`, `bjStartOutcome` and `bjStartDone` take it to change the state and to redraw at once |
| I2C bus | shared with the sensors that `setup()` reads. The bus library of the core takes its own lock for every transfer (read in `Wire.cpp` of core 3.2.1, with the locks of the framework enabled), so a transfer of the display and one of a sensor do not mix |
| End | `bjStartDone` clears one flag, waits until the task has ended (at most 1 s), then draws and sends the wordmark. After that no task of ours exists: the loop is the only one that draws (BJ-FRS-DSP-006) |
| Bus clock | the display library sets the bus to 100 kHz after each of its calls. `DisplayTurn::sendWhole` sends the whole picture and sets the bus to 400 kHz again, so the sensors that `setup()` starts between two redraws work at the speed of the reference (BJ-FRS-DSP-017). In the loop the same is done by the turn of the bus |
| Start of the display | `bjDisplayReady`, called by `setup()` before the display library is started: it waits 100 ms (`START_DISPLAY_WAIT_MS`; at 13 ms the first transfer was not acknowledged), then `DisplayTurn::waitForDisplay` asks the display for its acknowledge with an empty transfer, at most 16 times 10 ms apart, and one text line says the tries, the time and whether it answered (BJ-FRS-DSP-016). A fixed wait alone was not enough: with 100 ms the first transfer was refused in 2 starts of 17 of WV 0.96 BJ 0.4.2, and in none of 60 restarts made one after the other (FW-OI-032); the cause is not known, so the firmware asks and reports in place of waiting longer |

The task is the only code of the additions that runs beside the sketch. It must not be used for anything else, and nothing of the loop may be moved into it.

### 4.6 Time

The 13 outcomes add 13 s to the initialisation of upstream. During the initialisation no command is read and no line 1001 is sent, as in upstream; BJ-FIC-001 chapter 6.4 says so to the host.

### 4.7 How to add or change a phase

1. Requirement first: BJ-FRS-DSP-009 (names and order) and BJ-FRS-DSP-011 (which phases check their result).
2. `START_PHASES` and the table of names in `bj_logic.hpp`; the host test FT-H18 names every phase and must be changed with it.
3. In `setup()`: `bjStartPhase(n)` before the work, one outcome after it, each marked "BJ:".
4. The table of 4.1 of this document.
5. The pitch of the segments (10 pixels) fits 13 phases in 128 pixels; another number of phases needs a new geometry in `startSegmentRowLeft` and in this chapter.

### 4.8 Faults seen at the first flash, and what keeps each from coming back

WV 0.96 BJ 0.2.1 was flashed on 2026-12-09. It started and drew the start screen, with these faults. Each has a correction and a test that fails if it comes back.

| Fault seen | Cause | Correction in WV 0.96 BJ 0.2.2 | Test |
|---|---|---|---|
| Four error lines of the I2C driver 13 ms after the start | the first transfer to the display, started at the top of `setup()`, was not acknowledged; upstream starts the display 1.3 s later | wait of 100 ms before the display is started | FT-H19 (the value), FT-B17 (no such line in the record of a start) |
| The phase of the IMU lasted 4.0 s against 1.3 s of upstream | the display library leaves the bus at 100 kHz after each redraw of the start screen, and the motion processor was loaded at that speed | `sendWhole` sets 400 kHz again | FT-H19, FT-B17 (time between two lines of the start) |
| One error line about a pull resistor after the start | the capture asked for a pull-down on GPIO 35, which has none | asked only where the pin has one | FT-H19, FT-B17 |
| Command 126 answered with zeros | in upstream the computation of the orientation is commented out | computed again by `orientationFromDmp`, called from `loop()` | FT-H19, FT-B17 |
| The added code waited, against BJ-FRS-TIM-001 as it was written | the requirement meant the loop and said every code | the requirement names the waits of the initialisation; each such line carries the mark `start only` | FT-H13, now run by the test script |

Not corrected, because it is the code of upstream and the reference does the same: four error lines of the encoder library about pull resistors on GPIO 34 and 35 at the start. FT-B17 allows exactly those four.

## 5. Checks

| What | How |
|---|---|
| Texts, outcomes, time, states of the segments | host test FT-H18 |
| Picture of the start screen | host test FT-H18 with the stand-in of the display |
| Lock and end of the task; ERR inside the loop of the IMU | inspection (BJ-FTP-001 chapter 7, DSP-014 and DSP-015) |
| Orientation, pull resistors, bus clock, wait before the display | host test FT-H19 |
| Decoder of the capture with spikes, trembling and lost events | host test FT-H20 |
| Diagnostic machine: commands, store, dump, keepalive | host test FT-H21 |
| Events of the capture on the base, captured count against count | bench procedure FT-B18 |
| Record of a start with no fault of 4.8 | bench procedure FT-B17, by a tool, after every flash |
| Start screen on the board, outcomes readable, time advancing, nothing left after the wordmark | bench procedure FT-B13 |

The task and the shared bus ran on the board for the first time on 2026-12-09 (WV 0.96 BJ 0.2.1): the start screen was filmed by the owner, the board did not restart, the sensors answered.

## 6. Not written yet

The views of the loop (one manager, one call per pass), of the regulator input and of the supply monitor. Their requirements are in BJ-FRS-001 and their code is commented; this document will take them in a later revision.
