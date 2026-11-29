# Contributing

This repository holds the software and the documents of the Blackjack Rover. The rules below are the change control process of the project (REP 2004, change control).

## How a change enters

1. Every change is made on a branch and enters `main` through a change request (pull request). Nothing is committed on `main` directly.
2. The continuous integration runs on every change request: the quality gate of the host, the tests on ROS 2 in the test image of the container, the tests on Windows and the check of the sign-off. A change request is merged only when all pass.
3. A change of behaviour starts from the specification: the requirement in BJ-SRS-001 first, then the test that names it, then the code. A change of an interface is recorded in BJ-ICD-001.

## Before opening a change request

    bash ros2_ws/tools/quality_gate.sh
    sh ros2_ws/tools/run_ros_tests.sh     # needs Docker

Both must end with no failed step.

## Rules of the code

Construction rules: one class for each physical machine, every class a state machine with the common numbering of states, no instruction that waits, states and transitions declared in one file, a log line before a library call that may take time. Style: the ROS 2 style for Python and for C++, checked by the gate. Every source file carries its SPDX lines; the licence is Apache-2.0.

## Origin of the contributions

Every commit carries a `Signed-off-by` line, added with `git commit -s`. With it the author states the Developer Certificate of Origin, version 1.1 (https://developercertificate.org/): the work is the author's own, or the author has the right to submit it under the licence of the file. The continuous integration refuses a change request that holds a commit without it.

## Versions

Semantic versioning. Below 1.0.0 an interface may change between minor versions; from 1.0.0 the public API listed in BJ-SRM-001 changes only with a major version.
