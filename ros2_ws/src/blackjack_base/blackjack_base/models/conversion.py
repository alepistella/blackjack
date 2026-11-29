# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Conversion of the feedback line of the rover base to SI units.

Not a machine: a calculation with no memory. The factors are those of
BJ-ICD-001 chapter 4.2, taken from the ROS 2 driver of Waveshare for the same
base (archived source SRC-60) and checked against the bench record of
2026-11-27. A line that lacks a required field, or carries one that is not a
finite number, is not converted (BJ-SRS-LNK-011).
"""

import math
from typing import NamedTuple
from typing import Optional

REQUIRED_FIELDS = (
    'L', 'R', 'ax', 'ay', 'az', 'gx', 'gy', 'gz', 'mx', 'my', 'mz', 'odl', 'odr', 'v',
)  # fmt: skip

STANDARD_GRAVITY = 9.80665  # m/s^2


class FeedbackScales(NamedTuple):
    """Factors from the counts of the base to SI units."""

    metres_per_count: float = 0.01
    accel: float = STANDARD_GRAVITY / 8192.0  # m/s^2 per count
    gyro: float = math.pi / (16.4 * 180.0)  # rad/s per count
    mag: float = 0.15e-6  # T per count
    volts_per_count: float = 0.01


class Feedback(NamedTuple):
    """One feedback line in SI units."""

    left_speed_mps: float  # as reported by the base, steps of 0.19 m/s
    right_speed_mps: float
    left_counts: int
    right_counts: int
    left_travel_m: float
    right_travel_m: float
    acceleration: tuple  # x, y, z in m/s^2
    angular_rate: tuple  # x, y, z in rad/s
    magnetic_field: tuple  # x, y, z in T
    voltage: float  # V


def _is_number(value: object) -> bool:
    """Return True for an int or a float that is finite; a bool is not a number here."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def convert_feedback(line: dict, scales: FeedbackScales) -> Optional[Feedback]:
    """Return the line in SI units, or None when a required field is missing or not a number."""
    if not all(_is_number(line.get(field)) for field in REQUIRED_FIELDS):
        return None
    left_counts = int(line['odl'])
    right_counts = int(line['odr'])
    return Feedback(
        left_speed_mps=float(line['L']),
        right_speed_mps=float(line['R']),
        left_counts=left_counts,
        right_counts=right_counts,
        left_travel_m=left_counts * scales.metres_per_count,
        right_travel_m=right_counts * scales.metres_per_count,
        acceleration=tuple(line[k] * scales.accel for k in ('ax', 'ay', 'az')),
        angular_rate=tuple(line[k] * scales.gyro for k in ('gx', 'gy', 'gz')),
        magnetic_field=tuple(line[k] * scales.mag for k in ('mx', 'my', 'mz')),
        voltage=line['v'] * scales.volts_per_count,
    )
