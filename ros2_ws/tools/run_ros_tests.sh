#!/bin/sh
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Build the test image of the container from this workspace and run in it the
# tests that need ROS 2 (they are skipped by the gate on a host with no ROS).
# Run on a machine with Docker, from anywhere:
#     sh ros2_ws/tools/run_ros_tests.sh [log file] [pytest arguments]
# With no arguments every test of blackjack_base runs, with the coverage measured. The build and the run
# take minutes: start it in the background and read the log. The log ends
# with BUILD_EXIT and TEST_EXIT.
WS="$(cd "$(dirname "$0")/.." && pwd)"
LOG="${1:-/tmp/bj_ros_tests.log}"
[ $# -gt 0 ] && shift
cd "$WS" || exit 1
echo START > "$LOG"
docker build -q --target test -t blackjack/ros-test:0.1.0 -f docker/Dockerfile . >> "$LOG" 2>&1
echo BUILD_EXIT=$? >> "$LOG"
if [ $# -gt 0 ]; then
    docker run --rm blackjack/ros-test:0.1.0 python3 -m pytest -q -p no:cacheprovider \
        "$@" >> "$LOG" 2>&1
else
    # The whole run measures the coverage of the package, nodes included
    # (BJ-SDP-PRC-002): the table and its TOTAL line are in the log.
    docker run --rm blackjack/ros-test:0.1.0 python3 -m pytest -q -p no:cacheprovider \
        --cov=blackjack_base --cov-branch --cov-report=term \
        /ws/src/blackjack_base/test >> "$LOG" 2>&1
fi
echo TEST_EXIT=$? >> "$LOG"
