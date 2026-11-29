#!/bin/bash
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Entry point of the Blackjack image: the ROS environment, then the command.
set -e
source /opt/ros/jazzy/setup.bash
source /opt/blackjack/setup.bash
exec "$@"
