# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Validation and limits of a velocity command.

Not a machine: calculations with no memory. A command is valid when its values
are finite and only linear x and angular z are different from zero
(BJ-SRS-DRV-004). A valid command is scaled by one common factor, so that the
body speeds and the speed of either track stay inside the limits and the
curvature asked is kept (BJ-SRS-DRV-003). The limits themselves are checked
against the hard limits when they are configured (BJ-SRS-DRV-012).
"""

import math
from typing import NamedTuple
from typing import Optional


class SpeedLimits(NamedTuple):
    """Limits of the commanded motion."""

    max_linear: float = 0.50  # m/s
    max_angular: float = 2.0  # rad/s
    max_track: float = 0.50  # m/s, speed of either track
    track_width: float = 0.172  # m


# Hard limits: no configuration may ask for more (BJ-SRS-DRV-012). Linear and
# track speed are the range of the base, 0.5 m/s per track. The angular one is
# what that range allows in a spin on the spot: 2 x 0.5 / 0.172 = 5.8 rad/s
# (D-132, bench of 2026-11-28: at 2.0 rad/s a track runs at 0.17 m/s, under the
# step of 0.19 m/s of the speed measure of the base, and the tracks jerk).
HARD_LIMITS = SpeedLimits(max_angular=5.8)


def validate_limits(limits: SpeedLimits) -> Optional[str]:
    """Return None when the limits can be used, or the reason why they are refused."""
    for name, value in limits._asdict().items():
        if not math.isfinite(value) or value <= 0.0:
            return '%s must be a positive number, got %r' % (name, value)
    for name in ('max_linear', 'max_angular', 'max_track'):
        if getattr(limits, name) > getattr(HARD_LIMITS, name):
            return '%s %.3f is above the hard limit %.3f' % (
                name,
                getattr(limits, name),
                getattr(HARD_LIMITS, name),
            )
    return None


def command_is_valid(
    linear_x: float,
    linear_y: float,
    linear_z: float,
    angular_x: float,
    angular_y: float,
    angular_z: float,
) -> bool:
    """Return True when the six values are finite and the command lies in the plane."""
    values = (linear_x, linear_y, linear_z, angular_x, angular_y, angular_z)
    if not all(math.isfinite(value) for value in values):
        return False
    return linear_y == 0.0 and linear_z == 0.0 and angular_x == 0.0 and angular_y == 0.0


def scale_command(linear: float, angular: float, limits: SpeedLimits) -> tuple:
    """Return (linear, angular) scaled by one factor to respect the three limits."""
    factor = 1.0
    if abs(linear) > limits.max_linear:
        factor = min(factor, limits.max_linear / abs(linear))
    if abs(angular) > limits.max_angular:
        factor = min(factor, limits.max_angular / abs(angular))
    track = abs(linear) + abs(angular) * limits.track_width / 2.0
    if track > limits.max_track:
        factor = min(factor, limits.max_track / track)
    if factor == 1.0:
        return (linear, angular)
    return (linear * factor, angular * factor)
