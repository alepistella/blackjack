# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Raw motion data of the base for one feedback line (BJ-SRS-ODO-001).

std_msgs/Header header
# Travel of each side since the power-up of the base, in metres and in counts.
float64 left_travel_m
float64 right_travel_m
int64 left_counts
int64 right_counts
# Speed of each side as the base reports it, m/s (steps of 0.19 m/s).
float32 left_speed_mps
float32 right_speed_mps
