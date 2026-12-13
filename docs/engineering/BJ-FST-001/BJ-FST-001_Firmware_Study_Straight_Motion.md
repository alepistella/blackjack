# BJ-FST-001 Firmware Study: Straight Motion of the Base

| Field | Value |
|---|---|
| Document | BJ-FST-001 |
| Title | Blackjack Rover - Study of the straight motion of the base: speed regulation, travel, drift and heading hold |
| Revision | 0.29.0 |
| Date | 2026-12-12 |
| Status | Public engineering edition |
| Prepared by | Alessandro Pistella |
| Reference standard | none; structure of the studies of the project (BJ-STU series): question, method, sources, data, derivation, result, limits |
| Checked against | own plan (chapters 2, 5 and 8): see chapter 16 for what of it is done |

## Public edition

Technical source revision 0.29.0. Public edition 1, 2026-12-13. Author: Alessandro Pistella.

The firmware source accompanying this edition is WV 0.96 BJ 0.9.9. The study preserves the progression from earlier trials to the later floor evidence; each result belongs to the build and conditions named with it. Acquisition names and clock references use public record identifiers. Times on plotted axes are elapsed times.

## 1. Purpose and why now

The base must go straight, at the speed asked, for the distance its counts say, on any floor, and it must be able to show that it does. The early trials made the need for a structured investigation clear: first the study says what is to be found, from which sources and with which formulas; then the code is written to the specification; then tests, a report, and the runs.

The study establishes a stable motion baseline for later datasets: the input of the regulator, its gains and the corrections must be frozen before those data are taken, otherwise they describe a rover that later changes.

Who reads it: the owner; whoever tunes the base again on another floor, with other wheels or another load; the software developers, who use the travel and the heading of the base.

## 2. Questions the study answers

| # | Question | Why it matters |
|---|---|---|
| Q1 | Why does the base move in jerks below 0.10 m/s with the reference firmware, and what removes it? | A rover that cannot go slowly cannot dock or map |
| Q2 | What output does each speed need, per side, and how does it change with the supply voltage? | The start of every motion, and the same behaviour at every charge of the battery |
| Q3 | How much does the rover travel per count, and does it change with the speed? | Every distance and speed of the odometry |
| Q4 | Why does the rover drift to one side with equal counts, and how large is the drift? | A path that bends by 40 mm per metre cannot be planned |
| Q5 | How much does a difference between the sides turn this rover on this floor? | The size of any correction; it was deduced wrong twice |
| Q6 | Can the rate gyro of the base measure the drift, and how well: scale, zero, noise, drift of the zero? | The owner's proposal: the base corrects itself and finds the correction of each side |
| Q7 | Which control law keeps the heading, with which gains, and how is its result stored per speed? | The function to be built (heading hold with a table that learns) |
| Q8 | How is "it moves well" measured, with which numbers and limits? | A verdict that does not depend on who looks |

## 3. What is known today, and how sure it is

Measured, with records in the folder `evidence` of the firmware work (session records of 2026-12-09 and 2026-12-10; tables `F5_adaptation_runs_2026-12-10.csv` and `F5_adaptation_table_2026-12-10.csv`):

1. Jerks (Q1). With the reference the output needed at 0.02 and 0.05 m/s is 13 and 21; the reference applies nothing below 23. With the map and no dead zone (input 3) the motion is smooth from 0.05 m/s; at 0.02 m/s it is still uneven. Sure: seen in the applied output of six runs and by the owner.
2. Output (Q2). Left 11.5 + 201.3 x speed, right 12.7 + 203.3 x speed, at 11.32 V while moving. One point at 12.06 V agrees with a scaling by the voltage (29.8 measured, 29.7 computed). Sure for the line; the voltage law rests on two voltages.
3. Travel (Q3). Tape over counts 0.968 to 0.981 in the 11 runs that were not in jerks; scale of the seven smooth runs 0.9765 (standard deviation 0.0027; the value first given, 0.9762 with 0.0036, was a fit through the origin on a slightly different set). The run of R016 with a trim gave 0.984: the travel per count moves by about 1 percent with what the sides are asked. Not explained yet.
4. Drift (Q4). To the right in every run with equal counts: curvature 0.030 to 0.040 per metre (radius about 30 m), by two measures that do not share an error, the side shift read by the owner and the rate gyro.
5. Answer to a difference (Q5). Deduced on 2026-12-10 at R013 from differences that were not commanded: 0.585 per metre. WRONG. One run with a commanded difference (R016) gave 2.1 to 3.4 per metre of difference achieved once the spread of the drift is counted (2.4 to 3.0 with its mean), an effective track of 0.29 to 0.48 m against the geometric 0.172 m, and 1.2 to 2.0 per metre of difference commanded: the two sides do not reach their set-points when these differ (asked 6.5 percent, achieved 3.8), as if each side were dragged by the other through the floor. One run only.
6. Gyro (Q6). Its change of heading agrees with the side shifts on the mean of the runs. Its zero moved by about 1 count (0.06 degrees per second) between the rest before and after a run. Its scale was taken as 16.4 counts per degree per second because that value makes it agree with the side shifts; it has NOT been read in the source of the library nor checked against a known angle.

Early trial interpretations revised by this study: a correction of 0.76 percent proposed from "the typical value" with no measure; then tables of 4.5 to 7.4 percent from point 5, which turned the rover to the left by 50 mm in 1.27 m; voltages at rest given as voltages of the runs; code written before its tests.

## 4. Models and formulas the study will derive

Each formula will be derived in the study from its source, with its assumptions, and checked on the data before it is used in the firmware.

| # | Formula | Source it is taken from | Used for |
|---|---|---|---|
| M1 | Travel of a side = counts x pi x wheel diameter / counts per turn; speed on a fixed window = travel in the window / length of the window; its step is one count per window | source of Waveshare (SRC-59, `movtion_module.h`); S1 | Q1, Q3 |
| M2 | Systematic errors of odometry: scale of the mean travel (true diameter over nominal) and ratio between the two sides; they add up with the distance | S1 | Q3, Q4 |
| M3 | Skid-steer kinematics with instantaneous centres of rotation: turn rate = (speed right - speed left) / (track x ICR coefficient), coefficient 1 with no lateral slip and larger with it, dependent on the terrain | S2, S3, S4, S5 | Q4, Q5 |
| M4 | Path of a constant curvature: heading = curvature x travel; side shift = curvature x travel squared / 2; with an initial aim error the side shift gains aim x travel, the heading by gyro does not | geometry, derived in the study | Q4, Q6 |
| M5 | Motor at steady speed: mean voltage = duty x supply = resistance x current + back-EMF constant x speed; so the duty for a speed is an offset (friction) plus a slope times the speed, both inversely proportional to the supply | S9 for the bridge; textbook model of the DC motor, to be cited from a source read | Q2 |
| M6 | Dead zone before a regulator with integral action: limit cycle between zero and the threshold when the output needed is below the threshold | S10, chapter to be found and read | Q1 |
| M7 | Heading from a rate gyro: heading = sum of (rate - zero) x time step; error = zero error x time + random walk from the noise density | S6, S7 | Q6 |
| M8 | Heading hold in the distance domain: curvature = answer x correction - drift; correction = integral term - Kp x heading; integral term changes by -Ki x heading x travel step; closed loop of second order, natural length and damping from answer, Kp and Ki; the integral term at regime equals drift / answer | S10; derived in the study from M3 and M4 | Q7 |
| M9 | Feed-forward plus feedback: the feed-forward gives the output of M5, the regulator only the difference | S10 | Q2 |
| M10 | Forward travel per count from one tape reading: new k_f = k_f x L / D_f, L the travel by tape, D_f the travel the base summed with k_f | M1, M2; chapter 18 | Q9 |
| M11 | Backward travel per count from the distance r left to the start line: new k_b = k_b x (L - r) / D_b; with both legs run on one scale, r = L x (1 - k_b true / k_f true) | M2, S1; chapter 18 | Q9, Q10 |
| M12 | Share of the error of the table left after one leg with the hold, rho, a function of the length of the leg and of the answer; error left = rho / (1 - rho) x change of the leg | M8; computed in chapter 19 | Q10 |
| M13 | Uncertainty of a learned point: q = 1.5 x size of the change + size of the change of the zero / (speed x answer) | M7, M8, M12; chapter 19 | Q10 |
| M14 | Cycles to convergence: the error after n legs is rho to the n times the error at the start | M12; chapter 19 | Q10 |
| M15 | Uncertainty of a scale from the tape: sqrt(s^2 + one count^2) / L forward, sqrt(2 s^2 + one count^2) / L backward | propagation of independent errors (S1 for the method both ways); chapter 19 | Q9 |

## 5. Method, question by question

| # | Data | Analysis | Accepted when |
|---|---|---|---|
| Q1 | Records of 2026-12-09 with the output (six runs, input 1) and of 2026-12-10 (input 3) | Share of lines with output zero, falls of the windowed speed below half the set-point, delay of the first count; M6 against the limit cycle seen | The model gives the period of the jerks within a factor of two; with input 3 no fall from 0.05 m/s |
| Q2 | Same records; two supply voltages; one more run at a third voltage when the battery allows | Least squares per side; M5 against the two voltages | Output predicted within 1.5 of the mean applied output at every speed from 0.05 m/s |
| Q3 | Tape by the owner in every run | Ratio per run, per speed; whether it moves with the trim (the 0.984 of R016) | One scale with its uncertainty, or a table against the speed if the data ask for it; the residual stated |
| Q4 | Side shift at the front and rear wheel by the owner; gyro of line 1001 | M4 on both; the difference between the two is the aim at the start | The two measures agree within their uncertainty on the mean and run by run once the aim is solved |
| Q5 | New runs with a commanded difference: three values (for example 0, 2 and 4 percent) at 0.10 m/s and at 0.30 m/s | Curvature against difference commanded and against difference achieved; straight line; M3 gives the ICR coefficient | A line through at least three points per speed; the old deduction and its error shown beside it |
| Q6 | Source of the IMU library (full scale set by the initialisation); datasheet S6; a turn of 90 degrees by hand against a line of the floor, three times each way; the base at rest for 10 minutes | Scale = counts summed / 90 degrees; zero and its drift over time; noise against the datasheet | Scale within 2 percent of the datasheet value for the full scale read in the source; drift of the zero stated in degrees per second per minute |
| Q7 | M8 with the numbers of Q5 and Q6; then runs with the hold | Gains chosen from the model for a natural length below 1 m and damping above 0.6 at every answer between half and twice the measured one; simulation; then measure | In the runs: heading within 1 degree from the first 0.3 m on; correction at regime equal, within 20 percent, to drift / answer |
| Q8 | The six runs of bench procedure FT-B20 with the final firmware, twice | Index of the motion: travel error, curvature, falls, delay of the start, correction at regime | Limits proposed in the study and confirmed by the owner |

Rules of the method: a number enters the firmware only when it comes from a measure in which the thing was commanded or controlled, never from what happened by itself inside another run (the error of Q5); every deduction is written with its uncertainty before the run that tests it; every run is in the state file with what the owner read and what the record says.

## 6. Sources

Read means read in this work; abstract means that only the abstract or an extract was read so far and the full text is to be read before the formula is used.

