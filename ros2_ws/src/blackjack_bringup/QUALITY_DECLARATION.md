# Quality declaration of `blackjack_bringup`

This document declares the quality of the package `blackjack_bringup`, version 0.9.0, against the requirements of REP 2004 (package quality categories). Date of the declaration: 2026-11-30.

## Claim

The package claims **Quality Level 4**.

It claims no more because REP 2004 asks for a stable version, 1.0.0 or above, from Level 3 upwards, and this version is 0.9.0. Version 1.0.0 is released after the test of the rover on the floor (BJ-SRS-ODO-016). The table below tells, requirement by requirement, what the package does today and the highest level whose text it satisfies, so that the claim can be raised by evidence and not by intention.

What separates the package from Level 3 today: the stable version, the pull requests enforced on the main branch, and the launch on Windows, which is not tested. What would still separate it from Level 2: several of its dependencies declare no quality level.

## Requirements of REP 2004

| # | Subject | State of the package | Satisfies the text of |
|---|---|---|---|
| 1.i | Version scheme | semantic versioning, the same number in the manifest and in the change log | Level 1 |
| 1.ii | Version stability | 0.9.0: not a stable version | Level 4 only |
| 1.iii | Public interface declared | the launch file with its four arguments, the parameter file, the lists of what the gateway exposes (BJ-SRM-001 chapter 13) | Level 1 |
| 1.iv | Stability of the interface | policy written in BJ-SRM-001 chapter 13: from 1.0.0 no breaking change inside a ROS distribution without a major version; below 1.0.0 a minor version may change the interface, and the change is recorded | Level 1 from 1.0.0 |
| 1.v | Binary interface | no compiled code in the package | not applicable |
| 2.i | Change requests | until this release the changes were committed on the main branch by the one maintainer, each with the quality gate passed. `CONTRIBUTING.md` states the rule from this release on: every change through a pull request. The rule is not yet enforced by a protection of the branch | not yet Level 3 |
| 2.ii | Origin of the contributions | Developer Certificate of Origin: a `Signed-off-by` line on every commit from 2026-11-29; the continuous integration refuses a pull request with a commit that lacks it | Level 1 |
| 2.iii | Peer review | one maintainer: no second reviewer. Not asked below Level 1 | Level 2 |
| 2.iv | Continuous integration | workflow `gate` at every push and pull request: quality gate of the host, every test on ROS 2 in the test image, tests on Windows | Level 2 |
| 2.v | Documentation of a change | a change of an argument, of a parameter or of the lists of the gateway is recorded in BJ-ICD-001 and in the change log | Level 1 |
| 3.i | Documentation of each feature | the package README (arguments); BJ-SRM-001 chapters 9 and 14; container and host in BJ-ICD-001 chapter 8 | Level 1 |
| 3.ii | Documentation of the public interface | as above; the parameters in BJ-SRM-001 chapter 6 | Level 1 |
| 3.iii | Licence | Apache-2.0; the SPDX line of every file is checked by the gate | Level 1 |
| 3.iv | Copyright | stated in every file; one author | Level 1 |
| 3.v | Quality declaration | this file, linked from the README of the package. No central list of packages has been asked to review it | Level 2 |
| 4.i | Tests of the features | system tests of the whole launch against the simulated base: every node active, frames, fused odometry that follows a command, gateway on its port, options `fusion` and `gateway` off, one signal that stops everything, health check. Tests of the deployment files: container, lists of the gateway against BJ-ICD-001, inputs of the fusion | Level 2 |
| 4.ii | Tests of the public interface | the four arguments and the parameter file are used by those tests | Level 2 |
| 4.iii | Coverage | one launch file and one parameter file; both are executed by the system tests. No count of lines | Level 3 |
| 4.iv | Performance | none | Level 2 |
| 4.v | Style and static analysis | the launch file is checked by ruff, flake8 with the ROS 2 rules and the gate | Level 2 |
| 5.i | ROS dependencies | `blackjack_base`, `blackjack_description`; `launch_ros`, `robot_state_publisher` and `xacro`, which declare no level; as options of the launch file `robot_localization` and `imu_filter_madgwick` (no level declared) and `rosbridge_server` (Level 3). Table in BJ-SRM-001 chapter 15.2 | Level 3 |
| 5.iii | Other dependencies | the container engine of the board, outside the package | Level 3 |
| 6 | Platforms | every test on Ubuntu 24.04 amd64 (continuous integration) and on arm64 (the rover). Windows: the package builds and the launch file and the model are read without error (job `windows-ros`, seen on 2026-11-29); the system tests of the launch are not run on Windows | Linux launch tested; Windows build, model and launch-argument checks passed; full Windows launch not exercised |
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
