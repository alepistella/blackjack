# Quality declaration of `blackjack_base`

This document declares the quality of the package `blackjack_base`, version 0.9.0, against the requirements of REP 2004 (package quality categories). Date of the declaration: 2026-11-29.

## Claim

The package claims **Quality Level 4**.

It claims no more because REP 2004 asks for a stable version, 1.0.0 or above, from Level 3 upwards, and this version is 0.9.0. Version 1.0.0 is released after the test of the rover on the floor (BJ-SRS-ODO-016). The table below tells, requirement by requirement, what the package does today and the highest level whose text it satisfies, so that the claim can be raised by evidence and not by intention.

What separates the package from Level 3 today: the stable version and the pull requests enforced on the main branch. What would still separate it from Level 2 after that: its dependencies `rclpy` and `tf2_ros` declare no quality level, and Level 2 does not admit that for a dependency that cannot be made optional.

## Requirements of REP 2004

| # | Subject | State of the package | Satisfies the text of |
|---|---|---|---|
| 1.i | Version scheme | semantic versioning, the same number in the manifest and in the change log | Level 1 |
| 1.ii | Version stability | 0.9.0: not a stable version | Level 4 only |
| 1.iii | Public interface declared | BJ-SRM-001 chapter 13: executables, node names, topics, services, parameters, exit status of the health check. The Python modules are not public | Level 1 |
| 1.iv | Stability of the interface | policy written in BJ-SRM-001 chapter 13: from 1.0.0 no breaking change inside a ROS distribution without a major version; below 1.0.0 a minor version may change the interface, and the change is recorded | Level 1 from 1.0.0 |
| 1.v | Binary interface | no compiled code in the package | not applicable |
| 2.i | Change requests | until this release the changes were committed on the main branch by the one maintainer, each with the quality gate passed. `CONTRIBUTING.md` states the rule from this release on: every change through a pull request. The rule is not yet enforced by a protection of the branch | not yet Level 3 |
| 2.ii | Origin of the contributions | Developer Certificate of Origin: a `Signed-off-by` line on every commit from 2026-11-29; the continuous integration refuses a pull request with a commit that lacks it | Level 1 |
| 2.iii | Peer review | one maintainer: no second reviewer. Not asked below Level 1 | Level 2 |
| 2.iv | Continuous integration | workflow `gate` at every push and pull request: quality gate of the host, every test on ROS 2 in the test image, tests on Windows | Level 2 |
| 2.v | Documentation of a change | a change of behaviour starts from the requirement in BJ-SRS-001, then the test, then the code; a change of an interface is recorded in BJ-ICD-001 (`CONTRIBUTING.md`) | Level 1 |
| 3.i | Documentation of each feature | BJ-SRM-001 chapter 14 lists the features; each is specified in a chapter of BJ-SRS-001 and described in BJ-SRM-001 and BJ-ICD-001 | Level 1 |
| 3.ii | Documentation of the public interface | BJ-SRM-001 chapters 5 and 6, generated from the running robot and checked by the gate; meaning and units in BJ-ICD-001 chapter 3. No pages generated from the docstrings yet | Level 2 |
| 3.iii | Licence | Apache-2.0; the SPDX line of every file is checked by the gate | Level 1 |
| 3.iv | Copyright | stated in every file; one author | Level 1 |
| 3.v | Quality declaration | this file, linked from the README of the package. No central list of packages has been asked to review it | Level 2 |
| 4.i | Tests of the features | every feature has system tests on ROS 2 against the simulated base, listed for each feature in BJ-SRM-001 chapter 14. 139 of the 156 requirements have an automatic test that names them; the others are verified by inspection, analysis or a bench procedure, as BJ-SRS-001 says for each | Level 2 |
| 4.ii | Tests of the public interface | topics, services, parameters and lifecycle are exercised by the system tests (`test_ros_*`) | Level 2 |
| 4.iii | Coverage | lines and branches. On the host a floor for every folder that holds no ROS code (90 % of lines, 80 % of branches; 100 % for the modules written after the specification), checked by the gate. In the test image the whole package is measured, nodes included, and the table is in the log of every run of the continuous integration. Measured on 2026-11-29 on the rover computer, 236 tests: 92 % of lines and branches together. The safety logic of the sketch is at 100 % of lines and branches | Level 2 |
| 4.iv | Performance | no performance test. Rates and time limits are requirements with their own tests (command at 10 Hz, stop within 100 ms, time-outs) | Level 2 |
| 4.v | Style and static analysis | ruff format, flake8 with the ROS 2 rules, mypy; all enforced by the gate at every change | Level 1 |
| 5.i | ROS dependencies | message packages of Level 1; `rclpy` and `tf2_ros`, which declare no level. Table in BJ-SRM-001 chapter 15.2 | Level 3 |
| 5.iii | Other dependencies | `python3-msgpack`, from the distribution of Ubuntu: it encodes the messages for the router of the board and is used only on the path to the real hardware | Level 3 |
| 6 | Platforms | Ubuntu 24.04 on arm64 (the rover) and on amd64 (continuous integration): every test. Windows: the tests of the machines and of the models run at every change (job `windows`); the tests of the Linux devices are not collected there. With ROS 2 Jazzy on Windows (job `windows-ros`, RoboStack build): the package builds and the tests of the nodes pass against the simulated base, 158 tests, seen on 2026-11-29; there the nodes of the tests start without the type description service, because the client library ended at times with an access violation in it. Not run on Windows: the tests of the Linux devices (serial port, joystick, lamp, bench terminal) and the system tests of the gamepad and of the whole launch | Level 2, the Linux devices of the rover apart |
| 7 | Security | `SECURITY.md` at the root of the repository: private report, acknowledgement in 7 days, assessment in 30, correction or written reason in 90 | Level 2 |

## What is not claimed

No conformity to a functional safety standard. The safety analysis of the software is BJ-HAZ-001 (hazard analysis and software FMEA); its accepted risks are listed there. The package has been verified on the stand, with the tracks off the ground: not yet on the floor.

## How to check this declaration

| Statement | Where to look |
|---|---|
| Tests and their results | workflow `gate` of the repository, at every change; `ros2_ws/tools/quality_gate.sh` and `ros2_ws/tools/run_ros_tests.sh` to repeat them |
| Requirement to test | `docs/engineering/TRACE_MATRIX.md`, generated by `ros2_ws/tools/bj_trace.py` |
| Features and their tests | BJ-SRM-001 chapter 14, generated |
| Dependencies and platforms | BJ-SRM-001 chapter 15 |
| Anomalies found and their closure | BJ-ANM-001 |