| Id | Source | What is taken from it | Status |
|---|---|---|---|
| S1 | J. Borenstein, L. Feng, "Measurement and correction of systematic odometry errors in mobile robots", IEEE Transactions on Robotics and Automation, vol. 12, 1996 | Conversion factor and travel of a wheel (equations 2.1, 2.2); the three systematic errors: ratio of the diameters Ed (2.3), effective wheelbase Eb (2.4), scaling error Es; a straight run with unequal diameters is an arc, Ed = (R + b/2) / (R - b/2) (4.22); correction factors per wheel (4.31, 4.32) | read (full text, 26 pages). The heading equation is not in it: it refers to other works |
| S2 | A. Mandow, J. L. Martinez, J. Morales, J. L. Blanco, A. Garcia-Cerezo, J. Gonzalez, "Experimental kinematics for wheeled skid-steer mobile robots", IEEE/RSJ IROS 2007, pages 1222 to 1227 | Kinematics from the centres of rotation of the two sides (equations 2 to 8); steering efficiency = track / distance between the centres, 1 with no slip (9); a quick identification from a turn (11, 12); Pioneer P3-AT: centres at 0.26 to 0.31 m from the middle against 0.20 m geometric, efficiency 0.69 to 0.76 on asphalt and concrete (tables I and II) | read (full text) |
| S3 | S. Rabiee, J. Biswas, "A friction-based kinematic model for skid-steer wheeled mobile robots", IEEE ICRA 2019 | Extended differential drive: turn rate = radius x (speed right - speed left) / (track x chi), chi from 1 upward, dependent on the terrain (equation 1, section II). No typical value of chi in it | read (full text) |
| S4 | T. Wang, Y. Wu, J. Liang, C. Han, J. Chen, Q. Zhao, "Analysis and experimental kinematics of a skid-steering wheeled robot based on a laser scanner sensor", Sensors, vol. 15, 2015 | Pioneer P3-AT on tiles, 0.1 to 0.5 m/s: chi 1.41 to 1.47 (table 3), almost constant with the speed; default of the maker 1.5 | read through a summarising tool: numbers of equations and tables to check on the page |
| S5 | D. Baril and others (Norlab), "Evaluation of skid-steering kinematic models for subarctic environments", arXiv 2004.05131, 2020 | Five models compared on a Clearpath Warthog of 590 kg; symmetric extended model: effective track 4.46 m on concrete and 3.08 m on snow against 1.2 m geometric, scale of the travel 0.94 and 0.86 (table I); the ideal model far worse than any trained one | read (full text) |
| S6 | TDK InvenSense, ICM-20948 datasheet, DS-000189 revision 1.3, section 3.1, table 1, page 11 | Gyro: 131, 65.5, 32.8 and 16.4 counts per degree per second at 250, 500, 1000 and 2000 degrees per second; sensitivity within 1.5 percent at 25 degrees Celsius; zero-rate output within 5 degrees per second, 0.05 degrees per second per degree Celsius; noise 0.015 degrees per second per root hertz; nonlinearity 0.1 percent. Typical values | read |
| S7 | SparkFun, ICM-20948 Arduino library, version 1.3.2 (the one of the build, `toolchain/libraries.txt`), function that initialises the motion processor | Gyro full scale 2000 degrees per second (line 1551); sample rate 55 Hz (line 1584); rate of an output of the motion processor: the rate at which it runs, 55 Hz here, divided by (value + 1) (lines 1418 to 1421, whose example takes 225 Hz); the raw gyro record carries three rates and three bias values (header of the motion processor, lines 553 to 563) | read in the toolchain image and on the web. Not found: whether the raw rate has the bias of the motion processor already taken away; why the comment speaks of 225 Hz while the sample rate is 55 Hz |
| S8 | Waveshare, source `ugv_base_ros` 0.96 (SRC-59) | Wheel diameter 0.0800 m, 660 counts per turn, track 0.172 m, regulator P 20, I 2000, threshold 23, how the IMU is read | read (files of the sketch) |
| S9 | Waveshare, wiki pages "General Driver for Robots" and "UGV02" | Motor driver TB6612FNG; motors JGB37-520, 12 V, gear R051, 333 turns per minute with no load, 250 rated; only the encoders of the front wheels are read. The page of the board lists another IMU (QMI8658C with AK09918C), not the ICM-20948 that the source of Waveshare reads and that this board answers as | read through a summarising tool. Not found: counts per turn, wheel diameter, track. The datasheet of the TB6612FNG is not read |
| S10 | K. J. Astrom, R. M. Murray, "Feedback Systems", second edition (public copy of 2020-07-24) | Two degrees of freedom and feed-forward: sections 2.4 and 12.4; PI and integral action: sections 2.3, 7.4, chapter 11; second-order system with damping ratio: section 7.3, equation 7.22; describing functions: section 10.5 (relay with hysteresis). A dead zone is not treated there; a controller whose gains are set by the operating point (gain scheduled linear controller with feed-forward), with the steering of a vehicle whose gains are set for its forward speed: section 8.5 and figure 8.13; integrator windup, the integral term that builds up while the actuator cannot follow: section 11.4 | sections located, not read in full: the derivations of chapters 11 and 15 are own and say so |
| S11 | Texas Instruments, INA219 datasheet SBOS448G | Bus voltage in steps of 4 mV (sections 7.5 and 8.6.3.2); conversion 532 microseconds at 12 bits, averaging up to 68 ms (table 5) | read |
| S12 | Records and state file of this work, 2026-12-09 and 2026-12-10 | Every measure of chapter 3 | read; the tables are in `evidence` |
| S13 | J. Pentzer, S. Brennan, K. Reichard, "Model-based prediction of skid-steer robot kinematics using online estimation of track instantaneous centers of rotation", Journal of Field Robotics 31(3), 2014, pages 455 to 476 | The same centres of rotation estimated while the robot moves, by a filter fed with position and heading: an example of parameters that are not kept fixed | record and abstract read on 2026-12-10; the paper itself not read |
| S14 | M. Kok, J. D. Hol, T. B. Schon, "Using Inertial Sensors for Position and Orientation Estimation", arXiv 1704.06053 (2017), chapter 2 | The bias of a gyro is found by leaving the sensor still; it varies slowly in time, which is why it is found again at every period of rest; the Allan deviation says what averaging over a time gives | extract read (the passages on the bias and on the Allan variance) |
| S15 | Y. Stolero, I. Klein, "Rapid Gyroscope Calibration: A Deep Learning Approach", arXiv 2409.00488 (2024), section on the model of the errors | The common way to calibrate a low-cost gyro is the mean of a sequence of readings taken at rest; how good it is depends on the number of readings, that is on the time | extract read |
| S16 | M. Kirkko-Jaakkola, J. Collin, J. Takala, "Bias Prediction for MEMS Gyroscopes", IEEE Sensors Journal 12(6), 2012, pages 2157 to 2163 (post-print in the repository of Tampere University, trepo.tuni.fi) | The errors of a MEMS gyro are not stationary and cannot be split into a constant and a white noise, so the calibration is to be made whenever the input is known, that is at every rest | extract read |
| S17 | J. Wahlstrom, I. Skog, "Fifteen Years of Progress at Zero Velocity: A Review", arXiv 2008.09208 (2020) | How rest is detected from the sensors themselves: detectors on the moving variance of the readings and on the energy of a window of readings of the gyro, with a threshold, in place of taking rest for granted | extract read |
| S18 | C. Kilic, S. Das, E. Gutierrez, R. Watson, J. Gross, "ZUPT aided GNSS Factor Graph with Inertial Navigation Integration for Wheeled Robots", arXiv 2112.07176; and the article of the same group on a planetary rover, PubMed Central PMC8097748 | On wheeled robots the stops are used to bound the errors and to calibrate the biases of the inertial sensors (zero velocity update); how often to stop is weighed against the time it costs | extract read |
| S19 | PX4 Autopilot user guide, "Gyroscope Calibration" (docs.px4.io) | Practice of a flight controller: the vehicle is put down and kept still for the calibration of the gyro, and the calibration starts again by itself if the vehicle is moved | read (the page) |
| S20 | OpenVINS documentation, "Zero Velocity Update" (docs.ros.org, package ov_core) | Practice of a visual-inertial estimator used on robots: rest must be detected before it is used, and the detection is a problem of its own | extract read |
| S21 | TDK InvenSense, [ICM-20948 data sheet, DS-000189 rev. 1.5](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000189-icm-20948-v1.5.pdf), sections 4.16 and 10.1 | Hardware sample cadence, DMP sequence rate and FIFO are related. This raw gyroscope register is distinct from the per-stream DMP output divider | relevant sections checked |
| S22 | SparkFun, ICM-20948 Arduino library v1.3.2, [sample-rate setup](https://github.com/sparkfun/SparkFun_ICM-20948_ArduinoLibrary/blob/v1.3.2/src/ICM_20948.cpp#L1482-L1491) [DMP output registers](https://github.com/sparkfun/SparkFun_ICM-20948_ArduinoLibrary/blob/v1.3.2/src/util/ICM_20948_C.c#L1574-L1607), and [Example 7](https://github.com/sparkfun/SparkFun_ICM-20948_ArduinoLibrary/blob/v1.3.2/examples/Arduino/Example7_DMP_Quat6_EulerAngles/Example7_DMP_Quat6_EulerAngles.ino) | The pinned build programs the raw gyro prescaler to 19. Gyro, accelerometer and Quat9 output dividers use separate registers and counters | implementation paths checked |
| S23 | NIST, [Handbook of Frequency Stability Analysis](https://doi.org/10.6028/NIST.SP.1065), SP 1065, 2008, section 5.2.2 | Adjacent averaged differences and Allan deviation as tools for measuring stability as a function of averaging interval. The test adapts the method to stationary angular-rate data | publication record and relevant method checked |
| S24 | J. Borenstein, L. Feng, "Gyrodometry: a new method for combining data from gyros and odometry in mobile robots", Proceedings of the IEEE International Conference on Robotics and Automation, 1996, pages 423 to 428, doi 10.1109/ROBOT.1996.503813 | A gyro and the odometry of a wheeled robot joined by rule. In every sampling interval T (0.1 s) the change of heading by the gyro is compared with the one by the odometry; when they differ by more than a preset threshold (given as an example: 0.125 degrees per interval) the heading goes on by the change of the gyro for that interval, otherwise by the one of the odometry. In its figure 3 a bump puts the difference over the threshold for three intervals (0.3 s). The drift of the gyro is not estimated: it is avoided, because the gyro is used for fractions of a second (gyro Murata ENV-05H, drift measured 3 to 15 degrees per minute). A bump under one wheel leaves a steady error of heading of the extra travel over the wheelbase, 0.5 to 0.8 degrees for the larger bumps. Errors that stay (unequal wheel diameters, the wheelbase) are not touched by the method and are left to S1. Tried on a differential-drive robot (LabMate) in a straight line at 0.10 m/s for 140 s, about 14 m, with 15 bumps of cable of 6, 9 and 12 mm under the right wheel, against two sonars that follow a wall (within 0.25 degrees): at the end the odometry was wrong by about 9 degrees and the gyro alone by about 4.2; the error of the method stayed well under 0.5 degrees, about 18 times smaller than the first and about 8 times smaller than the second. Turns and other vehicles not tried | read in full, page by page, on 2026-12-11 from the PDF given by the owner (the manuscript of the authors, 7 pages) |
| S25 | W. T. Higgins, "A comparison of complementary and Kalman filtering", IEEE Transactions on Aerospace and Electronic Systems, vol. AES-11, no. 3, 1975, pages 321 to 325, doi 10.1109/TAES.1975.308081 | The complementary filter joins two measures of one quantity: a low-pass filter G(s) = 1 / (tau s + 1) on one and its complement 1 - G(s) = tau s / (tau s + 1) on the other; of the second order, 1 - G(s) = s squared / (s squared + a s + b). The paper shows that it is the stationary Kalman filter (a Wiener filter) for the problems in which one measure drives the model as an input and the other is the measurement, both with white noise of constant variance (sigma_w on the input, sigma_v on the measurement). First example: gain sigma_w / sigma_v, so tau = sigma_v / sigma_w. Second example (position and velocity from an acceleration and a position): gains a = square root of (2 sigma_w / sigma_v) and b = sigma_w / sigma_v, so a squared = 2 b, a damping of 0.707. None of the examples has a bias as a state; which of the two ways is more accurate in practice is left open | read in full, page by page, on 2026-12-11 from the PDF given by the owner (the printed paper, 5 pages) |
| S26 | R. Mahony, T. Hamel, J.-M. Pflimlin, "Nonlinear complementary filters on the special orthogonal group", IEEE Transactions on Automatic Control, vol. 53, no. 5, 2008, pages 1203 to 1217, doi 10.1109/TAC.2008.923738 | Complementary filters for low-cost inertial units that find the bias of the gyro while they run. Model of the gyro: the true rate plus a bias b, constant or slowly changing, plus noise. With a reference of the attitude that is right at low frequencies, the estimate goes on by the measured rate less the bias found plus kP x omega, and the bias found by -kI x omega, where omega is the error between the estimate and the reference (its equations 12, 13 and 32). Proven with a Lyapunov function: the error and the error of the bias go to zero from almost every start, and exponentially near zero, for every kP and kI above zero; the linear error system is dx/dt = -kP x + y, dy/dt = -kI x (its equation 21). Appendix A gives the same for one axis: dx/dt = y_u - b + kP (y_x - x), db/dt = -kI (y_x - x), a compensator kP + kI / s that rejects a constant bias. Experiments with kP = 1 and kI = 0.3 (per second, as printed), data at 25 and 50 Hz, first-order Euler steps. In the flight with accelerometers only the yaw has no reference: its error after two minutes was under 5 degrees. No gate, no limit on the bias, no case of a reference with a steady error | read in full, page by page, on 2026-12-11 from the PDF given by the owner (the manuscript of the authors in the archive HAL, hal-00488376, 16 pages) |
| S27 | A. Censi, A. Franchi, L. Marchionni, G. Oriolo, "Simultaneous calibration of odometry and sensor parameters for mobile robots", IEEE Transactions on Robotics, vol. 29, no. 2, 2013, pages 475 to 492, doi 10.1109/TRO.2012.2226380 | The two wheel radii rL, rR and the distance b of the wheels of a differential-drive robot found together with the pose of a sensor that sees the motion of the robot (a range finder). The rotation of the robot in an interval is J21 x rotation of the left wheel + J22 x rotation of the right wheel, with J21 = -rL / b and J22 = rR / b: from the rotations seen by the sensor the two are found by linear least squares (its equations 10 and 11), so also the ratio of the radii, and not b itself, which needs a translation seen by the sensor. The intervals used must hold wheel rotations that are not multiples of each other (a turn in place and a straight run, for one); a profile and its reverse give the same information (its lemma 11). Slip is not modelled: after each solution the 1 percent of the samples that fit worst is thrown away, four times, and the speeds are kept low (wheels up to 0.5 rad/s). On a Khepera III: rL = 20.89 and rR = 20.95 mm, each within 0.05 mm, b = 89.05 mm within 0.21 mm: two radii 0.3 percent apart | read in full, page by page, on 2026-12-11 from the PDF given by the owner (the printed paper, 18 pages) |
| S28 | K. M. Lynch, F. C. Park, "Modern Robotics: Mechanics, Planning, and Control", Cambridge University Press, 2017 (preprint of May 2017, modernrobotics.org), sections 9.2.2.2 and 9.2.2.3 | The trapezoidal motion profile: accelerate at a constant acceleration, coast, decelerate at the same; common in motor control; with known limits of speed and acceleration it is the fastest straight motion; its acceleration jumps at four instants, which the S-curve profile smooths | read (the two sections, from the public preprint) |

A source that cannot be found or read is said so in the study, and the formula that needed it is derived in full or left out.

## 7. What the study will contain

1. Purpose, scope, the rover and its chain: wheel, encoder, motor driver, regulator, IMU (with a drawing of the chain and of where each number is measured).
2. Speed regulation at low speed: the dead zone, the limit cycle, the map, the feed-forward, the supply voltage (Q1, Q2), with the derivations M5, M6, M9.
3. Travel per count (Q3), M1 and M2.
4. Drift and the answer of the rover to a difference between the sides (Q4, Q5), M3 and M4, with the wrong deduction, why it was wrong and how the method prevents it.
5. The rate gyro of the base (Q6), M7: scale, zero, noise, what it can and cannot see.
6. Heading hold and the table that learns (Q7), M8: derivation, choice of the gains, simulation, the state machine, what is stored.
7. How "it moves well" is measured (Q8): the index, its limits, the procedure.
8. Results of the runs with the final firmware, before and after.
9. Limits, what was not measured, what subsequent motion can assume.
Annexes: table of every run; every figure with how it was made; the list of the sources with what was read.

Figures planned: travel by tape over counts against speed; output against speed with the dead zone; curvature by gyro against curvature by side shift; curvature against commanded difference; zero of the gyro over time; model and measure of the heading hold; drawing of the chain; drawing of the machine of the heading.

## 8. Order of the work after this plan is approved

1. Q6 first, because everything after it leans on the gyro: source S7 read; the turn of 90 degrees with the owner; the base at rest for the zero. No flash needed: the firmware on the board sends the gyro.
2. Q5: the runs with a commanded difference, with the firmware on the board (command 158 sets the coefficient of the terrain, which scales the trim).
3. The study written up to chapter 6 with the data of 1 and 2, and the specification of the heading hold in BJ-FRS-001, BJ-FIC-001, BJ-FTP-001, BJ-FHA-001 and BJ-FAD-001 (new machine HEADING with its states and transitions drawn).
4. Tests written first and run alone to see them fail; then the code: logic in `bj_logic.hpp`, the machine in a file of its own, by the standard of the state machines of the project.
5. Host tests, format, lint, structure; two equal builds; a test report.
6. Flash with the owner present; the runs of Q7 and Q8; chapters 7 to 9; the documents aligned.

## 9. Decisions of the owner already taken, and open ones

Taken (2026-12-10, R015): the table found by the base is kept in the flash; a command regenerates it on request for the different speeds, so that the host can ask for it with a key to be designed later.

Open, for his answer: whether the order of chapter 8 is right, in particular the two measures with him (the turn of 90 degrees, three runs with a commanded difference) before any code; the name of the version (WV 0.96 BJ 0.9.3: the display holds 16 characters); whether the sequence of the six speeds run by the base alone on one command is part of this version or of the one with the key of the host.

## 10. The rover and its chain

Chapters 10 to 17 were written from runs going forward only. Every number in them (the map of the output, the travel per count, the drift, the answer to a difference, the gains of the hold) is a number of the motion forward. Chapter 18 says what must be measured going backward and how.

![The chain from the command to the floor, and where the heading hold enters](fst_chain.svg)

The base is a Waveshare UGV02: six wheels, three per side, each side driven as one. The firmware of the board (ESP32) receives the speed of each side, regulates it from the encoder of that side and sends an output from -255 to 255 to the bridge of the motors. Per side only the encoder of the front wheel is read (seen on the rover by the owner on 2026-12-09, issue FW-OI-031 of the state files; the page of the maker, S9, says the same). Numbers of the source of Waveshare (S8): wheel of 0.0800 m, 660 counts per turn, so 0.3808 mm per count (M1); track of 0.172 m; regulator with P 20 and I 2000 computed every 100 ms; an output below 23 is not applied. The IMU is an ICM-20948 read through its motion processor; line 1001 carries its raw rate gyro at 20 Hz.

What Blackjack added before this study: a speed measured on a fixed window of 75 ms; the applied output in the feedback (line 1010); input 3 of the regulator, a map of the output against the speed with no dead zone; from WV 0.96 BJ 0.9.2 a travel per count measured on the floor and a fixed trim between the sides, which this study replaces.

## 11. Low speed: the dead zone and the map (Q1, Q2)

![Output needed against speed, and the dead zone of the reference](fst_fig2_output_map.png)

Figure 2. Mean applied output of each side against its measured speed, six runs of 2026-12-09 (input 1, P 20, I 500, supply 11.29 to 11.41 V while moving). Panel b is the lower left corner of panel a. Lines: least squares through the four points from 0.10 m/s.

Finding. The output a side needs is a straight line of the speed: left 11.5 + 201.3 x speed, right 12.7 + 203.3 x speed (speed by the nominal travel per count; largest distance of a point from its line, from 0.10 m/s: 1.1). At 0.02 and 0.05 m/s the output needed is 13 and 21: below the 23 under which the reference applies nothing.

Why it jerks (own derivation: S10 treats a relay with hysteresis by describing functions in section 10.5, not a dead zone). With integral action the output grows while the wheels stand. When it crosses 23 it is applied whole, and 23 is more than the speed asked needs, so the wheels go faster than asked; the integral falls; below 23 the output is cut to zero and the wheels stop. The cycle repeats. Its period is set by the integral gain: the output must swing by about (23 - needed) and back at a rate of gain x error. In the records: at 0.02 m/s 253 and 246 of 577 lines had output zero; at 0.05 m/s 51 and 32 of 378; from 0.10 m/s none. The owner saw "tutta tremolante" at 0.02, a stop every second at 0.05, smooth from 0.10. NOT DONE: the period of the cycle measured in the records against this estimate.

What removes it (M9: the two degrees of freedom of S10, sections 2.4 and 12.4, applied here). The output is the sum of two terms: the map at the set-point (feed-forward: what the speed needs) and the regulator on the measured speed (feedback: only the difference between the map and the floor of the day). With the map the output is right from the first window, so no threshold is needed to keep the motors from humming, and none is applied. Measured with input 3 on 2026-12-10: delay of the first count 0.11, 0.10 and 0.05 s at 0.02, 0.05 and 0.10 m/s (it was 2.41, 0.93 and 0.48 s); no line with output zero; no fall below half the set-point from 0.05 m/s. At 0.02 m/s the motion is still uneven by eye ("sembra un poverino"): open, see chapter 16.

Supply voltage (M5). The bridge is a TB6612FNG and the motors are 12 V geared motors (S9). The bridge gives the motors a share of the supply: mean voltage = output / 255 x supply. At a steady speed that voltage is resistance x current + constant x speed, so both terms of the line scale with 1 / supply. Checked on two voltages only: map at 11.32 V (mean of the four runs from 0.10 m/s, while moving); at 12.06 V the left side needed 29.8 at 0.10 m/s, the map scaled by 11.32 / 12.06 gives 29.7. The firmware scales the map by 11320 mV over the supply (BJ-FRS-SPD-015). Limits: two voltages; the datasheet of the bridge is not read, and the resistance and the constants of the motors are not given by the maker.

## 12. Travel per count (Q3)

![Travel by tape over travel of the counts against speed](fst_fig1_travel_scale.png)

Figure 3. Twelve runs with no trim in which the owner read the travel on the floor to the millimetre.

Finding. The rover travels less than its counts say: ratio 0.9765 on the seven smooth runs (standard deviation 0.0027); the five runs at 0.05 m/s span 0.968 to 0.976. The seven are: the four of 2026-12-09 from 0.10 to 0.50 m/s (R073 to R076), the one at 0.05 m/s of R071, and the ones at 0.05 and 0.10 m/s of 2026-12-10 (R009, R010). In the words of S1 (section 2) this is the scaling error Es, average actual diameter over nominal, which S1 also measures with a tape: the wheel under load is smaller than its nominal diameter (0.0781 m against 0.0800 m), or the counts per turn are not exactly 660; the two cannot be told apart from a straight run and need not be. The firmware uses 0.9765 for both sides and every speed. A value per speed was built into WV 0.96 BJ 0.9.2 and is taken away: four of its six points rested on one run each, and the runs at 0.05 m/s alone spread as much as the whole table.

Not explained: with a trim between the sides (run of R016) the ratio was 0.9839, about 1 percent more. One run. A possible reading, not tested: the side that is asked less is pushed by the other through the floor and rolls more than its counts. Consequence for the method: the travel per count must be measured again with the final control, not carried over from the runs with no trim. The owner goes on reading the travel by tape: the gyro cannot see it.

## 13. Drift, and how much a difference between the sides turns the rover (Q4, Q5)

![Curvature of the path by the gyro against the curvature by the side shift](fst_fig3_curvature_two_measures.png)

Figure 4. Seven runs with no trim in which both measures exist.

The geometry (M4, derived). A path of constant curvature k that starts with an aim error a (radians) has heading h(s) = a + k s and side shift y(s) = a s + k s squared / 2 after a travel s. The side shift read at the end therefore mixes the two: one degree of aim is 21 mm at 1.2 m, as much as the drift itself. The gyro measures the change of heading k s alone. Curvature from the side shift: 2 y / s squared (aim taken as zero); from the gyro: change of heading / s.

In S1 a straight run that bends is the sign of unequal wheel diameters, Ed = (R + b/2) / (R - b/2) (equation 4.22), with b the wheelbase. On a skid-steer rover b is the effective track, which is not known before Q5; and the bend may come from drag on one side as well as from a diameter. The study therefore measures the curvature and the answer, and does not turn the drift into a diameter.

Finding (Q4). With equal counts (within 6 mm) the rover drifts to the right: 0.0282 per metre by the side shift (9 runs, standard deviation 0.0151), 0.0292 by the gyro (9 runs, 0.0212). The two means agree; run by run they scatter (figure 4), the side shift by the aim, the gyro by its zero at low speed. A radius of about 35 m: 20 to 30 mm of side shift at 1.2 m.

The model (M3; S2 equations 2 to 8, S3 equation 1). A skid-steer rover turns by sliding its wheels sideways; its turn rate for a difference of speed between the sides is the one of a differential drive with a wider track: turn rate = (speed right - speed left) / (track x ICR coefficient), coefficient 1 with no slip, larger with it, dependent on the terrain. In the distance domain: curvature = answer x difference of travel as a share of the travel, with answer = 1 / effective track.

The wrong deduction, kept here on purpose. On 2026-12-10 at R013 the answer was taken from the records with no commanded difference: turn rate by the gyro against the difference of speed of the sides in 485 bins of 0.5 s. Result 0.5 to 0.6 per metre according to the fit (0.52 with a standard error of 0.22 as computed for this study; 0.63 by the reviewer from the same bins; 0.585 was the value used that night, a weighted mean with a fit across the runs): an effective track of 1.6 to 1.9 m. The differences of speed in those bins had a standard deviation of 0.0024 m/s, the step of one count in a bin: they were the noise of the counts, not a motion of the rover, and a regression on noise in the input gives a slope biased toward zero. The tables of WV 0.96 BJ 0.9.2 were built on it and asked 6.5 percent of difference at 0.10 m/s.

![Curvature against the difference of travel between the sides at 0.10 m/s](fst_fig4_answer_to_trim.png)

Figure 5. The run of R016 with a commanded difference, against the two runs with no trim at the same speed.

Finding (Q5), one run. Asked 6.5 percent, the sides achieved 3.8 percent by the counts of the whole run (4.0 by the mean windowed speeds: 0.0985 and 0.1025 m/s against set-points of 0.0968 and 0.1033; outputs 23.0 and 37.2): the two sides are tied by the floor, and the regulator of each could not reach its set-point in 12 s. The rover turned to the LEFT: curvature -0.075 per metre by the gyro, -0.053 by the side shift (50 and 35 mm in 1.270 m, read by the owner). With the drift at this speed, 0.040 per metre (four values, 0.026 to 0.053): answer 2.4 to 3.0 per metre per unit achieved with the mean drift, 2.1 to 3.4 with its spread; effective track 0.33 to 0.41 m (0.29 to 0.48), ICR coefficient 1.9 to 2.4 (1.7 to 2.8) (a Pioneer P3-AT, four wheels: 1.3 to 1.5 in S2 and S4; a Warthog on concrete: 3.7 in S5; this rover has three wheels per side on a short track, so more sliding for the same turn); and 1.4 to 1.8 per metre per unit commanded (1.2 to 2.0). Straight at about 1.5 percent achieved, 2.3 to 2.8 percent commanded. The run was not at regime (the sides were still moving toward their set-points), so the answer per commanded unit is the weaker of the two numbers.

Rule taken from the error: a number that sizes a correction comes only from runs in which that thing was commanded. Chapter 5 asks three commanded values at two speeds before the answer is called measured; today there is one.

## 14. The rate gyro of the base (Q6)

SparkFun v1.3.2 initializes the raw gyro prescaler for nominal 55 Hz and the scale at 2000 degrees per second (S22). The rover separately sets the gyro DMP output divider to 3. Its nominal output is one record every four DMP ticks (S22). With a nominal 55 Hz tick this gives 13.75 gyro records/s. Two archived telemetry sessions give 14.37 changed six-axis vectors/s. This proxy can merge identical fresh vectors and miss frames between telemetry lines. A 20 ms heading poll can reuse a cached value. The exact gyro production rate, decode count and transport age require board capture. TDK lists nominal sensitivity 16.4 counts per degree per second at this scale (S21).

Seen in the records: at rest the reading is 3.4 to 5.7 counts (0.21 to 0.35 degrees per second), inside the 5 degrees per second the maker allows; between the rest before and after a run it moved by -0.69 counts on the mean (standard deviation 0.72): about 0.04 degrees per second in under a minute.

What follows (M7). The heading is the sum of (rate - zero) x time step. An error e of the zero grows as e x time, and a hold that trusts the gyro then steers a curvature e / speed to cancel a turn that is not there. With the shift of the zero that was measured across the runs of the night (14 runs: 0.042 degrees per second on the mean, 0.109 at most; a hold sees less than that, because its zero is taken just before it starts):

| Speed, m/s | Curvature made by 0.042 degrees per second, 1/m | By 0.109, 1/m | Against the drift of 0.03 per metre |
|---|---|---|---|
| 0.50 | 0.0015 | 0.0038 | 5 to 13 percent |
| 0.10 | 0.0073 | 0.019 | a quarter to two thirds |
| 0.05 | 0.015 | 0.038 | half of it to more than it |
| 0.02 | 0.037 | 0.095 | more than it to three times it |

So: the zero is measured at every rest, just before each motion, and a reading far from it (the rover moved by hand) is refused (BJ-FRS-SPD-017). A gate alone would keep a wrong zero for ever, so a wrong zero must be found again. The first rule written for this (250 refused readings in a row) could not work: the reading at rest has a standard deviation of 2.0 to 2.5 counts in the records, so with a zero 6 to 12 counts off some readings fall inside the gate of 8 counts, each of them ends the row, and each of them moves the zero by one fiftieth only (found by the third review). The rule in force takes no single reading: the 250 readings of a block at rest hold about 72 values of the gyro, so the mean of a block is good to about 2.25 / sqrt(72) = 0.27 counts (in the two long records at rest the means of the blocks of 5 s spread by 0.27 and 0.31 counts), so every block with a standard deviation of 4 counts or less and a mean in range sets the zero to its mean. A change greater than 3 counts (0.18 degrees per second) marks a recovery. A hand that moves the rover gives tens of counts of spread and is not taken; a mean beyond 82 counts (5 degrees per second, the limit of the maker) is not a zero. Below 0.04 m/s there is no hold: the gyro would bend the path more than the drift does, and the correction is the value of the table (SPD-018). The table learns from 0.045 m/s (SPD-019): its point of 0.02 m/s stays at the factory value. At 0.05 m/s the limit of 0.010 per metre proposed in chapter 16 may not be met with this gyro: to be measured, and the limit or the lowest speed of the hold changed with what is found. The noise of the rate (0.015 degrees per second per root hertz, S6) adds a random walk of the heading far below these numbers over a run.

FT-B21 still requires three 90-degree rotations each way and a ten-minute stationary zero record with the owner present. Host tests check missing gyro handling: the cache age crosses 100 ms, the zero becomes invalid and a calibration leg ends with result 24. FT-B22 must demonstrate the result, set-points and bridge response on the stand.

## 15. Heading hold with a table that learns (Q7)

The idea is the owner's (2026-12-10, R014): the base measures by itself how much it turns, keeps the line, and finds what each side needs at each speed.

Derivation (M8, own, from M3 and M4). Let u be the steering correction, a share of the speed: the right side is asked speed x (1 + u / 2), the left speed x (1 - u / 2). Per metre of travel s:

- rover: dh/ds = B u - k, with h the heading (to the left positive), B the answer per commanded unit and k the drift;
- hold: u = I - Kp h, dI/ds = -Ki h.

Then d2h/ds2 + B Kp dh/ds + B Ki h = 0: a second-order system in its standard form (the form is located in S10, section 7.3, equation 7.22; that text was not read in full and the steps here are own) with the distance in place of the time, with natural length 1 / sqrt(B Ki) and damping B Kp / (2 sqrt(B Ki)). At rest of the loop h = 0 and I = k / B: the integral term is the correction the rover needs, found with no knowledge of B or k. That is what is learned.

Why per metre and not per second: the drift is a curvature, so one pair of gains behaves the same at every speed; only the error of the zero of chapter 14 depends on the speed. Going backward the same error of heading asks the opposite correction (a faster right side then turns the rover the other way): the sign of both terms is reversed.

Choice of the gains. Kp = 2.0 per radian, Ki = 2.0 per radian per metre. With the answer estimated in chapter 13 (1.6 per metre per unit commanded, mean of the two values of one run): natural length 0.56 m, damping 0.90. With half the answer: 0.79 m and 0.63; with twice: 0.39 m and 1.27. Stable and not oscillating over the whole range in which the answer may lie.

![Model of the heading hold over 3 m with the measured drift and answer](fst_fig5_heading_hold_model.png)

Figure 6. Model only, no run. Thin lines: the hold with half and twice the measured answer.

Simulated on the measured model at 0.10 m/s: with no correction 29 mm of side shift at 1.2 m and 182 mm at 3 m; with the hold starting from zero the heading never leaves the line by more than 0.51 degrees and the side shift stops at 12.5 mm; starting from a table that is 20 percent low: 0.10 degrees and 2.5 mm. The hold keeps the heading, not the line: the side shift made while it converges stays. This is why the table matters: from a learned value the hold starts almost at regime.

The table. Six points at 0.02, 0.05, 0.10, 0.15, 0.30 and 0.50 m/s, straight lines between. When a hold ends settled, the point nearest to the speed moves by (integral term - value of the table at that speed). Settled means: going forward at 0.045 m/s or more, at least 0.5 m, the last 0.3 m with the heading within 0.2 degrees, the integral not at its limit, and a change of 0.001 or more. The integral equals what the rover needs only at regime: on the model, starting from zero, it is at 24 percent of it after 0.5 m and at 57 percent after 1 m. The table therefore converges over a few runs, each starting from where the last one ended, and a run that ends before the heading is back on the line teaches nothing. Factory values: 1.7, 1.9, 2.4, 2.7, 2.4, 2.0 percent (the tables of 0.9.2 times 0.37, the factor that the run of R016 gives); they are a start, the hold replaces them. Kept in the flash, written only at rest; a command puts the factory values back so that the table is found again.

![The machine HEADING](heading_machine.svg)

The machine HEADING, by the standard of the state machines of the project (states 0, 10 and 20 fixed, every transition declared, no wait):

| From | To | When |
|---|---|---|
| INIT 0 | SETUP 10 | at once |
| SETUP 10 | IDLE 20 | table read from the flash, or factory values taken |
| IDLE 20 | HOLD 30 | the rover moves, the two set-points are equal and at least 0.04 m/s in size, the wheels do not roll against them, the hold is on, the zero of the gyro is valid, the input is 1, 2 or 3 |
| IDLE 20 | FREE 40 | the rover moves and one of those conditions fails |
| IDLE 20 | SAVE 50 | the table changed and the rover has been at rest for 2 s |
| HOLD 30 | IDLE 20 | at rest (the table learns first) |
| HOLD 30 | FREE 40 | a condition of the hold fails (the table learns first) |
| FREE 40 | HOLD 30 | the conditions of the hold are met |
| FREE 40 | IDLE 20 | at rest |
| SAVE 50 | IDLE 20 | written, or the write refused (said in line 1019) |

In IDLE the zero of the gyro is measured (after 1 s at rest with no reading refused; valid after 100 readings of 20 ms). In FREE the correction is the value of the table, with no feedback. The requirements are BJ-FRS-SPD-017 to SPD-021; the commands and the line in BJ-FIC-001; the hazards in BJ-FHA-001 (F16).

Safety of the function: the correction never exceeds 10 percent of the speed; it is not applied on the spot or with a side at zero; with no valid zero, below 0.04 m/s, or while the wheels still roll against a reversed command there is no feedback; stop, time-out and limits of the output are untouched.

### 15.1 The gains by the speed (2026-12-11, FW-D-073)

On the floor, 371b475, terrain 0, dry cycles of 1 m at 0.05 m/s with the heading of the hold and the two sides recorded in motion (test report, chapter 33). Three things were measured.

- The hold acts in motion and the rover does not follow. With the wheel regulators at an integral gain of 500 the difference of speed between the sides came to what the hold asked over about 10 s, half a metre: in the leg forward the hold asked 5.5 percent and got 1.1 in the first 2.5 s, and asked 0.9 and got 2.6 in the last. With 2000 it came within 2.5 to 5 s. The model above holds only while the regulator of the speed is faster than the hold; at 0.05 m/s with 500 it is not.
- The feed-forward of the map starts every leg at 21.8 and 23.1 (left, right) where the sides settle at about 15 to 16.5 and 23 to 26.
- With the sides following (2000), the heading still went to 0.92 degrees at 0.45 m: the integral term started from the table at 470 and the hold then needed about 90 to 160.

The correction is a share of the speed. With fixed gains one degree of heading asks 2.0 x 0.01745 x v between the sides: 17 mm/s at 0.50 m/s and 1.75 mm/s at 0.05 m/s, a third of one count per speed window. The owner asked for a gain that goes with the inverse of the speed (R040) and chose 0.20 m/s as the speed from which it is constant (R041). Both gains are multiplied by f = 0.20 / v below 0.20 m/s, at most 2 for the first trial.

Why both gains and not the proportional one alone. With the model above (B 1.6, ideal wheel speeds), a leg of 1 m at 0.05 m/s that starts from 470 where 150 is needed:

| Gains | Peak of the heading | At | Heading at 1 m | Way of the integral term left at 1 m |
|---|---|---|---|---|
| as in 371b475 | 0.65 degrees | 0.58 m | 0.53 | 43 percent |
| proportional x 4 | 0.22 | 0.32 m | 0.18 | 79 percent |
| both x 4 | 0.20 | 0.22 m | 0.09 | 37 percent |

A larger proportional gain alone lowers the peak and leaves the integral term further from what the rover needs at the end of the leg, and that term is what a calibration cycle stores: the host suite of the machines fails 10 of 1870 checks with it, all on what the table learns, and 1 with both gains. The other side of the work found the same from the polynomial above: the slow root is -0.26 per metre with the proportional gain alone and -1.09 with both (project record). Model and records: `evidence/hold_gain_by_speed_2026-12-11/`.

Why at most 2. The model has ideal wheels. At f = 4 and 0.05 m/s the proportional answer in time is 1.6 x 8 x 0.05 = 0.64 per second, faster than the 2.5 to 5 s of the wheels, and the proportional term alone is at the limit of 10 percent at 0.72 degrees; with the start of the table at 4.7 percent the limit is reached at about 0.38 degrees of heading to the other side (project record). The first trial is at 2; 3 and 4 follow only if the runs at 2 are steady (FT-B25).

Not known: the answer B at 0.05 m/s (1.6 is from 0.10 m/s); whether a difference of a few mm/s between the sides turns the chassis as it turns the front wheels; how much of the first seconds of a leg is the map. Not changed here: the map, the start from the table, the wheel gains.

## 16. How the motion is judged (Q8), and where the work stands

Index of a run, from the record alone but for the travel: travel by tape over travel of the counts; curvature by the gyro; largest heading error after the first 0.3 m; falls of the windowed speed below half the set-point; delay of the first count; correction at regime. Limits proposed, to be confirmed by the owner: travel within 1 percent from 0.05 m/s; curvature below 0.010 per metre (12 mm at 1.5 m); heading within 1 degree; no fall from 0.05 m/s; first count within 0.5 s. Bench procedure FT-B20 of BJ-FTP-001 runs it at the six speeds.

Against the plan (chapters 2, 5 and 8):

| Question | State |
|---|---|
| Q1 | cause shown in the records; the period of the cycle not measured against the estimate; 0.02 m/s still uneven |
| Q2 | line measured; voltage law on two voltages |
| Q3 | one scale measured with no trim (0.9765); moves by 1 percent with a trim: to measure again with the hold |
| Q4 | measured by two measures |
| Q5 | one commanded run; three per speed asked by the plan: NOT DONE |
| Q6 | full scale read in the source; turn of 90 degrees and drift of the zero: NOT DONE |
| Q7 | derived, simulated, specified, coded, tested on the host with a simulated rover forward and backward; nothing has run on the board |
| Q8 | index and limits proposed; not run |

Not done and not in the table above: the time a write of the table to the flash takes; any motion going backward on the floor (drift, hold); the hold with a gyro that does not answer; the period of the jerks against the estimate of chapter 11; the code that drew the figures is in the notebook of the analysis and not beside this document (only the script of the tables is).

What subsequent motion can assume today: nothing of the motion is frozen. It will be when Q5 to Q8 are closed with the heading hold on the board, and the owner has confirmed the limits.

## 17. Independent review

On the word of the owner (2026-12-10, R020) the study, the specification, the code and the tests were given to a reviewer that had written none of them, with the conventions of the signs and the rules of the state machines and nothing else. It ran both host suites, ran its own mutants of the code, and computed the numbers of chapters 12 to 15 again from the tables of annex A. It reported 18 findings, none of the first class (wrong behaviour or false statement in the code), 8 of the second.

| # | Finding | What was done |
|---|---|---|
| 1, 2 | The zero of the gyro followed the rover when moved by hand at rest; the turn of FT-B21 would have polluted it; the wrong zero could then be learned and written | A reading farther than 8 counts from the zero is refused and 1 s of quiet is asked again; FT-B21 reads the turn on the host; a hold at its limit teaches nothing |
| 3 | The table learned after 0.5 m, when the integral is at a quarter of its way | It learns only from a hold that ended settled; chapter 15 says how far the integral is and that the table converges over runs |
| 4, 5 | Seven behaviours had no test that failed when they were broken; three checks were too loose to see a wrong sign | Tests added for each (FT-H26, FT-H27), with a simulated rover in closed loop forward and backward; 11 of the mutants of the reviewer run again: each now fails a suite; 2 could not be built as mutants |
| 6 | The table of chapter 14 used 0.02 degrees per second; the records give 0.042 on the mean and 0.109 at most | Table computed again; no hold below 0.04 m/s; no learning below 0.045 m/s; the limit at 0.05 m/s said to be in doubt |
| 7 | The table of the travel per speed rested on one run per point | Taken away: one scale, 0.9765 |
| 8 | After a reversal of the command the hold would have worked against the wheels still rolling the old way | No hold while a wheel rolls against the command; tested |
| 9 to 12 | A change of speed restarts the hold, not said in the requirement; numbers that differed between chapters; ranges that ignored the spread of the drift | Said in SPD-018; one value everywhere, the ranges widened |
| 13, 14 | Details of the interface document and of line 1019 | Corrected; the correction is zero with the input of the reference |
| 15, 16 | The record was read again after an error; a write at every hold; the time of a write not measured | Read once; a change below 0.001 is not taken; the time of a write listed as not measured |
| 17, 18 | The scale of the reference tested only as a constant; things not done that were not listed | A check on the machine of the motion added; chapter 16 completed |

Left as it is, on purpose: the answer per commanded unit rests on one run that was not at regime (the hold does not need its exact value: the gains were chosen for half to twice it); a host that changes the speed at every command never teaches the table.

## 18. Extension to the motion backward, and the calibration out and back

Asked by the owner on 2026-12-10 at R023: going backward the whole drive train works the other way, and nothing says it behaves as it does forward; the calibration must have a phase forward and a phase backward at each speed, repeated by the base alone as many times as needed; he puts the rover on the start line and reads the distance once per speed; at the end there is a calibration for each speed in each direction.

### 18.1 Why backward is not forward with a sign

| What | Why it may differ backward | Seen so far |
|---|---|---|
| Output needed for a speed (the map) | the gears take up their play on the other flank; friction of gears and bearings need not be the same both ways; the bridge and the motors need not be symmetric | not measured: every run with the output recorded went forward |
| Travel per count | only the encoder of the front wheel of each side is read (FW-OI-031): going forward that wheel leads, going backward it trails, and the wheel that leads a side carries a different share of the load and of the slip; the tyre deforms the other way | not measured |
| Drift | drag and wheel sizes stay on the same side, but the turn they cause depends on which end leads | not measured |
| Answer to a difference between the sides | the same sliding of the wheels, with the weight shifted the other way | not measured |
| Gyro, zero, scale | none: the sensor does not know the direction | - |
| Heading hold | the sign of the law is reversed (chapter 15); its gains were chosen for the answer forward | host tests only, on a model that is the forward one reversed |

So every table of the base that was measured forward needs its twin measured backward. WV 0.96 BJ 0.9.3 has one map, one scale of the travel and one table of the steering correction, and going backward it uses the forward ones (and the table does not learn). That is an assumption, and the study has no data for it.

### 18.2 Questions added

| # | Question | Why it matters |
|---|---|---|
| Q9 | Going backward: what output does each speed need, how much does the rover travel per count, how much does it drift, at each speed? | The same four things as Q2 to Q4, for the other half of the motion |
| Q10 | Does a calibration out and back, repeated by the base, converge, and in how many repeats, to a rover that comes back to its start line within a stated distance and heading? | It is the procedure the owner asked for, and its own check: a rover that returns to where it started is calibrated both ways |

### 18.3 The method: one cycle out and back, run by the base

One cycle at one speed, on the terrain in use, the rover on the start line, the lane free for the leg plus 1 m beyond each end (the stopping distance from 0.5 m/s with the host lost: 0.25 m in the 0.5 s of the keepalive, then the roll-out: in the records of 2026-12-09 and 2026-12-10, one run per speed, the rover rolled 178 mm from 0.50 m/s, 103 mm from 0.30, 38 mm from 0.15 and 9 to 15 mm from 0.10 after the host sent the zero speed; first values from runs made for other purposes, the stopping distance itself is measured in FT-B22). The base runs it on one command (BJ-FRS-SPD-024) and stops it by itself (SPD-025):

1. Rest until one whole steady block of 250 readings of the gyro has been taken (5 s; 19.7): the zero of the gyro for the leg is the mean of that block (SPD-017, SPD-024).
2. Leg forward: both set-points at the speed, heading hold in force, until the travel summed by the base reaches the length of the leg (1.000 m unless the host asks more; never less). Set-points to zero. The rover then rolls to rest: that part of the travel is its roll-out.
3. Rest of the same kind, from the moment the rover is at rest. The record of the leg is sent (SPD-026): counts of each side and travel from the start to rest, the roll-out, duration, means of speed, output and supply after the first 0.3 m, the integral term of the hold at the end and how far it is from the table, the heading and the side shift by the gyro, the change of the zero across the leg, the uncertainty.
4. Leg backward at the same speed, until the travel backward reaches the travel at which the leg forward was stopped (its travel at rest less its roll-out), so that the rover, if it rolls out backward as it did forward, rests where it started. Set-points to zero. The base looks at the travel every 20 ms, from the counts: each stop falls up to one step late, 10 mm at 0.50 m/s, so the rover rests up to that much behind its line at each cycle. (The first build looked at the travel summed at the speed windows of 75 ms: the second review measured, on the rig of the host test, 15 mm of drift per cycle at 0.30 m/s and 26 mm at 0.50 m/s.)
5. Rest of the same kind, record of the leg backward, end of the cycle.

In a cycle the table of each direction takes the integral term of its completed leg, whatever the size of the change (chapter 19 says why the rule of ordinary driving is not used here); a leg that is cut teaches nothing, and neither does a leg in which the hold was lost and taken again: it is not the leg of the model of chapter 19.

The host repeats the cycle as long as it wants more uncertainty, then goes to the next speed. The side shift does not build up: the hold keeps the heading both ways, so the leg backward runs along the line of the leg forward.

What the owner reads, once per speed, in the first cycle: L, where the rover stopped at the far end, by tape from the start line; r, how far it stands from the start line when it is back, positive when it stopped short of it. With D_f and D_b the travels the base summed for the two legs from start to rest (the roll-out is in them, as it is in what the tape reads; the first version of this design took them at the moment of the stop, and the review found that the scales would then have been wrong by the roll-out over the leg: about 1 percent at 0.10 m/s and more above, by the roll-out of the records), and k_f, k_b the travels per count it used:

- new k_f = k_f x L / D_f (M10);
- new k_b = k_b x (L - r) / D_b (M11).

These two sums hold when the travel of one count is k itself, which is so with the coefficient of the terrain at 1 (SPD-013: the travel in use is 1 - c x (1 - k)); with another coefficient the tool does not use the tape. Two readings give the two scales of that speed. S1 runs its test path both ways so that errors that cancel one way show the other; the same thought is used here on a straight line, a procedure that is of this study and not of S1: a rover that is run one way only can hide a forward scale and a backward scale that differ; run both ways, the difference is the distance from the start line, r = L x (1 - k_b true / k_f true) when both legs are run with the same scale. The cycles after the first need no tape: with the two scales set, the rover must stop at the length of the leg and come back to the line, which the owner sees at a glance.

The map of the output of each direction comes from the same records with no extra run: mean applied output against mean speed, each side, scaled to the supply of the map (M5, M9), one point per speed; the straight line through the six points is the map.

### 18.4 What the firmware does about it (WV 0.96 BJ 0.9.4)

| Part | WV 0.96 BJ 0.9.3 | WV 0.96 BJ 0.9.4 |
|---|---|---|
| Table of the steering correction | six points, learned forward | six points per direction and per terrain, each learned by the holds of its direction (SPD-019) |
| Travel per count | one scale, 0.9765 | six points per direction and per terrain, set by command 162 from the tape; 0.9765 until measured (SPD-022) |
| Which travel a count gets | - | the one of the direction in which the count moved, at the last commanded speed (SPD-013); the travel of line 1001 summed step by step (SPD-016) |
| Map of the output | one line per side | one line per side per direction and per terrain, set by command 156 (SPD-011) |
| Record in the flash | 32 bytes, one table | 732 bytes, the whole calibration of five terrains; the old record is read as the forward table of terrain 0 (SPD-020) |
| Who runs a cycle | - | the base, machine CALIB, on command 163, with stops of its own in every state of the cycle (SPD-024, SPD-025) |
| What it says of the result | - | line 1021 per leg, with the uncertainty (SPD-026) |
| Terrain | one coefficient | five terrains, one in use, on the display (SPD-023, DSP-021) |

## 19. Model of the calibration cycle

Everything in this chapter is computed, not measured: the recorded-data analysis, beside this study, steps the hold as the firmware does (20 ms, the law of chapter 15) on a rover that turns by G x (u - u0) per metre, G being the answer of the rover to a commanded difference and u0 what it needs to go straight; its table is `fst_backward_model.csv`. The answer estimated from one run forward on the hard floor at 0.10 m/s is 1.4 to 1.8 per metre, 1.2 to 2.0 with the spread of that run (chapter 13, whose own rule asks three commanded values at two speeds before it is called measured); going backward and on other terrains it is not known, so the model is run from 0.7 to 3.2, half to twice the value in use.

### 19.1 How much one leg teaches (M12)

With the table off by e, the integral term at the end of a leg is off by rho x e. The law is per metre of travel, so rho depends on the length of the leg and on G, not on the speed (as long as the regulator of the speed is faster than the hold, which is not checked at 0.50 m/s, where a leg of 1 m lasts 2 s).

| Share of the error left after one leg, rho | G 0.7 | G 0.8 | G 1.2 | G 1.6 | G 2.4 | G 3.2 |
|---|---|---|---|---|---|---|
| leg of 0.5 m | 0.86 | 0.85 | 0.80 | 0.76 | 0.71 | 0.68 |
| leg of 1.0 m | 0.58 | 0.55 | 0.47 | 0.43 | 0.39 | 0.38 |
| leg of 1.5 m | 0.30 | 0.27 | 0.22 | 0.20 | 0.20 | 0.21 |
| leg of 2.0 m | 0.09 | 0.08 | 0.07 | 0.08 | 0.10 | 0.11 |

Three things follow.

1. A leg of 1 m takes away 42 to 62 percent of the error, a leg of 2 m about 90 percent. The cycles converge for every G tried, and a longer lane buys fewer cycles.
2. The rule of ordinary driving (SPD-019: the table learns only when the last 0.3 m of the hold stayed within 0.2 degrees) must not be used in a cycle. With the table 2 percent away the heading goes to 0.34 to 0.45 degrees in a leg of 1 m or 1.5 m and is not back within 0.2 degrees 0.3 m before its end, for any G of the table: the table would never learn, in exactly the case the calibration is for (a new terrain, the first leg backward). The first version of this design had that fault; the model found it before any code was written. In a cycle the integral term of every completed leg is taken (legs are of 1 m or more, SPD-024), unless it is at its limit or the hold did not cover the leg: the leg is run on purpose, on a free lane, with no other command, which is what the rule of ordinary driving could not assume.
3. Since every leg brings the point nearer by a known share, the last change says how far the point still is: error left = rho / (1 - rho) x |du|, du being the change the leg made. The largest ratio found over the cases of 1 m is 1.40 (G 0.7).

The ratio depends on the length of the hold, and the bound must say for which lengths it holds. For the law of chapter 15 with both gains at 2 per metre and G below 2, the error of the integral term after a travel L is e x exp(-G L) x (cos(w L) + (G / w) x sin(w L)), with w = sqrt(2 G - G^2): rho is that factor. At G 0.7 and L 1 m it gives rho 0.585 and a ratio of 1.407; the stepped model gives 1.401.

| Largest ratio error left / last change, G 0.7 to 3.2 (stepped model) | hold 0.90 m | 0.95 m | 0.98 m | 1.00 m | 1.50 m | 2.00 m | 3.00 m |
|---|---|---|---|---|---|---|---|
| ratio | 1.80 | 1.59 | 1.47 | 1.40 | 0.43 | 0.12 | 0.09 |

So a factor of 1.5 covers a hold of 0.98 m or more for G from 0.7 per metre, and does not cover a shorter one: at 0.90 m it would say 17 percent less than the truth. With a leg of 1 m the bound also fails for G below 0.65 per metre, an answer less than half the one measured. This is why the legs are of 1 m at least and why the base gives no uncertainty value to a hold shorter than 0.98 m.

### 19.2 The uncertainty the base gives (M13)

q = 1.5 x |du| + |dz| / (v x 1.6), in parts per ten thousand of the speed, at most 250.

- First term: the bound of 19.1, with 1.5 in place of 1.40 to 1.47. It holds for a hold of 0.98 m or more and G of 0.7 per metre or more; a leg whose hold is shorter teaches nothing, so every value that the table takes in a cycle has its bound. The travel of the hold is taken on the travel of the leg, from where the hold was first in force to rest (the first build took it from the sum of the windowed speeds, which is one window late: the second review found that at 0.50 m/s three legs in ten of 1000 mm then fell under 0.98 m). With a slower answer it says less than the truth, and the confirmation runs are what catches it.
- Second term: dz is the change of the zero of the gyro between the rest before the leg and the rest after it, in radians per second. A zero that is wrong by b makes the hold cancel a turn that is not there: the rover is then turned at the rate b, and the integral term ends off by b / (v x G). The model confirms the size and shows the sign: forward the table ends low by that much, backward high by the same.

| Error of the table caused by a zero off by b, parts per ten thousand | 0.05 m/s | 0.10 m/s | 0.15 m/s | 0.30 m/s | 0.50 m/s |
|---|---|---|---|---|---|
| b 0.020 degrees per second | 44 | 22 | 15 | 7 | 4 |
| b 0.042 degrees per second (mean shift across a run, chapter 14) | 92 | 46 | 31 | 15 | 9 |
| b 0.109 degrees per second (largest shift seen) | 238 | 119 | 79 | 40 | 24 |

The table is computed with the rule of the cycle (every completed leg teaches) and eight legs of 1 m each way; its first version used the rule of ordinary driving, under which the two largest cases never learned, and said "beyond the limit" for them: the review found it.

What q is, and what it is not. It is a figure of repeatability: how much the last leg still moved the value, plus how much the zero moved across that leg. It is not the error of the value. A zero that is wrong by a constant b, the same in the rest before and in the rest after, gives dz = 0 and a first term that goes to zero as the cycles repeat, while the table sits at the error of the row above: q cannot see it. What limits a constant error is the way the zero is taken (the mean of 50 readings at rest before every leg, SPD-017) and what shows it is its sign: opposite in the two directions, and growing as the speed falls. The host tool prints half the difference between the forward and the backward value with the zero error that would give all of it, as a flag for the owner. And q assumes G = 1.6 in its second term, on every terrain and both ways.

This is the floor of the method, and it is the gyro, not the hold: at 0.10 m/s a zero that moves by 0.042 degrees per second across a leg is worth 0.46 percent of the speed, more than the last change of a converged table. The cycle is built to keep it small (a rest and a new zero before every leg, legs of 10 s from 0.10 m/s when they are of 1 m; a leg of 3 m at 0.05 m/s lasts a minute, and the zero has that much time to move) and to show it (dz is in line 1021 and in q). Because the error has opposite signs in the two directions, half the difference between the backward and the forward table at one speed, compared with dz, is a check of whether what is left is the gyro or a true difference between the directions; the base reports both tables, and the host can do the sum. It is not used to correct anything: it would assume that the rover needs the same correction both ways, which is the thing being measured.

The assumed G of 1.6 is the one of the hard floor forward. On a terrain where the rover answers less, the second term says less than the truth; it is a stated assumption of the figure, and chapter 22 lists the measurement that removes it.

### 19.3 How many cycles (M14)

| Cycles of 1 m until both tables change by less than 0.001, and error left (parts per ten thousand) | G 0.7 | G 0.8 | G 1.2 | G 1.6 | G 2.4 | G 3.2 |
|---|---|---|---|---|---|---|
| table off by 0.010 at the start | 4, 12 | 4, 9 | 4, 5 | 4, 3 | 3, 6 | 3, 5 |
| table off by 0.020 | 5, 14 | 5, 10 | 5, 5 | 4, 7 | 4, 5 | 4, 4 |
| table off by 0.050 | 7, 12 | 7, 8 | 6, 6 | 5, 7 | 5, 5 | 5, 4 |

| cycles until q is 20 or less in both legs, table off by 0.010 | 4 | 4 | 3 | 3 | 3 | 3 |
| the same, table off by 0.020 | 5 | 5 | 4 | 4 | 4 | 4 |

Three to seven cycles until nothing changes by 0.001; three to five until the uncertainty is at the suggested target of 20, which is what a host counts. The tool of the host stops at eight. These counts are for a zero that does not move. By the table of 19.2 a zero that moves across a leg by the 0.042 degrees per second seen across a run in chapter 14 is worth 92, 46 and 31 parts at 0.05, 0.10 and 0.15 m/s in the second term of q, above the target of 20: at those speeds the tool may run its eight cycles and end at the floor of the gyro, not at the target. The legs of a cycle are shorter than the runs of chapter 14, so the zero has less time to move; how much is for FT-B22 to say. At 0.10 m/s a cycle of 1 m lasts about 30 s with its rests: the six speeds of one terrain, both directions, are 15 to 25 minutes of the owner beside the rover, with two tape readings per speed.

### 19.4 How sure the two scales are (M15)

One reading of the tape with an error s, on a leg L, with one count worth 0.38 mm: the forward scale is uncertain by sqrt(s^2 + 0.38^2) / L; the backward one uses two readings (L and r) and is uncertain by sqrt(2 s^2 + 0.38^2) / L.

| Reading error s | Forward scale | Backward scale |
|---|---|---|
| 1 mm | 0.11 percent | 0.15 percent |
| 2 mm | 0.20 percent | 0.29 percent |
| 3 mm | 0.30 percent | 0.43 percent |

The spread of the seven smooth runs forward was 0.27 percent (chapter 12), which is a reading of about 3 mm on runs of that length. So a scale per speed is kept where two speeds differ by more than about 0.6 percent, and a difference between forward and backward is real when the rover stops more than about 5 mm from the start line. A longer leg divides these by its length. The tool of the host refuses a reading that would give a scale outside 0.90 to 1.05, as the base does.

Terms left out of these figures, each to be kept small by the procedure: how well the rover is put on the start line (an error there adds to the forward scale as one more reading: the forward figure then becomes the backward one); the tape itself (a class II tape is within about 0.5 mm over 1 m: 0.05 percent); a rover that is not square to the lane or does not run along the tape (1 degree is 0.015 percent: nothing); a roll-out that differs between the two directions (it moves where the rover rests, not the scales, since the travels are taken at rest); slip at the start and at the stop, which is part of what the scale is meant to hold at that speed; and the coefficient of the terrain, which must be 1.

### 19.5 What the model does not say

It has no slip, no play of the gears, no regulator of the speed, no lag of the wheels behind their set-points, no roll-out, no sides that answer differently, no noise of the gyro, no floor; its answer G is one number, the same at every speed and from the first centimetre, while the answer of a rover that slides to turn depends on the speed and on the ground and is not instant. The host test FT-H32 runs the cycle on a rover with lag, roll-out and unequal sides through the real machine of the motion, which checks the sums of the firmware on such a rover, not the physics.

What a lag of the answer would cost (computed by the second review with a model of its own, a first-order lag between the commanded difference and the turn): when the length of the lag (its time constant times the speed) comes near the length of the leg and G is 3 or more, the share of the error left after a leg goes below zero (G 3.2, 0.50 m/s, a lag of 2 s: -0.82; of 5 s: -1.52): the table then swings from one leg to the next and may not settle. In the cases tried the ratio of the error left to the last change stayed below 1.5, so q still bounds it. "The cycles converge for every G tried" of 19.1 is true of the model without lag; the run of chapter 13 did not reach its set-points in 12 s, so some lag is there, and the first cycles of FT-B22 will show whether the changes of one point alternate in sign. It says what the algorithm does when the rover is the simple thing of chapter 13; whether the rover is that going backward and on grass is what the cycles will show. The numbers of this chapter are bounds of the method, not forecasts of the result.

### 19.6 What the stops of a leg cover, and what they do not

Asked by the third review; the sums of this section are made here, the model values are those of the review (its probes, kept with its report) and are said as such.

The stop on the heading (5 degrees) bounds the side shift by the heading that the gyro reads: L x sin(5 degrees), 0.087 m over a leg of 1 m and 0.26 m over one of 3 m.

It does not bound what an error of the zero does. With a zero wrong by b the hold keeps the heading of the gyro at zero by spending a correction b / (v G), and the rover truly turns at b, on a path of curvature b / v. The correction is limited to 0.10 of the speed around zero, not around what the rover needs, so the room left depends on the sign of the error (the first form of this section gave one sign only: fourth review). With the factory table at 0.10 m/s (0.024): 0.10 - 0.024 = 0.076 one way and 0.10 + 0.024 = 0.124 the other, in general 0.10 less or plus the need. Plain sums, with G 1.6 and the side shift as curvature x L x L / 2:

| | The sign with less room | The sign with more room |
|---|---|---|
| Correction spent on the zero | 0.076 | 0.124 |
| Curvature cancelled with neither stop raised | 0.12 per metre | 0.20 per metre |
| Side shift over 1 m | 0.06 m | 0.10 m |
| Side shift over 3 m, and true turn | 0.55 m, 21 degrees | 0.89 m, 34 degrees |
| Error of the zero at 0.05 m/s, with the value of the table at that speed (0.019: 0.081 and 0.119) | 0.37 degrees per second | 0.55 degrees per second |
| Error of the zero at 0.10 m/s | 0.70 degrees per second | 1.14 degrees per second |

These sums take the correction at its limit from the first centimetre and no stop; the fourth review stepped the law of the hold as the firmware does, with the two stops of the cycle (the stop on the correction at its limit acts just before the limit is held), and found less: 0.04 to 0.06 m over 1 m for both signs, 0.44 to 0.46 m and 18 to 19 degrees over 3 m for the first sign, 0.67 to 0.72 m and 28 to 30 degrees for the second. Either way a leg of 3 m can leave the 0.5 m of lane, and a leg of 1 m cannot. Hence: legs of 1 m until the zero is known good; the block rule of chapter 14, which finds an error above 0.18 degrees per second at the next rest of 5 to 10 s (the errors of the table are 6.1 counts and more); and the check from outside that the tool prints, half the difference between the forward and the backward value, in which an error of the zero has opposite signs. At 0.02 m/s there is no hold and neither stop exists.

The stop on the correction at its limit (0.3 m) has a cost: a leg that is cut teaches nothing, so a rover that needs more than the hold may give is stopped in the same place at every cycle. In the model of the review (static answer, table at the factory value) the first stop comes for a need of 7.6 to 9.6 percent of the speed, with the answer (0.7 to 3.2 per metre), the sign and the length of the leg; for a table up to 6 percent off, a lag of 0.1 m and the same range of answers the heading peaks at 2.4 degrees and the correction is never at its limit for 0.3 m, so a healthy calibration is not ended by either stop. A rover that needs about 8 percent or more is a rover to repair, not to calibrate; the limit of 10 percent is kept because it is what bounds a wrong zero.

### 19.7 The rests of a cycle: a block of the gyro, not a time

Decision of the owner of 2026-12-10 R034 (FW-D-046), on this argument.

The question. Before each leg the rover stands still and the base takes the zero of its gyro. The whole calibration rests on that number: an error of the zero is cancelled by the hold as if it were a drift of the rover, and goes into the table (19.6). Until this revision a rest lasted a fixed 3 s and the zero was a running mean of the readings (one fiftieth of each new reading). Nothing checked that in those 3 s the rover was truly still, nor that the zero was good.

What the literature says, and what follows for a rest.

| What | Source | What follows |
|---|---|---|
| The zero of a low-cost gyro is taken as the mean of a sequence of readings at rest, and how good it is depends on how many readings, that is on the time | S15; S14 (the Allan deviation as the tool that says what a time of averaging gives) | The zero of a leg is the mean of a stated number of readings, not what a running mean happens to hold when a clock ends |
| The zero moves slowly and the errors of a MEMS gyro are not stationary: it is found again at every rest, whenever the true rate is known | S14, S16 | A zero for each leg, taken in the rest just before it, as the cycle already did |
| On wheeled robots the stops are used for this (zero velocity update), and their length is weighed against the time they cost | S18 | A longer rest is paid in time: the sum is below |
| Rest is not taken for granted: it is detected, with a threshold on the variance or on the energy of a window of readings (S17); that rest must be detected before it is used is also the practice of S20, which does it with other tests | S17, S20 | A rest of a cycle ends on a window of readings that passed such a test, not on a clock |
| A flight controller starts the calibration of its gyro again when the vehicle is moved | S19 | A window spoiled by a hand is dropped and the next one is waited for; with none in a stated time the procedure ends and says so |

What the base already had. The block rule of chapter 14 is such a detector: 250 readings (5 s), taken as steady when their standard deviation is 4 counts or less and their mean is a possible zero. It was used only to find a wrong zero again. It is now also what ends a rest.

The rule (SPD-024, SPD-017). Each of the three rests of a cycle ends when one whole steady block has been taken in it; the zero is the mean of that block. The block of the first rest begins with the cycle, those of the other two when the rover comes to rest. A block that is not steady is dropped and the rest goes on; with no steady block within 16 s of continuous rest the cycle ends with result 12. Loss of certified rest at or after 10 s of the phase ends it with result 25.

What it gives, in numbers. With the spread of the readings at rest of the records (2.25 counts, chapter 14):

| | Running mean of one fiftieth (before) | Mean of a block of 250 (now) |
|---|---|---|
| Error of the zero, one standard deviation | 0.42 counts, 0.026 degrees per second | 0.27 counts, 0.016 degrees per second |

Corrected after the seventh review. Revision 0.11.0 gave 0.23 and 0.14 counts here, taking each of the 250 readings of a block for a new value of the gyro; the trace proxy is 14.4 changed vectors per second (chapter 14), which gives 72 modeled updates in 5 s. The two numbers above are of the logic of the zero stepped every 20 ms on white noise of 2.25 counts renewed 14.4 times per second; 2.25 / sqrt(72) gives the same 0.27. The owner decided FW-D-046 on the table of revision 0.11.0: what changes for him is said below.

The second term of the uncertainty (19.2) is the difference of two such zeros, one before and one after the leg, divided by the speed and by the answer of the rover (1.6 per metre). Its noise, in parts per ten thousand of the speed (the difference of two zeros: sqrt(2) times the error of one):

| Speed | Running mean model | Block model | Floor trial |
|---|---|---|---|
| 0.05 m/s | 79 | 51 | Characterization |
| 0.10 m/s | 39 | 25 | Characterization |
| 0.15 m/s | 26 | 17 | 20 |
| 0.30 m/s | 13 | 8 | 20 |
| 0.50 m/s | 8 | 5 | 20 |

The white-noise model puts the block RMS below the running mean at all five speeds. A modeled gyro contribution of 17 at 0.15 m/s uses most of the trial target before the correction-change contribution. The lower two speeds characterize the system without a target-20 verdict. At 5 s the three archived stationary runs give adjacent-window stability estimates of 0.253, 0.338 and 0.323 counts. These estimates use receiver timestamps and changed six-axis vectors. Overlapping leg-spaced differences share samples. Compare matched runs as replicates and retain the independent path-error measurement.

What else it gives. Result 12 is a real stop: before, a zero that was valid at the start could not stop being so, and the check at the end of a rest could not act (fourth review). A rover that is handled in a rest gives a block that is not steady, and no leg begins on it. The two zeros of the second term of the uncertainty are taken in the same way.

What it does not give. A slow steady turn, of less than 5 degrees per second for the whole 5 s of a block, is still taken for a zero (chapter 14, and BJ-FHA-001 F16, F17): a block tells a quiet gyro from a shaken one, not a still rover from one that turns evenly. The check from outside stays the difference between the two directions that the tool prints.

What it costs. 2 s more for each of the three rests, 6 s for each cycle: a cycle of 1 m at 0.10 m/s goes from about 29 s to about 35 s, and a calibration of six speeds with about four cycles each takes about 2.5 minutes more. Against S18: the stops here are not taken from a mission, they are the measurement.

A 10 s block gives 0.19 counts under a white-noise model and adds 5 s to each rest. A weighted running estimate trades responsiveness against variance and still depends on timestamp weighting. The before/after difference is useful for scoring drift across a leg. It cannot provide the zero that the current leg needs at its start. The next comparison changes only the gyro divider. At a nominal 55 Hz tick, divider 0 gives 275 gyro records in 5 s before transport loss. The 250 polls can use at most 250 distinct values. The white-noise estimate is then 0.14 counts. A frame-driven estimator and a longer block remain options for a later round.

### 19.8 Owner-approved stand baseline and gyro comparison (FW-D-050)

Start with DMP gyro divider 3 and clear the radio and missing-sample checks
on the stand. S21 and S22 distinguish the raw sensor prescaler from the
output decimation applied separately to each DMP stream. Changing the gyro
output divider from 3 to 0 requests one output every DMP tick instead of
one every four ticks. That is a nominal fourfold increase in gyro records.
The actual rate must be counted from decoded gyro frames. The roughly
14.4 changes/s in the archived feedback are a proxy because repeated
vectors can be fresh. The 20 ms heading poll can consume only one value
per tick even when the FIFO produces additional frames.

Compare 3 and 0 with identical software, apart from the gyro divider, and
the same IMU scale, filter, other stream dividers, supply, warm-up and load.
Use a 3/0/3 sequence to expose warm-up and time-order effects. Match the
rest intervals and known rotations. Record FIFO depth, overflow or reset
counts, per-stream cadence and decode age, loop timing, temperature and
the Quat9 response. Decode age measures the time since a frame was read.
Measure transport latency against a synchronized external angle reference.
FT-B17 checks the quaternion interface and norm. A valid norm can also
come from a frozen stream. Measure yaw lag, sign and scale against a known
rotation, plus decoded Quat9 cadence, under the same radio and feedback
load for every setting. Run three 10-minute rest captures in
each of the three groups within a matched comparison block. Report
run-level statistics, repeatability between divider-3 groups, and
differences between settings. Use the adjacent differences of five-second
zero means and the zero differences at leg spacing (S23). The faster
setting earns a change only if the improvement repeats at matched
conditions and the FIFO, timing, radio and orientation gates still pass.

Use score 20 as a trial target from 0.15 m/s upward. The archived white-noise model
(`uncertainty.csv`, `block_current_poll`) puts the gyro term alone at RMS 50.34, 25.17 and 16.78
at 0.05, 0.10 and 0.15 m/s. The receiver proxy in `leg_spacing.csv` at nominal leg spacing gives 15.83 to 22.28 at 0.15 m/s. The correction-change term
can only add to the score. That supports the choice of a first trial
speed and also shows why the score is not a pass claim. Keep the two
lower speeds as characterization points and record both score components
and independently measured path error. Sources S21 to S23 support the
measurement method. The numerical driver settings are local trial
choices supported by the archived records and checked on the stand.


## 20. Terrains

### 20.1 Why the calibration is per terrain

A skid-steer rover turns by making its wheels slide. How far a count carries it, how much a difference between the sides turns it, and how much output a speed costs all depend on how the tyre and the ground hold each other: the literature treats the parameters of the motion as a property of the pair vehicle and terrain (S2: for one robot the centres of rotation of the sides, and so the parameters of the motion, are given per terrain, asphalt and concrete), and one work estimates them while the robot moves rather than keep one set (S13, of which only the abstract was read: it is cited as an example of that approach, not as a rule of the field). The study measured one floor. The coefficient of the terrain of WV 0.96 BJ 0.9.2 scaled one number, the loss of travel; the drift, the answer and the map have no reason to scale with it.

So the base keeps a whole calibration per terrain, and the host says which terrain the rover is on. Finding the terrain by itself (from the current, from the vibration, from a camera) is a function of the Linux side and of a later version; the firmware gives it the place to put the answer.

### 20.2 The five terrains

Chosen for where a rover of 2 kg on six small wheels is driven, from firm and smooth to loose, so that each differs from its neighbours in at least one of the three things that the calibration holds.

| # | Name | What it covers | What is expected to change against the hard floor (not measured) |
|---|---|---|---|
| 0 | HARD FLOOR | tiles, wood, smooth concrete; the floor of every measurement of this study | the reference |
| 1 | CARPET | carpet and rugs | more rolling resistance (a higher offset of the map), the pile gives under the tyre (travel per count), sliding sideways costs more (a smaller answer) |
| 2 | ASPHALT | asphalt, paving, rough concrete | more grip: a smaller answer and more load on the motors in a turn; travel per count close to the reference |
| 3 | GRASS | short grass | slip under traction (less travel per count), uneven drag between the sides (more drift, and less steady) |
| 4 | GRAVEL | gravel, dirt, loose ground | slip and sinking (travel per count), drag that changes along the run (a correction that does not settle as well: a higher uncertainty figure is to be expected) |

The third column is reasoning, to be replaced by the tables that the cycles will fill. A terrain never calibrated holds the values of the hard floor and says so (uncertainty 255, nothing set): the hold still keeps the heading on it, which is the reason the hold exists; what is missing is the right start of each run and the right travel.

Five and not more: each terrain is 144 bytes of the record and about 20 minutes of calibration; five is what an owner will keep up to date. The list is fixed in the firmware (the host chooses among the five, it does not define them) so that a terrain means the same thing to every host, to the display and to the records.

## 21. What the base now does, and what it gives

| Function | How it is used | What it gives |
|---|---|---|
| A calibration cycle on one command, at one speed (machine CALIB) | command 163; the host keeps it alive with command 164 every 200 ms and repeats it as it sees fit | the leg ends at a travel and not at a time; the rest, the zero of the gyro, the leg and the record are the same every time, whoever the host is; the owner only puts the rover on the line and reads the tape |
| The stops of the cycle, in every one of its states, and the stop of every day | command 163 with 0, command 0, any other command of the reference but three readings and four settings of the lines (none of them carried out during a cycle but 0 and 115), silence for 500 ms, a leg too long, a rover that does not advance, a set-point the base did not take, the hold lost or switched off, a rest not reached, the input changed | the one new command that moves the wheels commands its stop at most 0.5 s after its host is gone (the rover then rolls out), and after any stop the wheels do not start again |
| The record of each leg (line 1021) | read by the host after each leg | the numbers of the map and of the scales come from the base, with the same windows and the same sums every time; no log has to be parsed by hand as in chapters 11 to 13 |
| The uncertainty of each point | field `q` of line 1021; stored; shown by command 166 and on the display | the host knows when to stop repeating; a later host knows how settled a point it did not calibrate was; a number, with its formula and its limits (19.2: repeatability, not truth), in place of "it looks straight" |
| A dry run | field `dry` 1 of command 163 | the whole procedure tried with the rover on its stand, with nothing learned from wheels that turn in the air |
| Tables per direction of motion | chosen by the base from the sign of the set-point and of the count | going backward the rover starts from what it learned going backward; the travel of line 1001 is right both ways, so a path out and back closes |
| Five terrains, one in use | command 165 chooses, 166 reads | one calibration per ground in place of one coefficient; the host adapts by one command when the rover leaves the floor for the carpet |
| The terrain on the display | screen 4, with input 1, 2 or 3 of the regulator: icon, name, number of the input, points calibrated and largest uncertainty, gains of the regulator; during a cycle the speed and the phase. With input 0, where only the travel of the terrain acts, the screen RAW | whoever stands at the rover sees on which ground it thinks it is, how well it knows it, and whether the calibration acts at all, with no host at hand |
| Read and erase | commands 157, 159, 161, 166; command 160 with 2, 3, 4 | every stored value can be seen and put back to the factory one, per terrain or all |
| One checked record | written at rest to a second file that then takes the place of the first, read at start, CRC-32 | the calibration survives the power, also a loss of power during a write; a damaged record is refused whole |

What it does not give: the scale of the travel without a tape (the base cannot see the floor); the terrain found by itself; a calibration at 0.02 m/s, where there is no hold; a turn on the spot.

## 22. Not measured, and the order of the measurements

Of chapters 18 to 21 what has run on the rover is in chapter 23: the stand cases on the serial port and three cycles on the hard floor at 0.05 m/s, on 2026-12-11 (test report of 2026-12-10, chapters 29 to 31). The measurements below are still to be made, and chapter 24.5 adds those of the fused heading (FT-B24), which come first: the cycles of row 3 are of use only with a heading that holds.

| # | Measurement | Closes |
|---|---|---|
| 1 | FT-B17 startup. Then radio and missing-sample stand checks at divider 3, followed by FT-B21 and the 3/0/3 comparison (chapters 14 and 19.8) | the 16.4 counts per degree per second, on which every heading rests |
| 2 | FT-B22 on the stand, with dry runs: every stop of the cycle in every state, timed; the time of a write of the flash; that the record written is read back after a restart | the hazard F17 before the rover is on the floor; the write to a second file, which no host test can show on the real file system |
| 3 | FT-B22 on the hard floor: target 20 from 0.15 m/s, lower speeds characterized separately, plus roll-out and two tape readings per speed | Q9: output, travel per count, drift going backward; Q10: whether the cycles converge and in how many; the first measured values of rho, of the roll-out and of the stopping distance, and of the floor of the uncertainty |
| 4 | One cycle with a commanded difference going backward, as the run of R016 forward, and the same forward at 0.05 and 0.30 m/s | the answer G going backward and at other speeds, which the uncertainty assumes to be 1.6 everywhere, and how quickly the rover answers (the model takes the answer as instant) |
| 5 | FT-B20: confirmation runs both ways | the uncertainty of the base against the side shift read by the owner |
| 6 | FT-B22 on a second terrain | whether a terrain differs by more than the uncertainty of 19.4, and the G of that terrain |

After 3 and 5 this study gets its chapters of results for the motion backward, as chapters 11 to 15 are for the motion forward; chapter 19 is then compared with them, table by table.


### Emergency stopping is a separate measurement

The roll-out recorded during normal calibration measures stopping with
its normal control path. Use FT-B23 to measure the FW-D-056 bridge cut
separately. A freely spinning wheel on the stand establishes electrical
timing and relative roll-out. Loaded stopping distance also depends on
mass, traction and grade. Compare a controlled braking experiment only
if the immediate cut fails the declared roll-out limit. Measure both
motor channels, current and supply excursions before comparing floor
performance. The source definitions and the Toshiba bridge truth table
are in BJ-FTP-001 6.1.

### UART diagnostics in the measurement record

Capture the UART command and response stream with timestamps during the
divider 3 baseline, the matched 3/0/3 comparison and floor runs. The
line `{"T":1024,"err":"uart_line_too_long","max":4096}` reports that a
command frame exceeded 4096 bytes before LF and was discarded. Demand,
PWM, latch, rearm key and watchdog schedule are preserved at overflow.
If the host requests a stop, log the separate T167 and its 1023 reply
with `st` 1. Use FT-B23 to measure the on-target handling of overflow.

In the run record, mark an overflow and its affected interval as a UART
fault. Repeat a comparison run if command delivery was compromised.
Keep these events separate from missing gyro samples, FIFO errors and
the roll-out under the normal controller. A 1024 event alone provides
no evidence of a change to the heading regulator or of a measured stop.

## 23. The first cycles on the floor (2026-12-11), and what they show

### 23.1 What was run

Three calibration cycles on the hard floor, with the owner at the rover, on 2026-12-11 at R025, R028 and R029: firmware WV 0.96 BJ 0.9.4 (commit 44e1985), terrain 0, point 1 (0.05 m/s), legs of 1 m, input 3, gains P 20 and I 500, no tape, the heading held by the gyro alone as in chapter 15. The records are `evidence/acq-72768d8d13`, `_0252.log` and `_0258.log`, with the two lines 1021 of each in the file `_legs.csv` beside it. Every number of this chapter is computed from those records by the recorded-data analysis, beside this document, and written to `fst_fusion_cycles.csv`.

What the owner saw and said: the travel was right and the motion smooth in all three; after the first cycle the rover was not on its line ("storto"); after the second the error was about half; after the third it was worse, and he read it on the floor: the rover to the right of its line by 40 mm at the front and 55 mm at the back. The back farther to the right than the front is a nose turned to the left. The distance between the two points he read was not recorded: with 0.20 m it is 4.3 degrees, with 0.25 m 3.4 degrees. Before the second and the third cycle he put the rover back straight by eye; where it then stood against its line was not recorded. Of his three remarks only the last is a reading in millimetres, and the second does not fit the counts: by them the turn of the second cycle was nearly twice that of the first (23.3), not half.

### 23.2 The counts of the two sides

| Cycle | Leg | Counts left | Counts right | Right over left, less 1 | Time, s | Change of the zero of the gyro across the leg, degrees per second |
|---|---|---|---|---|---|---|
| 1 (R025) | out | 2665 | 2726 | 2.29 % | 20.04 | -0.080 |
| 1 | back | 2676 | 2718 | 1.57 % | 20.15 | 0.004 |
| 2 (R028) | out | 2661 | 2727 | 2.48 % | 20.01 | -0.063 |
| 2 | back | 2680 | 2712 | 1.19 % | 20.13 | 0.028 |
| 3 (R029) | out | 2656 | 2734 | 2.94 % | 20.01 | -0.014 |
| 3 | back | 2689 | 2700 | 0.41 % | 20.08 | -0.016 |

![The counts of the two sides in each leg of the three cycles, and the turn they give](fst_fig8_cycle_counts.png)

Figure 8. Panel a: counts of the right side over those of the left, less 1, in each leg; the line is the mean of the two legs of a cycle. Panel b: the turn of the rover over the whole cycle as the counts give it (dot: effective track 0.37 m; bar: 0.41 to 0.33 m), as the gyro gives it (sum of the two legs, from line 1001 of the records), and as the owner read it on the floor after the third cycle (3.4 to 4.3 degrees). To the left positive.

Two things are in the table.

The right side counts more than the left in every leg, and the mean of the two legs of a cycle is almost the same in the three cycles: 1.93, 1.84 and 1.67 percent. A rover that goes straight while its right side counts more is a rover whose right side travels less per count than its left: a wheel a little smaller, a tyre that gives more, or more slip on that side. In the words of S1 this is the error Ed, unequal wheel diameters, which S1 measures with a square path and a tape; here it shows in the counts themselves. It is not a fault to repair: it is a property of this rover on this floor, to be measured and compensated (decision of the owner, FW-D-071).

The difference between the leg forward and the leg backward grows from cycle to cycle: 0.72, 1.29 and 2.53 percent. A side balance that is the same in both directions cannot do that: it adds the same share to the counts of the right side both ways. A turn of the rover in the same sense in both legs does: turning to the left, the right side is the outer one going forward and the inner one going backward. A balance that differs between forward and backward gives a difference between the legs too, but the same in every cycle, not one that grows.

### 23.3 The turn by the counts and by the gyro, and two readings of it

The geometry (M16, derived; the kinematics is the one of M3). With dL and dR the travels of the two sides by their counts in a leg, forward positive, b the side balance (the right side truly travels (1 + b) times what it counts) and W the effective track, the rover turns in the leg by

turn = (dR - dL) / W + b x dR / W.

In a cycle the travel of the right side forward and backward is the same within a few counts, so in the sum of the two legs the term of the balance goes away, when the balance is the same in both directions: the turn of the rover over the whole cycle is then the sum of the two differences of travel over the track, whatever the balance is. It needs no gyro and no tape. With W = 0.37 m (the middle of the 0.33 to 0.41 m of chapter 13) the three cycles give 1.1, 2.0 and 3.9 degrees to the left (1.0 to 1.2, 1.8 to 2.2 and 3.5 to 4.3 over that range of the track). By the same geometry a rover that turns by that much, half in each leg, comes back to the right of its line by the length of the leg times half the turn: 10, 17 and 34 mm.

The owner read 3.4 to 4.3 degrees to the left and 40 to 55 mm to the right after the third cycle: the counts say 3.9 degrees to the left and 34 mm to the right. The sense is the same and the size is the same within what a rover put straight by eye allows. It is one reading, with no recorded baseline. With the geometric track of 0.172 m the counts would say 8.3 degrees, so the reading also speaks for the effective track of chapter 13, which rested on one run.

The gyro and the counts disagree. The heading of the gyro alone over each cycle, summed from line 1001 of the records, is -0.6, 0.6 and 0.5 degrees (figure 8, panel b), against 1.1, 2.0 and 3.9 by the counts: 1.7, 1.4 and 3.4 degrees apart, in about 40 s of motion. The sum from the records is itself uncertain by up to 1 degree (23.4: at the end of a leg it is up to 0.95 degrees from the sum the firmware made), so the first two differences are not far above what these records can show; the third is.

![The heading by the gyro alone in each leg of the three cycles](fst_fig9_cycle_gyro.png)

Figure 9. Heading by the gyro alone in each leg, from line 1001 of the records (20 lines per second), with the zero taken from the 5 s of rest before the leg. The hold steers so as to bring this line to zero.

Two readings of the records, leg by leg (`fst_fusion_cycles.csv`):

| Cycle | Leg | Turn by the encoders with a balance of -1.8 %, less the turn by the gyro, degrees | Reading 1: error of the zero in motion, with one balance of -1.8 %, degrees per second | Reading 2: balance of the leg, with the gyro believed |
|---|---|---|---|---|
| 1 | out | 0.62 | -0.031 | -2.20 % |
| 1 | back | 1.04 | -0.051 | -1.14 % |
| 2 | out | 0.39 | -0.020 | -2.05 % |
| 2 | back | 0.96 | -0.048 | -1.19 % |
| 3 | out | -0.37 | 0.019 | -1.56 % |
| 3 | back | 3.74 | -0.186 | 0.61 % |

Reading 1. The two sides differ by one balance, about -1.8 percent, the same in both directions, and the zero of the gyro while the rover moves is not the zero taken at rest: by 0.02 to 0.05 degrees per second in five legs and by 0.19 in the leg backward of the third cycle (root mean square of the six 0.083), with rests before and after that leg that agree within 0.016 degrees per second. This is the error chapter 14 warned of.

Reading 2. The gyro is right, and the travel of one count of the right side against the left is not the same forward and backward: -1.6 to -2.2 percent forward (mean -1.9), -1.1 and -1.2 percent backward in the first two cycles, and 0.6 in the third.

Records of this kind cannot tell the two apart. The two equations of a cycle (chapter 24.3) have two unknowns: an error of the zero that changes sign with the direction goes wholly into the balance, and a balance that changes with the direction goes wholly into the error of the zero. In both readings the disagreement sits in the legs backward (in reading 1 the mean error of the zero is -0.011 degrees per second forward and -0.095 backward), and in both the leg backward of the third cycle stands alone. What tells them apart is only what the rover did on the floor: by reading 2 it turned over the third cycle by what the gyro said, 0.5 degrees; by reading 1 by 3.9. The owner read 3.4 to 4.3. That one reading is for reading 1, and the design of chapter 24 rests on it. It is not a proof: the floor has to decide (chapter 24.5; BJ-FTP-001, FT-B24). Why the zero in motion would differ was not searched for, on the decision of the owner (FW-D-071): the firmware has to work with the sensors as they are.

The zero taken at rest also moved across a leg, by up to 0.080 degrees per second (last column of the table of 23.2): that part is measured in both readings.

At 0.05 m/s a leg of 1 m lasts 20 s, so 0.1 degrees per second is 2 degrees per leg. If reading 1 holds, the hold of chapter 15 cannot do better than its sensor, and that is the cause of what the owner saw; it would also explain why the three cycles did not converge: the hold steered to cancel a turn that was not there, and the table learned that steering (403, 508 and 470 parts per ten thousand forward; 455, 438 and 253 backward).

### 23.4 What the records do not show

- The split of the turn between the two legs. Solving each cycle for one balance and one error of the zero (the two equations of chapter 24) gives -1.67, -1.62 and -0.49 percent with the heading of the gyro from the records, and -1.89, -1.80 and -1.64 percent with that heading taken as zero. The third cycle does not agree with the first two when its gyro is believed: its leg backward is the one that stands alone in 23.3. The heading from the records being uncertain by up to 1 degree, each of these balances is uncertain by about 0.3 percent from that alone. At 0.05 m/s the gyro is not good enough to measure the balance; chapter 24 says at which speed it is.
- The heading of the gyro from the records is not the one the firmware summed: line 1001 is sent 20 times per second and the gyro gives a new value about 14 times per second. At the end of the three legs backward the firmware said 0.11, -0.94 and -1.67 degrees (line 1019), the records give -0.64, 0.01 and -1.58: up to 0.95 degrees apart. The firmware of chapter 24 sends its own sum in line 1021.
- Which of the two readings of 23.3 is the true one, and whether the balance is the same at every speed. One speed was run. The reading of the owner after the third cycle agrees with a balance that is the same both ways (the turn of 3.9 degrees assumes it), within 0.5 degrees: one reading.
- How large the error of the zero in motion is at the speeds where the balance is to be found. The 0.10 degrees per second that chapter 24.3 takes for the uncertainty of the balance comes from these six legs under reading 1, at 0.05 m/s, with the balance taken from the same records: a first figure, not a measurement at 0.30 m/s.
- The counts themselves are not in the records sample by sample (line 1010 was not on): the heading of the encoders along a leg cannot be drawn, only its value at the end.
- The gyro heading wanders by 1 to 2 degrees inside a leg (figure 9). Whether that is the rover or the gyro cannot be told from these records.

## 24. The fused heading and the side balance

### 24.1 The idea

The owner asked on 2026-12-11 (R030 and R032) that the base correct its heading while it moves, with what it senses, and not at the rests only. The base has two sensors that see a turn, with opposite faults.

- The rate gyro sees every turn at once, but its zero is wrong by a little, and the error of the heading grows with the time: e x t.
- The encoders of the two sides see a turn as a difference of travel. They do not drift in time, but they are wrong by the side balance, and that error grows with the travel: db x s / W. They also do not see a wheel that slips.

So per metre of travel the gyro is wrong by e / v and the encoders by db / W: the first falls with the speed, the second does not depend on it.

![Heading error per metre of the gyro and of the encoders, against the speed](fst_fig10_error_per_metre.png)

Figure 10. Heading error per metre of travel: the gyro with a zero 0.05, 0.10 and 0.19 degrees per second off (the range of chapter 23), and the encoders with a side balance known to 0.16 and to 0.30 percent, with the effective track of 0.37 m. No measurement: the two formulas above.

At the speeds of the calibration the encoders are the better sensor of a slow turn as soon as the balance is known to a few tenths of a percent, and the gyro is the better sensor of a fast one. Using each for what it does well is an old method. S24 (gyrodometry) joins a gyro and the odometry of a wheeled robot by taking the odometry most of the time and the gyro only in the short moments in which the two differ much. S25 shows that the complementary filter, which takes the low frequencies from one sensor and the high ones from the other, is the stationary Kalman filter for the problems in which one sensor drives the model and the other is the measurement. S26 gives the complementary filter with the bias of the gyro as a second state, on low-cost inertial units, and proves that it converges. The filter below has the form of S26; the gate, the limits and the numbers are own.

What the four papers, read in full on the printed pages, add, and where the design departs from them. S24 compares the two sensors interval by interval, on the change of heading in 0.1 s, and takes the gyro for that interval when they differ by more than a threshold, 0.125 degrees in its example: a wheel over a bump is seen within a tenth of a second. The gate of 24.2 is on the summed difference (0.5 degrees) and so sees a slip only when it has added up to 3.2 mm of one side; a gate on the difference per interval, as in S24, is the first thing to try if the floor shows slips that pass. On this base 0.125 degrees is about two counts of one side (one count is 0.058 degrees), so such a gate would work at the edge of what the encoders can tell. S24 does not estimate the drift of the gyro and does not correct what stays wrong in the odometry, the unequal diameters: this design does both, with the bias of 24.2 and the side balance of 24.3, and that part has no support in S24. Its result is for a robot with two driven wheels that do not skid. S25 gives the reason for the form of the filter: for white noise on both measures the complementary filter of the first order with time constant sigma_v / sigma_w is the stationary Kalman filter. Its example of the second order is position and velocity from an acceleration, not a heading and a bias, and its gains obey a squared = 2 b (damping 0.707); the gains of 24.2 obey k1 squared = 4 k2 (damping 1) and are not taken from it: they are a choice, and nothing here says that they are the best ones for the noise of this base. S26 is the source of the second state. Its appendix A writes the filter for one axis, dx/dt = y_u - b + kP (y_x - x) and db/dt = -kI (y_x - x), and that is the filter of 24.2 with kP = k1 and kI = k2, the gyro as y_u and the heading of the encoders as y_x. S26 proves that the error and the error of the bias go to zero for every pair of positive gains; its linear error system has the polynomial s squared + kP s + kI, the one of 24.2. Its experiments ran with kP = 1 and kI = 0.3 at 25 and 50 Hz with Euler steps; the 1.0 and 0.25 at 50 Hz of 24.2 were chosen before the paper was read and are next to them. S26 takes the reference as right at low frequencies. Here the reference is the heading of the encoders, which has a steady error for as long as the balance in use is not the one of the rover: the filter then puts that error into the bias and follows the encoders (24.2, what the filter cannot see). That case, the gate, the limit of the bias and the drop are outside S26. S27 says what can be known at all: from turns seen by a second sensor, the two radii over the distance of the wheels are found, so the ratio of the radii of the two sides, and the track is not. That is the case here: the side balance is that ratio less 1, the gyro is the second sensor, and the track W enters 24.3 only as a scale. S27 also asks wheel rotations that are not multiples of each other, and proves that a run and its reverse give the same information; a leg forward and a leg backward are such a pair, and what separates the two unknowns of 24.3 is that one grows with the travel and the other with the time, which is outside S27, where the second sensor has no error of that kind. None of the four has a travel per count that differs between forward and backward (the second reading of 23.3), and none is about a vehicle that steers by skidding.

### 24.2 The filter (M17, own derivation)

![The fused heading: the gyro for the fast changes, the encoders for the slow ones](fst_fusion_blocks.svg)

Figure 11. The fused heading of one hold. b is the side balance of the terrain in use.

Let h be the heading of the hold, g the rate of the gyro less its zero at rest, c the bias found so far, and h_e the heading of the encoders: the sum of ((1 + b) x step right - step left) / W. Every 20 ms, with the time step dt:

- h goes on by (g - c) x dt;
- the difference d = h_e - h is taken;
- h goes on by k1 x d x dt, and c by -k2 x d x dt.

If the gyro reads the true rate plus an error e, the error of the heading x = h - true heading follows dx/dt = (e - c) - k1 x and dc/dt = k2 x (the encoders taken as true), so d2x/dt2 + k1 dx/dt + k2 x = 0 around c = e: a system of the second order, as the hold of chapter 15 but in the time. With k1 = 2 w and k2 = w squared it is critically damped with natural frequency w. From a start with c = 0, x(t) = e x t x exp(-w t): the error of the heading is largest at t = 1 / w, where it is e / (2.718 w), and then goes to zero; c goes to e. The bias is found and the heading comes back. The two lines of the filter are the one-axis filter of appendix A of S26 with kP = k1 and kI = k2, which S26 proves stable for every pair of positive gains.

The choice: w = 0.5 rad/s, so k1 = 1.0 per second and k2 = 0.25 per second squared. With e = 0.10 degrees per second the heading is never wrong by more than 0.074 degrees (0.14 with 0.19); after 10 s the bias is found within 4 percent. A faster filter would follow the counts too closely: one count of one side is 0.058 degrees of heading of the encoders, and at 0.05 m/s a side gives 2.7 counts per step. A slower one would leave more of the error of the zero in the first metre. Above 0.20 m/s the encoders are not used at all (the fourth limit below).

Five limits protect it.

- The gate. When d is beyond 0.5 degrees the encoders and the gyro disagree by more than an error of the zero can make in the time the filter needs (0.5 degrees is seven times the largest d that 0.10 degrees per second gives): a wheel has slipped, or the rover was pushed. The heading of the encoders then starts again from h, nothing is corrected in that step and the event is counted. This is the rule of S24, the same way round: there too the gyro is taken in the moments in which the two differ. S24 looks at the difference in each interval of 0.1 s (threshold of its example: 0.125 degrees); here it is the summed one. A slip smaller than the gate is taken for a turn: 0.5 degrees is 3.2 mm of travel of one side.
- The bias found stays within 0.25 degrees per second: the largest error of the zero in the records is 0.19 (reading 1 of 23.3). The encoders cannot talk the hold out of a gyro that reads a true, steady turn faster than that.
- A bias that stays at its limit. After 2 s there without a break, or when d passes the gate while the bias is at its limit, the encoders are dropped for the rest of the hold. The two sensors then disagree steadily by more than 0.25 degrees per second, and the hold cannot tell why: a balance in use that is not the one of the rover, a zero of the gyro off by more than 0.25 degrees per second, or both by less (a zero 0.19 off with a balance 0.30 percent off, on the side where the two add, drops at 0.20 m/s: table below). At the drop the heading is put to the sum of the gyro alone, which the filter keeps beside its own, and the bias to zero. This is a choice. When the cause is the balance, the encoders were wrong for the whole hold and had led the heading away with them: put to the gyro alone, the hold sees that turn (2.4 to 2.6 degrees in the probe of the second review) and steers the rover back; left as it was, the rover would go on straight on a line that much off with a heading that reads zero. When the cause is the zero, the fused heading was the right one and the gyro alone is wrong by the zero times the time; but from the drop on the hold has only the gyro, so it is wrong by that zero in any case, as before this filter existed.
- The encoders are used only for set-points up to 0.20 m/s. Per metre a zero 0.10 degrees per second off costs 0.5 degrees at 0.20 m/s and less above it, which is what a balance 0.30 percent off costs at every speed (figure 10): above 0.20 m/s the gyro alone is the better sensor, and on a long fast run the encoders would do harm (10 m at 0.50 m/s with a balance 0.3 percent off: 4.6 degrees by the encoders, 2.0 by a gyro with a zero 0.10 off).
- The encoders are used only when the side balance of the terrain in use is known to 0.30 percent or better from at least two cycles that agree (24.3). Without a balance the encoders of this rover would say that it turns by 2.8 degrees per metre when it goes straight (1.8 percent over 0.37 m), far worse than the gyro; 0.30 percent is 0.46 degrees per metre, what a zero 0.10 degrees per second off gives at 0.22 m/s.

What the filter cannot see. A balance in use that is wrong by a share d makes the two sensors disagree by d x v / W. Below 0.25 degrees per second that is exactly what an error of the zero looks like: the bias takes it, and the rover follows its encoders, turning by d / W per metre (1.55 degrees per metre for 1 percent). The limit is 3.2 percent at 0.05 m/s and 0.8 percent at 0.20 m/s; above it the encoders are dropped, but only after time and travel: 7.7 s and 0.38 m for 4.2 percent at 0.05 m/s, 8.2 s and 0.82 m for 2.0 percent at 0.10 m/s, 8.1 s and 1.62 m for 1.0 percent at 0.20 m/s, which is therefore not dropped in a run of 1 m (model of the third review, zero exact). The rover has turned by then by 0.6 to 5.2 degrees over errors of the balance up to 5 percent, and by up to 8.1 with a zero 0.19 degrees per second off; the hold then steers it back (the two rows of the table below are two cases, not the range). In a leg of a cycle the heading can read beyond 5 degrees after the drop, and the cycle then ends with result 30. Within a hold nothing more can be done with these two sensors; a cycle at 0.30 m/s or more stops the use of a balance that is more than 0.30 percent from what it finds (24.3).

The bias is found again in every hold, from zero: the zero at rest is taken just before each motion, and the records do not show that the error in motion is the same from one leg to the next (chapter 23.3). The effective track W enters as a scale of the heading of the encoders only: with a wrong W the two sensors disagree on the size of a turn, not on whether the rover turns, so the line is kept all the same (table below, rows with a track of 0.30 and 0.45 m).

![Model of 1 m at 0.05 m/s with a zero of the gyro 0.10 degrees per second off](fst_fig12_fused_model.png)

Figure 12. Model only, no run: the hold of chapter 15 and the filter above stepped every 20 ms on a rover with a side balance of -1.8 percent, known, and an error of the zero of the gyro of 0.10 degrees per second while it moves. Panel a: true heading of the rover with the gyro alone and with the fused heading. Panel b: the bias found.

| Speed, m/s | Travel, m | Error of the zero, degrees per second | True track, m | Error of the balance | Heading at the end, gyro alone, degrees | Fused, degrees | Largest in the run, fused, degrees | Encoders at the end |
|---|---|---|---|---|---|---|---|---|
| 0.05 | 1 | 0.10 | 0.37 | 0 | -1.82 | 0.00 | 0.05 | used |
| 0.05 | 1 | -0.19 | 0.37 | 0 | 3.45 | 0.00 | 0.08 | used |
| 0.10 | 1 | 0.10 | 0.37 | 0 | -0.91 | -0.02 | 0.07 | used |
| 0.20 | 1 | 0.10 | 0.37 | 0 | -0.46 | -0.06 | 0.08 | used |
| 0.30 | 1 | 0.10 | 0.37 | 0 | -0.31 | -0.31 | 0.31 | not used (speed) |
| 0.50 | 1 | 0.10 | 0.37 | 0 | -0.18 | -0.18 | 0.18 | not used (speed) |
| 0.05 | 1 | 0.10 | 0.30 | 0 | -1.86 | 0.00 | 0.06 | used |
| 0.05 | 1 | 0.10 | 0.45 | 0 | -1.77 | 0.00 | 0.04 | used |
| 0.05 | 1 | 0.10 | 0.37 | 0.30 % | -1.82 | -0.43 | 0.43 | used |
| 0.05 | 1 | 0 | 0.37 | 0.30 % | 0.00 | -0.43 | 0.43 | used |
| 0.05 | 3 | 0 | 0.37 | 1.0 % | 0.00 | -4.65 | 4.65 | used: not seen |
| 0.20 | 3 | 0 | 0.37 | 1.0 % | 0.00 | 0.09 | 2.36 | dropped |
| 0.05 | 3 | 0 | 0.37 | 4.2 % | 0.00 | 0.01 | 1.41 | dropped |
| 0.05 | 3 | 0.26 | 0.37 | 0 | -15.56 | -15.58 | 15.58 | dropped |
| 0.20 | 3 | 0.19 | 0.37 | 0.30 % | -2.84 | -1.40 | 1.40 | used |
| 0.20 | 3 | 0.19 | 0.37 | -0.30 % | -2.84 | -2.98 | 2.98 | dropped |
| 0.50 | 10 | 0.10 | 0.37 | 0.30 % | -2.00 | -2.00 | 2.00 | not used (speed) |

The table is `fst_fusion_model.csv`, written by the recorded-data analysis. The rows with an error of the balance are the cost: with a true zero and a balance 0.30 percent off, the fused heading is worse than the gyro alone, and with 1 percent off at 0.05 m/s the rover ends 4.65 degrees off its line after 3 m with nothing seen. The balance has to be right, which is why the firmware asks two cycles that agree before it uses one (24.3) and why a cycle is to be run again after anything that changes the rover or the floor. The two rows dropped for a wrong balance end on their line: the heading put to the gyro alone brings the rover back. The row with a zero 0.26 degrees per second off is dropped with a right balance and ends as the gyro alone does: beyond the limit of the bias the filter gives nothing. The two rows with a zero 0.19 off and a balance 0.30 percent off, both within what is allowed, show how little room the limit leaves: on one side the fused heading halves the error, on the other the encoders are dropped. The limit of 0.25 rests on six legs (23.4) and is to be set again after the floor.

### 24.3 The side balance, found by a cycle (M18, own derivation)

In a leg the turn of the rover is seen twice. The gyro gives G = turn + e x T, with T the time of the leg. The encoders give turn = (dR - dL) / W + b x dR / W. So for each leg

b x dR / W + e x T = G - (dR - dL) / W.

The leg forward and the leg backward have the same T and opposite dR: two equations, two unknowns, and a determinant that is never zero for a cycle. They are solved exactly at the end of every completed cycle. This is the two-way idea of S1, where the square path is run both ways so that two errors that would cancel in one sense show apart in the other; here the two senses are forward and backward on one line, and the reference is the gyro of the base in place of the tape. S27 finds the parameters of the odometry, the two radii and the distance of the wheels, together with those of a second sensor that sees the motion of the robot, from any path; there the second sensor is a range finder, here it is the rate gyro, and its own error is one of the unknowns.

G is the sum of the gyro over the hold of the leg, taken with the mean of the zero of the rest before and of the rest after the leg, so that a zero that moved steadily across the leg costs nothing. dL and dR are the travels of the two sides over the same hold.

How sure the balance is. The solution is exact when e is the same in the two legs. When it differs by de between them, the balance is wrong by W x de x T / (2 D), with D the length of a leg: the time of a leg is what counts. The firmware takes 0.10 degrees per second for the error of the zero of each leg (the six legs of chapter 23: root mean square 0.083) and gives the balance the uncertainty W x 0.10 degrees per second x root(T1 squared + T2 squared) / (dR1 - dR2), never below 0.05 percent.

| Speed of the cycle, m/s | Time of a leg of 1 m, s | Uncertainty of the balance from one cycle, rounded up as it is stored | Cycles that agree before the balance is used |
|---|---|---|---|
| 0.05 | 20.0 | 0.92 % | does not count |
| 0.10 | 10.0 | 0.46 % | does not count |
| 0.15 | 6.7 | 0.31 % | does not count |
| 0.30 | 3.3 | 0.17 % | 2, within 0.30 % of each other (0.12 %) |
| 0.50 | 2.0 | 0.11 % | 2, within 0.30 % of each other (0.08 %) |

So the balance is found where the gyro is good, in the short legs of the fast cycles, and is used where the gyro is poor, in the long legs of the slow ones. This is the order in which the cycles are to be run: two at 0.30 m/s first. The three cycles of chapter 23, run at 0.05 m/s, would each have given 0.91 percent (0.92 as stored): not counted, and rightly, as their values (-1.67, -1.62, -0.49 percent) show.

This uncertainty is a sum on the time and the travel of the cycle, with a figure for the error of the zero that rests on six legs (23.4). It is not a measure, and it says nothing of a cycle that went wrong in a way the sum does not know: a slip smaller than the gate, a floor that changes along the lane. So it is used for two things only: to say which cycles count (0.30 percent or better: with legs of 1 m the cycles at 0.30 and 0.50 m/s, in whose legs the encoders are not used, so that the balance is never found with its own help), and to weigh the cycles that agree. Whether two cycles agree is not asked of it. They agree when their values are within 0.30 percent of each other, a fixed distance, the limit of use. The second review showed why: with a distance of three uncertainties a cycle at 0.05 m/s agreed with anything up to 2.75 percent away, and a slow cycle with one fast cycle gone wrong made a pair that the firmware used. By the sum, two good cycles at 0.30 m/s are more than 0.30 percent apart about one time in five (their difference has an uncertainty of 0.23 percent); a third cycle then decides.

A balance is used when it is known to 0.30 percent and at least two cycles that count agree on it. The values of cycles that agree are weighed by one over the square of their uncertainty; the uncertainty of the result is the one of the weights together, held at half the distance between the two or more (cycles that agree less are trusted less), and the count of the cycles goes up. A value more than 0.30 percent from the stored one takes its place as the value of one cycle: the rover or the floor changed, or one of the two cycles was wrong, and the next cycle decides; until then the balance is not used. The 0.30 percent is a distance between two values found, each with its own error, and not a distance from the truth. With the uncertainty of one cycle at 0.30 m/s (0.16 percent), for a settled balance: a move of 0.30 percent is stopped by 50 cycles in 100, of 0.40 by 73, of 0.50 by 89, of 0.60 by 97; one cycle gone wrong and one good cycle off by its own uncertainty give a used balance 0.38 percent from the truth (0.22 when the good cycle finds the truth); and a settled balance that has not moved is thrown away by 6 good cycles in 100 at 0.30 m/s, and found again by the next two (all of it: model and probes of the third review). So a balance within about 0.5 percent of the true one can be in use: 0.8 degrees per metre. Nothing is stored by a cycle in which the fused heading counted a slip, by one that finds an error of the zero beyond 0.30 degrees per second (three times the figure above: such a cycle is taken as a bad one), by one that finds a balance beyond 5 percent, by a dry run, or by a cycle too slow to count. The balance is per terrain, as the rest of the calibration, and is kept in the record with the count of its cycles (BJ-FRS-SPD-020, SPD-028, SPD-030).

One balance is kept for both directions and for every speed. If reading 2 of 23.3 is the true one, this model is wrong. The balance found is then the same at every speed (the mean of the two directions: -1.53 percent for the values of 23.3), and what shows it is the error of the zero found, which grows with the speed of the cycle (24.5, item 1). The fused cycles then end about 1 degree off their line, too little to read on the floor.

### 24.4 What the firmware does, and what it gives

| Function | How it is used | What it gives |
|---|---|---|
| The fused heading in every hold (BJ-FRS-SPD-029) | on at power-on; command 160 with `cmd` 5 switches it off and 6 on; kept through an emergency; in force in a hold up to 0.20 m/s on a terrain whose balance is known from two cycles | a rover that does not leave its line by the error of the zero of its gyro, at the speeds where that error costs most |
| The side balance of each terrain (SPD-028, SPD-030) | found at the end of every completed cycle; line 1025 says what was found and what is stored | the base measures the difference between its sides by itself, with no tape |
| The record of a leg (line 1021) | new fields: heading at the end of the hold, the same by the gyro alone, bias found, slips counted, whether the encoders were used or used and then dropped | the two sensors can be compared leg by leg from the lines of the base, which chapter 23 could not do |
| Line 1019 and line 1022 | new fields: fusion on, encoders used or dropped, bias, slips, balance, its uncertainty and the cycles behind it | the host sees whether the fused heading is in force and how well the balance is known |

Tested on the host only: the filter and the solution by themselves (FT-H36, FT-H37), the machine HEADING on a simulated rover with a true heading, an unequal right side and a gyro with an error of its zero in motion (FT-H38), and whole cycles on that rover (FT-H39). In those tests a cycle at 0.30 m/s finds a balance of -1.8 percent within 0.06 percent, a second one makes it used, and a cycle at 0.05 m/s then keeps the rover within 0.3 degrees of its line where the gyro alone lets it turn by more than 1.5 degrees; with a stored balance 4.2 percent off the encoders are dropped in the hold, which then steers the rover back; one 1 percent off is not seen by the hold and is found by the next cycle at 0.30 m/s.

### 24.5 Limits, and what the floor must show

Nothing of this chapter has run on the rover. The model takes the encoders as true: on the floor a wheel slips, the two sides are tied by the ground (chapter 13: a commanded difference was only partly achieved), and only the front wheel of each side is read. What must be measured, with the owner at the rover (BJ-FTP-001, FT-B24):

1. Cycles at 0.30 m/s on the hard floor until the balance is used, two at least, and two at 0.50 m/s: whether the values of the cycles agree within 0.30 percent (which is also the check of the 0.10 degrees per second of 24.3), and with the -1.6 to -1.9 percent of chapter 23; and whether the error of the zero that the cycles find changes with their speed, judged on means: the mean at 0.50 m/s less the mean at 0.05 m/s. With one balance it does not depend on the speed of the cycle; with a travel per count that differs between forward and backward (reading 2 of 23.3) it grows with it: -0.03, -0.18 and -0.30 degrees per second for the values of 23.3 (probe of the second review), a difference of -0.27 between 0.50 and 0.05 m/s. Single values cannot be compared: with an error of the zero that differs from leg to leg by the 0.10 degrees per second of 24.3 they are almost never within 0.08 of each other, while the difference of the two means, from two cycles at 0.50 and six at 0.05 m/s, has a spread of 0.06 (third review); so the rule is a difference within 0.13. This check needs no reading on the floor.
2. Cycles at 0.05 m/s with the fused heading on and off (command 160 with 6 and 5), alternated on the same day, the rover put on a line and read on the floor against two fixed marks before and after each: whether the turn of chapter 23 is gone. This is the test of the fused heading against the gyro alone. It does not tell reading 1 from reading 2 of 23.3 (about 1 degree at the end of a cycle): items 1 and 5 do. And it does not show a stored balance that is wrong: the error of the encoders goes with the travel, so the leg backward takes back what the leg forward put in (third review: 13.8 degrees and 343 mm after a leg forward of 3 m with a balance 3 percent off, 0.00 degrees at the end of the cycle). For that, runs one way are read at their end: 1 m and 3 m at 0.05 m/s and 1 m at 0.20 m/s.
3. The same at 0.10 and 0.15 m/s; the fields `gy`, `th` and `gb` of line 1021 of every leg, to see how large the error of the zero in motion is and whether it is steady within a leg.
4. Whether the gate of 0.5 degrees is met on the hard floor with no slip (field `ge`), and what a second terrain does.
5. Whether the balance is the same forward and backward: cycles at two speeds give two pairs of equations with different times, from which a balance per direction can be told. A measure of the balance with no gyro says it directly, and the owner will make it (word of 2026-12-11 R035) in a corridor of 3 m, as two runs one way: the rover drives by itself, the turn is read on the floor from two marks, and for each direction the balance is (W x turn - (dR - dL)) / dR (BJ-FTP-001, FT-B24, step f).
6. A run above 0.20 m/s and one of 3 m at 0.05 m/s: that the encoders are not used in the first, and what the second does to the line.

Open, for the owner: the bias is found again in every hold from zero; if the floor shows that the error in motion is steady, it can be kept from one hold to the next. The rests of a cycle are still needed for the zero of the gyro and for the solution of 24.3; with the fused heading an error of that zero no longer turns the rover, so the rests could be made shorter after the floor has confirmed it.

## 25. The new functions on the floor (2026-12-11): evidence

Asked by the owner at R048: everything of the trial of the new functions in a chapter of evidence. The functions are the fused heading and the side balance of chapter 24 (commit 371b475) and the gains of the hold by the speed of 15.1 (commit 0135a09, WV 0.96 BJ 0.9.5). Every number is read from a record of the day in the folder `evidence`; the names of the records are in the test report, chapters 33 and 34. Nothing here is a model.

### 25.1 Conditions, and how the floor was read

Hard floor (planks), terrain 0, input 3, legs of 1 m, the USB cable trailing from the rover to the host, the owner at the rover. Gains of the wheel regulators 20, 500, 0 until R038 and 20, 2000, 0 from R039. Firmware 371b475 flashed at R037, 0135a09 at R043.

The floor is read by the owner on a tape line: the distance of the rover from the line at two points 250 mm apart, front and back, in millimetres. The turn is the difference of the two over 250 mm and the side shift their mean. He starts every run with the wheels on the line. A reading good to 2 mm is good to 0.5 degrees; the line itself may be off by about 3 mm over 2 m (his word). No reading was taken with an instrument.

### 25.2 The side balance found by the base (FT-B24, steps a and b)

Before the first cycle no balance was stored (`bq` 255, `bn` 0). Eight cycles, wheel gain 500:

| Speed | Balance found per cycle, percent | Error of the zero found per cycle, degrees per second | Result |
|---|---|---|---|
| 0.30 m/s | -1.432, -2.460, -2.223, -1.837 | 0.078, -0.016, -0.280, 0.072 | stored, replaced, agrees (in use), replaced |
| 0.50 m/s | -1.878, -1.663, -1.421, -1.549 | 0.453, -0.184, 0.221, 0.234 | refused for the zero, then three that agree |

Stored at the end: -1.560 percent from four cycles, in use. The values of one speed spread by 1.03 percent at 0.30 m/s (standard deviation 0.45) and 0.46 at 0.50 m/s (0.19); the base says an uncertainty of 0.16 and 0.11 for each. The errors of the zero span 0.73 degrees per second, against the 0.10 on which that uncertainty rests (24.3). Step (b) fails on its rule that no cycle is refused for the zero. The owner saw the rover skid and twist at the stops at 0.50 m/s: the stop of a leg is sharp. On the floor after the cycles at 0.30 m/s: parallel to the line, about 40 mm to the right; after those at 0.50 m/s: 3.9 degrees to the right, 58 mm to the left.

### 25.3 The hold at 0.05 m/s with 371b475: it acts, the wheels do not follow

Asked by the owner after two cycles that ended 2.3 degrees to the left and 30 mm to the right of the line, both times: why the base, which knows that it turns, does not correct while it moves. The records had the heading at the end of a leg only; the tool was given a trace (line 1019 five times a second, line 1010 with the counts).

![The heading of the hold in motion, and what the hold asks against what the sides give](fst_fig13_hold_in_motion.png)

Figure 13. Left: heading of the hold during 1 m forward at 0.05 m/s with the fused heading, 371b475 (gains of the hold as in chapter 15) and 0135a09 (twice), wheel gain 2000 in both. Right: 371b475, the difference of speed between the sides that the hold asks (dashed) and the one the counts show (points), windows of 2.5 s, with the wheel integral gain at 500 and at 2000. Drawn by the recorded-data analysis.

With the wheel gain at 500 the hold asks 5.5 percent between the sides in the first 2.5 s and gets 1.1; in the last window it asks 0.9 and gets 2.6. The outputs to the motors creep for the whole leg (left from 19.9 down to 14.5, right from 23.7 up to 26.4): each leg starts from the feed-forward of the map, 21.8 and 23.1, where the sides need about 15 and 26, and the whole steering correction is an error of 1.2 mm/s per side, which an integral gain of 500 turns into 0.6 units of output per second. With 2000 the sides come to what is asked within 2.5 to 5 s. The hold was then seen to start its integral term from the table at 470 where it later needed about 90 to 160: the table had been learned with the gyro alone and the slow wheels.

### 25.4 The gains of the hold by the speed (FT-B25)

Runs one way of 1 m at 0.05 m/s, dry, wheel gain 2000; the rover is read where it stops.

| Build | Heading used | Peak of the heading of the hold | At the end: fused, gyro alone | Floor |
|---|---|---|---|---|
| 371b475 | fused | 1.08 degrees at 14.1 s | 0.69, 1.14 | not read |
| 371b475 | gyro alone | 1.35 at 10.7 s | -, 0.14 | 0.7 degrees right, 5.5 mm right |
| 0135a09 | fused | 0.61 at 6.5 s | 0.41, -1.41 | parallel, 3 mm left |
| 0135a09 | gyro alone | 0.68 at 13.6 s | -, -0.32 | 1.1 degrees left, 17.5 mm left |

With the gains twice as large the peak of the fused run is 0.61 degrees against 1.08, the root mean square after the first 0.3 m 0.35 against 0.71, the correction is never at its limit and the heading does not swing. With the gyro alone the heading goes from +0.6 to -0.6 degrees in the last 8 s, with the correction between -90 and 861.

The floor against the two headings, 0135a09: with the fused heading the rover ends on its line, where the fused heading says 0.4 degrees to the left and the gyro alone 1.4 to the right; with the gyro alone it ends 1.1 degrees to the left, where the gyro says 0.3 to the right. In both the gyro is 1.4 degrees off after 20 s, 0.07 degrees per second read to the right with the rover going straight; the fused run found a bias of -0.100. This is the first time the fused heading is seen to keep a line that the gyro alone does not, on one run of each.

### 25.5 Cycles that learn, 0135a09, fused, 0.05 m/s

Two cycles, not dry, read after each (the second launched about 30 s after the first ended, on the word of the owner, so that he could read and put the rover back).

| | Cycle 1 | Cycle 2 |
|---|---|---|
| Table of the correction at 0.05 m/s, forward | 470 to 287 | 287 to 218 |
| Backward | 253 to 202 | 202 to 198 |
| Peak of the heading of the hold, leg forward and leg backward | 0.67, -0.49 degrees | 0.45, 0.43 |
| Sum of the fused headings of the two legs | +0.04 | -0.11 |
| Floor after the cycle | 1.1 degrees right, 7.5 mm left | 1.1 degrees right, 9.5 mm left |

From the second cycle the heading of the hold stays within 0.45 degrees in both legs. The same kind of cycle on 371b475 with the wheel gain at 500 ended 2.3 degrees and 30 mm off. The turn that stays, 1.1 degrees, is the same both times and is not in the headings of the two holds. Seen by the owner in every cycle of the day: at the far end the rover is shifted but parallel to the line; back at the start it is crooked.

### 25.6 The leg backward alone

The tool was given a run of one direction alone (`--straight`). Two runs of 1 m backward at 0.05 m/s, 0135a09, fused, wheel gain 2000:

| Run | Travel by the counts | Fused heading at the end | Bias found at the end | Floor |
|---|---|---|---|---|
| 1 | 1005 mm | -0.06 degrees (peak +0.54 at 3 s) | -0.063 degrees per second | to the right of the line, 5 mm front, 9 mm back: 0.9 degrees to the left |
| 2 | 1005 mm | -0.26 (peak -0.33) | -0.032 | to the right of the line, 11 mm front, 16 mm back: 1.1 degrees to the left |

The owner said where the rover stood in both runs (R050: it had gone over the line, a drift to the right) and how he reads (R053: the rover always stands with the line against the outside of the wheels of its right side). To the right of the line with the back further out than the front, the nose points to the left: a turn to the left of 0.9 and 1.1 degrees. Revision 0.27.0 of this study took the two runs as turns to the right; that was an error of reading, settled on the floor in 25.9. The base reads the leg backward as straight within 0.3 degrees and the floor has it 0.9 to 1.1 degrees off: the base does not see the turn of the leg backward.

### 25.7 What the evidence says

1. The hold corrects in motion. With 371b475 at 0.05 m/s what it asked did not reach the wheels in time (25.3); with the wheel gain at 2000 and the gains of the hold twice as large it keeps its heading within about half a degree (25.4, 25.5).
2. Forward, at 0.05 m/s, the fused heading keeps the line on the floor and the gyro alone does not (25.4). The gyro read 0.07 to 0.10 degrees per second to the right with the rover going straight forward.
3. Backward the fused heading does not keep the line with the one stored balance of -1.560 percent: 0.9 and 1.1 degrees to the left over 1 m with the base reading 0.1 and 0.3 (25.6). The balance of the motion backward is more negative than the one of the motion forward: with -2.3 percent given backward and -1.8 forward both directions end parallel to the line (25.9). Revision 0.27.0 gave here about -1.0 percent backward, from the turn taken with the wrong sign; that value is withdrawn. This is the second reading of 23.3, on which the design of chapter 24 did not rest; 24.3 says that with it the base finds a value between the two and the fused cycles end about 1 degree off their line. Found: -1.560, and 1.1 degrees.
4. The balance of each leg of the day taken with the gyro as true (figure 15, 25.10). At 0.50 m/s forward -1.55 percent (4 legs, standard deviation 0.41) and backward -2.25 (0.59); at 0.30 m/s -2.09 (0.65) and -2.30 (0.38); at 0.05 m/s -2.04 (10 legs, 0.72) and -1.46 (6, 0.39). At the two fast speeds the leg backward is the more negative, as the floor now has it: revision 0.27.0 set this item against item 3 and left it open; it was item 3 that was wrong. At 0.05 m/s the order is the other way round and does not agree with the floor.
5. The uncertainty the base says of a balance is too small by a factor of 2 to 3 (25.2).
6. The gyro alone is not the same from run to run: summed from line 1001 it reads +1.9 and -0.9 degrees in the two runs backward where the floor has -0.9 and -1.1 (that sum is good to about 0.5 degrees against the one of the base). The error of the encoders has the same sign and about the same size in every run of a direction; the one of the gyro has not.

### 25.8 What follows, by the words of the owner

- The side balance is kept apart for forward and backward (R046), and found by the base from its sensors, not from readings on the floor (R047).
- A leg of a calibration cycle ends with a deceleration of 1 s in place of a dead stop, for speeds above 0.20 m/s; every other stop stays as it is (R047, R048).
- His idea of a calibration of the sensors by steps of 90 degrees led by the display (R045): it would give the scale of the gyro in a turn, which nothing measures today; the error seen here appears in motion and steps at rest do not see it. Not decided.

Not known when this was written (25.10 says what the legs of the day give): how the base can find two balances from a cycle, which gives it two equations, when the error of the zero of the gyro is a third unknown (23.3); whether the balance of a direction changes with the speed; where the 0.07 to 0.10 degrees per second of the gyro in motion come from; the answer of the rover to the correction at 0.05 m/s (the 1.6 of chapter 13 is from 0.10 m/s). Not done: steps (c) to (f) of FT-B24; a factor on the gains above 2; any run on another terrain.

### 25.9 The two balances given by the host (FT-B26, 4a6b0c5, WV 0.96 BJ 0.9.6)

First step of the decision of R046 (FW-D-074): the host gives the fused heading one balance for the motion forward and one for the motion backward (command 160 with 7; BJ-FRS-001, SPD-031). Flashed at R052. Given: -1.8 percent forward and -2.3 backward. The -2.3 is the value of the fast legs backward of item 4 of 25.7; the -1.8 comes from the run forward of 25.4, where with -1.560 the fused heading ended at 0.41 degrees on a floor read as parallel. Runs of 1 m at 0.05 m/s, fused, wheel gains 20, 2000, 0; the two runs of one direction with `--straight`, the cycle not dry. One run of each.

| Run | Travel by the counts | Heading of the hold: largest, at the end | Floor, read by the owner |
|---|---|---|---|
| Backward alone | 1004 mm | 0.72 degrees (at 3.7 s), -0.12 | parallel to the line; 5 mm front, 5 mm back, to the right |
| Forward alone | 1013 mm | 0.33, 0.02 | parallel; about 2 mm front and back |
| Cycle, leg forward | 1002 mm | 0.53, 0.24 | parallel at the far end, about 2 mm to the left |
| Cycle, leg backward | 1002 mm | 0.41, -0.10 | parallel at the start, about 2 mm to the right of where it left |

The correction was never at its limit and no slip was counted. In the cycle the gyro alone read 1.68 degrees over the leg forward and -1.79 over the leg backward, with the rover parallel to the line at both ends.

![The hold with the two balances given, and the turn read on the floor with one balance and with two](fst_fig14_two_balances.png)

Figure 14. Left: heading of the hold in the four legs of the table above (4a6b0c5, balances given -1.8 percent forward and -2.3 backward). Right: the turn of the rover at the end of a run, read by the owner on the floor as the difference of two points 250 mm apart, without its sign; grey, the one balance found by the base, -1.56 percent (0135a09: one run forward, two backward, two cycles; 25.4 to 25.6); blue, the two balances given (4a6b0c5: one run each). A reading good to 2 mm is good to 0.5 degrees. Drawn by the recorded-data analysis.

With one balance the run backward ended 0.9 and 1.1 degrees off and each cycle 1.1; with the two given the owner reads no turn in any of the three. FT-B26 asks every run twice: it is not complete. Not reconciled: the two cycles of 25.5 were read as to the left of the line with the back further out, which is a turn to the right, where the runs backward alone turned to the left; the side of those two readings was not asked again after the owner said how he reads (R053). At R055 and R056 he said it in full: left means that the rover moved away from the line, right that it went onto it, and the distances are from the edge of the line on the side of the lane to the outer edge of the right wheels. That is how the two readings were written: they stand as read, and what is not reconciled is the rover, not the reading. The size, 1.1 degrees, is the same, and it is gone.

### 25.10 What the legs of the day give with the gyro as true, against the floor

The two values of 25.9 are now known from the floor, so any way for the base to find them can be checked against them. One way is in the records already: the balance that makes the turn of a leg by the counts equal to its turn by the gyro alone, b = (gyro x track - (right - left)) / right, with the track of the firmware (0.37 m), for each leg of the cycles and one-way runs of the day (the tables of legs of 371b475 and 0135a09).

![The balance of each leg with the gyro taken as true, by speed and direction, against the two values of the floor](fst_fig15_balance_per_leg.png)

Figure 15. One point for each leg, the bar the mean of the legs of a speed and direction, n under each. Dashed: the balances given by hand with which the floor was parallel (25.9), -1.8 percent forward and -2.3 backward. Legs at 0.05 m/s: the four dry cycles and the two one-way runs of 371b475, the two one-way runs and the two cycles of 0135a09; at 0.30 and 0.50 m/s: the four cycles of each of 25.2. Drawn by the recorded-data analysis.

| Legs | Forward: mean, standard deviation, n | Backward | Floor |
|---|---|---|---|
| 0.30 m/s | -2.09 percent, 0.75, 4 | -2.30, 0.44, 4 | |
| 0.50 m/s | -1.55, 0.47, 4 | -2.25, 0.68, 4 | |
| 0.30 and 0.50 m/s together | -1.82, 0.65, 8 | -2.27, 0.53, 8 | -1.8 forward, -2.3 backward |
| 0.05 m/s | -2.04, 10 | -1.46, 6 | |

(The standard deviations of this table are of a sample; item 4 of 25.7 gives those of the whole, which are smaller.)

Read: the eight fast legs of a direction, with the gyro taken as true and no account of the error of its zero, give -1.82 and -2.27 percent where the floor has -1.8 and -2.3. One leg is good to about 0.6 percent, so a mean of eight to about 0.2: the agreement to 0.03 is better than the legs can promise and may be chance. The legs at 0.05 m/s do not give the values of the floor: over 20 s an error of the zero of the gyro of 0.07 to 0.10 degrees per second (25.4) is 1.4 to 2 degrees, where a leg of 2 to 3.5 s at the fast speeds takes 0.14 to 0.35. So the base may find the balance of each direction from its fast legs, a mean over several cycles for each direction; not from slow legs. The fast legs of the day end with the dead stop at which the rover skids (25.2), which is in their spread. Not shown: that the balance of a direction is the same at 0.05 and at 0.30 to 0.50 m/s; the floor at 0.05 m/s was parallel with values taken from the fast legs, on one run of each.

### 25.11 The second step, by the words of the owner (R054, FW-D-075)

- The deceleration of 1 s at the end of a leg of a calibration is for speeds of 0.20 m/s and above.
- The base finds the two balances by itself; the two values of 25.9 are not put into it. They are the result that its way of finding them must reach, and what it is tuned against.
- The command that gives two balances by hand stays, and its values stay volatile; a command of its own writes them in place of the stored ones.
- Rule of acceptance on the floor, for now: the two values found by the base within 0.3 percent of -1.8 and -2.3, and a cycle at 0.05 m/s that ends parallel.

## 26. The base finds the two balances; the start and the stop of a fast leg (evening of 2026-12-11): evidence

Asked by the owner on 2026-12-12 at R003. The chapter gives what was run between R061 and R086 of 2026-12-11 on three builds (7419288, WV 0.96 BJ 0.9.7; 9586dc4, 0.9.8; a67ffa0, 0.9.9), what the records and the floor say, the method of each change, and the sources that bear on it. Every number is from a record named here; the figures and the table of the legs are drawn by the recorded-data analysis (Annex B).

### 26.1 Conditions, and how the floor was read

Hard floor, terrain 0, input 3, legs of 1 m, the rover started with the outer edge of its right wheels on a line, every run with `out_and_back.py --trace`. The owner read the floor in millimetres at two points 250 mm apart (2 mm is 0.5 degrees), as he said at R055 and R056 (25.9). A rule was added at R066, on his objection: a reading of the floor is asked only after one leg or after the one cycle of a run. After a run of several cycles the errors of all its legs are summed and cannot be given to one leg or direction; such a run gives only what the base recorded.

Each change of the evening was one question, one change of the firmware, one run, and two answers side by side: the record of the base and the word of the owner. Where the two were not both there, it is said.

### 26.2 The start of a fast leg (FW-D-076, FW-D-077)

At R063 the owner saw the rover start a leg at 0.30 m/s with a sprint and then slow down. The record of that kind of start is the grey line of figure 16: with the set-point given in one step and the integral gain of the wheel regulators at 2000 (the value of power-on), the mean speed of the two sides reaches 0.444 m/s 0.26 s after the start, 48 percent above the 0.30 m/s asked. With the gain at 500 (the value of all the floor runs before that day) the largest speed is 0.355 m/s; the owner at R064: much better. At 0.50 m/s a step with the gain at 500 still reaches 0.604 m/s. Visible wheel spin is attributed to the faster fixed-I2000 floor trials in the operator clarification for this public edition; runs below 0.20 m/s are not labelled as slipping.

![The speed in the first 1.5 s of a leg, with the set-point given in one step and with a ramp of 1 s](fst_fig16_start.png)

Figure 16. Mean of the windowed speeds of the two sides (line 1010) against the time of the board, one run each. Left, 0.30 m/s: step with the integral gain at 2000 and at 500 (7419288), ramp of 1 s with the gain by the speed (9586dc4). Right, 0.50 m/s: step with the gain at 500 (first leg of the cycles of R065, 7419288), ramp of 1 s (9586dc4 and a67ffa0, which do not differ at the start). Dotted: the speed asked.

Two changes followed, both by his words.

The integral gain by the speed (FW-D-076, SPD-033). The gain of power-on, with which the slow runs were made, is four times the one the fast runs had been made with, and at 0.30 m/s it gives the sprint of figure 16. The firmware now takes the integral gain of command 2 whole up to 0.075 m/s, times 0.075 m/s over the set-point from there to 0.30 m/s, and a quarter of it above: 2000, 1500 at 0.10 m/s, 1000 at 0.15, 750 at 0.20, 500 from 0.30. A gain that follows the operating point is a gain schedule (S10, section 8.5, where the example is a vehicle whose steering gains are set for its forward speed). The sum of the regulator is left as it is when the gain changes, so the output does not jump.

The ramp at the start (FW-D-077, SPD-024). In a leg of a calibration at 0.20 m/s or more the set-points rise from 0.04 m/s to the speed of the point in 1 s. With the ramp at the end this is the trapezoidal profile of motion control: constant acceleration, coast, constant deceleration (S28, section 9.2.2.2). Wheel slip from an acceleration too high is one of the errors of odometry that are not systematic (S1, section 2: slippage due to over-acceleration), so a leg from which a balance is taken should not begin with one.

| Start | Build | Largest mean speed | When |
|---|---|---|---|
| 0.30 m/s, step, gain 2000 | 7419288 | 0.444 m/s | 0.26 s |
| 0.30 m/s, step, gain 500 | 7419288 | 0.355 m/s | 0.46 s |
| 0.30 m/s, ramp, gain by the speed | 9586dc4 | 0.338 m/s | 1.02 s |
| 0.50 m/s, step, gain 500 | 7419288 | 0.604 m/s | 0.51 s |
| 0.50 m/s, ramp, gain by the speed | 9586dc4 | 0.553 m/s | 1.18 s |
| 0.50 m/s, ramp, gain by the speed | a67ffa0 | 0.558 m/s | 1.17 s |

Read: with the ramp the speed follows the set-point up and passes it at the end of the rise by 0.04 m/s at 0.30 m/s and by 0.05 to 0.06 m/s at 0.50 m/s (13 and 11 percent), then settles. The owner, R075 and R082: started well. The overshoot at the end of the rise is left as it is; the profile of S28 has a jump of the acceleration there, which an S-curve (S28, 9.2.2.3) would smooth, and that was not tried.

### 26.3 The stop of a fast leg: by the time, then by the travel left (FW-D-078; method M19)

7419288 and 9586dc4 ended a fast leg with a ramp that was a line in time: from the place where the travel left was half the speed times 1 s, the set-points went down by the speed per second, and went to zero at the place of the stop if that came first. At 0.50 m/s it came first. In the run of R074 on 9586dc4 the place of the stop was reached 0.6 s into the ramp, with the rover still at 0.166 m/s; the set-points went to zero in one step, the regulators answered with a negative output, and the rover ran 1.5 mm past the place and then came back 13.2 mm (figure 17, purple). The record of the leg says a roll-out of -11 mm; the owner saw a small step. One of the four legs forward of R065 on 7419288 has the same (-12 mm).

Why the place came first: the rover runs behind a falling set-point (figure 17, right: both runs are above the dashed law at every travel left), so in the time of the ramp it travels more than the half of the speed times 1 s that a ramp in time counts on. A ramp in time is open loop in the one thing that matters at a stop, the place.

M19, own derivation. A body that decelerates at a constant a from a speed v comes to rest in v squared over 2 a. Turned round: with a travel d left to the place of the stop, the speed from which a constant deceleration a ends exactly there is the square root of 2 a d. The firmware of a67ffa0 gives that as the set-point at every step of 20 ms, with a the speed of the leg over 1 s (the same deceleration as before: 0.5 m/s2 at 0.50 m/s, 0.3 at 0.30), not above the speed of the leg and not below 0.04 m/s, and zero at the place. The ramp begins where it did, at half the speed times 1 s of travel left, where the law gives the speed of the leg. The set-point is now a function of where the rover is: a rover that is late gets a lower set-point, and the last step to zero is from 0.04 m/s whatever happened before. This is the deceleration phase of the trapezoidal profile of S28 written against the position in place of the time; S28 gives it against time, and the form against position is derived here.

![The stop of a leg at 0.50 m/s with the ramp by the time and by the travel left](fst_fig17_stop.png)

Figure 17. The two runs one way at 0.50 m/s, lines 1010. Left: speed against time. Middle: travel less the travel at which the set-points went to zero. Right: speed against the travel left to that place; dashed, the law of a67ffa0. Purple: ramp by the time (9586dc4, R074). Blue: by the travel left (a67ffa0, R080).

| Stop at 0.50 m/s | By the time (9586dc4) | By the travel left (a67ffa0) |
|---|---|---|
| Speed where the place of the stop was reached | 0.166 m/s | 0.034 m/s |
| Travel after that, back | 13.2 mm | 0.0 mm |
| Roll-out in the record of the leg | -11 mm | 2 mm |
| Travel of the leg at rest | 989 mm | 1003 mm |
| Time of the leg | 2666 ms | 3038 ms |
| Lines 1001 with a speed below zero after the stop | 3 (-0.18 m/s) | 0 |
| The owner | a small step back (R075) | aligned, the motion good; a small step forward at the end (R082) |

The small step forward is in the record too: at 2.80 s the rover is almost at rest about 6 mm before the place, with the set-points at 0.04 m/s; the outputs rise and it covers the last millimetres by 3.00 s. At 0.04 m/s the drive is at the edge of what moves the rover (chapter 11), so it stops just short and is pulled over. The owner accepts it as it is. In the four cycles of R083 on a67ffa0 the eight legs rest at 1000 or 1001 mm with a roll-out of 0 or 1 mm and last 3006 to 3039 ms.

### 26.4 The two side balances found by the base, against the floor

The floor gave the two balances on the afternoon of 2026-12-11: with -1.8 percent forward and -2.3 backward given by hand the rover ran parallel in both directions (25.9). By the word of the owner (FW-D-075) those two are not put into the base: they are what its own way of finding them must reach, within 0.3 percent. The base takes the balance of a leg as the one that makes the turn of the leg by the counts equal to its turn by the gyro (24.3, 25.10), counts only legs at 0.30 and 0.50 m/s, and keeps the mean of the legs of each direction, the last eight at most.

![The side balance of every leg of the evening, by direction](fst_fig18_leg_balances.png)

Figure 18. One point for each leg (line 1025), a bar at the mean of each group. Orange: 7419288, start in one step and ramp at the end by the time. Blue: a67ffa0, ramp at the start and ramp at the end by the travel left. Open: legs at 0.05 m/s, which the base does not count (one of the two forward has no value: the encoders restarted in it, 26.6). Dashed: the balance of the floor; shaded: 0.3 percent on either side of it.

| Legs | Build | Forward: mean, deviation, n | Backward: mean, deviation, n |
|---|---|---|---|
| 0.30 m/s (R061, R062) | 7419288 | -1.953 percent, 0.805, 4 | -2.393, 0.787, 4 |
| 0.50 m/s (R065) | 7419288 | -0.911, 0.646, 4 | -2.291, 0.524, 4 |
| 0.50 m/s (R083) | a67ffa0 | -2.110, 0.702, 4 | -2.593, 0.349, 4 |
| 0.05 m/s, not counted (R067, R086) | both | -1.860, 1 leg | -2.081, 0.253, 2 |
| The floor (25.9) | | -1.8 | -2.3 |

| Stored by the base after | Forward | Backward | Legs behind each | From the floor |
|---|---|---|---|---|
| the four cycles at 0.30 m/s (R062) | -1.953 percent | -2.394 | 4 | 0.15, 0.09 |
| the four at 0.50 m/s on 7419288 (R065) | -1.432 | -2.342 | 8 | 0.37, 0.04 |
| the four at 0.50 m/s on a67ffa0 (R083) | -1.685 | -2.435 | 8 | 0.12, 0.14 |

Read. With the start in one step the four legs forward at 0.50 m/s read about 1 percent less than every other group (-0.911 against -1.95 to -2.11), and the value stored went outside the bound (0.37). With the two ramps the same legs read -2.110, and both stored values are inside it. The legs backward did not have that gap. A start with a skid is the likely cause (26.2; S1 on slip by over-acceleration), but it is not proven: between the run of R065 and the one of R083 three things changed together (the ramp at the start, the gain below 0.30 m/s, the ramp at the end), and they were not tried one by one.

The method has no reference outside the rover. S1 calibrates the same two quantities (the ratio of the wheel diameters and the wheelbase) from the absolute position of the robot measured against two walls at the start and at the end of a square path (its section 3.1); S27 from a laser scanner. Here the gyro stands in for that reference over the 2 to 4 s of a fast leg, where its drift is small against the turn that 1 percent of balance gives (25.10); the line on the floor read by the owner is the outside check that this stand-in is good enough.

### 26.5 How far one leg can be trusted

The legs of one group differ among themselves by 0.35 to 0.80 percent (sample deviations of the table above). Taking the two groups of a67ffa0 together the deviation of one leg is 0.554 percent. If the legs are independent and have no common error, the mean of n legs is good to 0.554 over the square root of n:

| Legs in the mean | Good to | Inside 0.3 percent of the true value |
|---|---|---|
| 4 | 0.277 percent | 72 times in 100 |
| 8 | 0.196 | 87 |
| 16 | 0.138 | 97 |

So a stored value within 0.3 percent of the floor with eight legs is what one should see most times, not every time; the 0.12 and 0.14 of R083 do not prove more than that. Once eight legs are behind a value the base gives each new leg a weight of one eighth (seen in the record: -1.432 with a leg of -2.838 gives -1.608), which in the long run is a mean with a deviation of 0.554 times the square root of 1 over 15, 0.143 percent. What a balance wrong by 0.3 percent costs: 0.3 percent of the travel over the track of 0.37 m, 0.46 degrees per metre, 2 mm between the two points on the floor.

Not known: why single legs differ by so much. One leg of 1 m at 0.50 m/s lasts 3 s and turns the gyro by about 3 degrees for 2 percent of balance; an error of 0.3 degrees in that turn is 0.2 percent. The floor, the tyres and the zero of the gyro in motion (23.3) are all candidates and were not separated.

### 26.6 The cycle at 0.05 m/s with the balances the base found

The rule of FW-D-075 has a second half: with the balances found by the base, a cycle at 0.05 m/s ends parallel. It was run twice, each time with nothing given by the host.

| Run | Balances in use | Hold at the rest, forward and backward | Gyro alone | The owner |
|---|---|---|---|---|
| R067, 7419288 | -1.432, -2.342 percent | 0.19, 0.07 degrees | -0.67, -0.63 degrees | on the line at the far end; back at the start parallel, about 3 mm to the left (R068) |
| R086, a67ffa0 | -1.685, -2.435 | -0.02, 0.04 | 1.44, -0.89 | "Perfetto" (R087) |

![The heading of the hold and of the gyro alone in the cycle at 0.05 m/s of R086](fst_fig19_slow_cycle.png)

Figure 19. The cycle of R086 on a67ffa0. Blue: the heading of the hold (field `th` of line 1019), which below 0.20 m/s is the encoders with the side balance joined with the gyro (chapter 24). Grey: the gyro alone, the rate of line 1001 less the zero of the hold, summed over the time of the host (it ends at 1.24 and -1.13 degrees; the base, which sums at its own rate, records 1.44 and -0.89). Dotted: where the encoders restarted.

Read. At 0.05 m/s a leg lasts 20 s, and in that time the gyro alone walks off by more than a degree in a direction that changes from leg to leg, while the floor says the rover is straight. The hold stays within 0.40 degrees in both legs. This is the case chapter 24 was built for, and it is the reason the hold uses the encoders at low speed.

The restart of the encoders in the leg forward (16.3 s into the hold; the record of the leg says `slips` 1) was not a wheel that slipped. The counts of the two sides rise evenly around it, and in the 6 s before it the bias found by the filter grows steadily (0.093, 0.126, 0.172 degrees per second): the two sensors moved apart slowly until they differed by more than 0.5 degrees, and the encoders started again from the heading, as SPD-029 says. S24 joins a gyro and odometry by a rule of the same kind, a threshold on the difference of their rates in a sampling interval, to catch a bump that the wheels count and the gyro does not; here the rule was tripped by the slow drift of the gyro, which is the other way round. Whether a gate of 0.5 degrees fits a leg of 20 s with a zero that moves by 0.07 degrees per second is open (26.9).

### 26.7 The calibration read while the base is latched (FW-D-079)

After a power cycle the base is latched until a rearm. On a67ffa0 command 161 was then not answered (24 commands, none answered), and the code showed more: the record of the flash was read only at the first rearm, so a base that started latched had the factory calibration in memory until then. In the build 45935e9, which keeps the name WV 0.96 BJ 0.9.9 on the word of the owner, the record is read at start and commands 161 and 166 are answered while latched. On the board, with no rearm: command 161 answered in 27 ms with -1685 and -2435 parts per hundred thousand, 8 legs each, the values stored at R085 and found again after the power cycle of R001.

### 26.8 What the evidence says

1. The base finds the two balances by itself to within the 0.3 percent asked, from eight legs of 1 m at 0.50 m/s with a ramp at each end: -1.685 and -2.435 percent against -1.8 and -2.3 from the floor. One run of four cycles.
2. With those two values and nothing given by the host a cycle at 0.05 m/s ends parallel, by the record (0.04 degrees or less at the rest) and by the owner. Two runs, on two builds, with two pairs of values.
3. A start in one step at 0.30 m/s and above overshoots by 18 to 48 percent, and at 0.50 m/s the legs forward that began so gave a balance about 1 percent off. A ramp of 1 s and a quarter of the integral gain bring the overshoot to 11 to 13 percent at the end of the rise.
4. A ramp at the end that is a line in time lets the rover reach the place of the stop too fast (0.166 m/s) and be carried back 11 to 13 mm. A ramp by the travel left brings it there at 0.034 m/s with no travel back. One run one way and four cycles.
5. The gyro alone is not a reference over 20 s: it reads 0.6 to 1.4 degrees where the floor is straight. Over the 3 s of a fast leg it is the reference the balances are found with.

### 26.9 Limits, and what is open

- Every result is one or two runs on one floor, one rover, one evening, one state of the battery (11.2 to 11.4 V). No other terrain was run.
- The three changes between the runs of R065 and R083 were not separated, so which of them moved the legs forward at 0.50 m/s is not known.
- The run one way at 0.30 m/s was made on 9586dc4 only, not on a67ffa0; the four cycles of R083 show the stops of a67ffa0 at 0.50 m/s only.
- The spread of the legs (26.5) is not explained. More legs, or legs of more than 1 m, would say whether it falls as the square root of the count.
- The overshoot at the end of the rise and the stop just short of the place at 0.04 m/s are left as they are.
- The gate of 0.5 degrees and the limit of the bias in a slow leg; the name `slips` for a slow disagreement of the sensors.
- The builds a67ffa0 and 45935e9 carry one name; line 1011 tells them apart by the commit.
- The legs at 0.05 m/s are not counted by the base, and in the evening the three that have a value were close to the floor (-1.860 forward; -2.260 and -1.902 backward). Three legs; in 25.10 the slow legs of the day did not give the values of the floor. Not concluded.

### 26.10 The sources, and what each bears on

| What was done | Source | What the source says, and how far it carries |
|---|---|---|
| The two sides have different travel per count, found and compensated | S1, sections 2 and 3; S27 | The ratio of the wheel diameters and the wheelbase are the two dominant systematic errors of a differential drive, constant over long periods, and worth an occasional calibration. Both sources calibrate against a reference outside the robot; this work uses the gyro over a short leg and checks on a line |
| A balance for each direction of motion | none found | S1 runs its path in both senses of rotation to separate two errors, not to find a value per direction. The difference between forward and backward here is a measured fact of this rover (25.9), with no source behind it |
| Legs with a skid kept out of the measure, by a ramp | S1, section 2 | Wheel slippage by over-acceleration is listed among the non-systematic errors of odometry |
| Constant acceleration at the start, constant deceleration at the end | S28, 9.2.2.2 | The trapezoidal profile, common in motor control and the fastest under limits of speed and acceleration. The form against position (M19) is derived here |
| The integral gain of the wheel regulators by the speed | S10, 8.5 and figure 8.13; 11.4 | Gain scheduling, with a vehicle whose gains follow its forward speed as the example. The windup of 11.4 is the kin of what was seen at the stop: an integral term that goes on acting after the set-point has changed |
| Encoders and gyro joined, the encoders dropped when the two disagree | S24; S25, S26 (chapter 24) | S24 switches to the gyro when the rates differ by more than a threshold. The filter of chapter 24 is a complementary filter with a bias state |
| The gyro alone not trusted over 20 s | S6, S14, S16 (chapter 14) | The zero of a low-cost gyro moves in time and is found again at rest; over a slow leg it is not constant |

## Annex A. Every run

The table of every run is `fst_runs.csv` beside this document (15 runs: travel of the counts per side at the nominal travel per count, travel by tape, side shifts, zero of the gyro before and after, change of heading, curvature by both measures, supply); `fst_bins.csv` holds the 485 bins of the wrong deduction of chapter 13. They retain the analysis outputs from the original capture records. The manual floor readings are identified per acquisition in the table.

## Annex B. Figure methods and public evidence

Figures 1 to 6 use the recorded travel, output and curvature tables in this directory. Figures 8 and 9 use the three cycles tabulated in `fst_fusion_cycles.csv`. Figures 10 and 12 are analytical models, not physical measurements; their tables are in `fst_fusion_model.csv`. Figures 13 to 15 compare the logged heading, side balance and manual floor readings described in chapter 25. Figures 16 to 19 compare the starts, stops, balances and slow cycle of chapter 26; `fst_evening_legs.csv` preserves all 28 leg summaries. The state-machine and signal-chain drawings are design diagrams.

The companion [motion article](https://alepistella.github.io/blackjack/blog/13-driving-straight/) links the recorded wheel and nine-axis replay, packet excerpts and calculation methods. Its downloadable JSON files preserve the numerical channels with relative time. The full capture archive remains the source of the analysis tables; the public replay and tables are the selected evidence distributed with this edition.
