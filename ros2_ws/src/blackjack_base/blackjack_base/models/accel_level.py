# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Level reference of the accelerometer of the rover base.

Not a machine: a calculation with a small memory. At rest the accelerometer
reads gravity, so an offset cannot be told from a tilt: the reference is taken
when the rover is known to stand level, at the start and when the operator
asks (BJ-SRS-ODO-021), never by itself at later stops, where it would cancel a
real slope. From one window at rest it keeps the means of x and y, which are
subtracted from every reading, and the factor that brings the mean of z to
standard gravity. The memory is bounded: sums and extremes of one window.
"""

from typing import Optional

from .conversion import STANDARD_GRAVITY

Vector = tuple[float, float, float]
Z_TOLERANCE = 0.10  # of standard gravity


class AccelLevel:
    """Level reference: offsets of x and y, factor of z, and their use on a reading."""

    def __init__(
        self,
        window_s: float = 2.0,
        settle_s: float = 0.5,
        spread: float = 0.5,
        at_start: bool = True,
    ) -> None:
        if window_s <= 0.0 or settle_s < 0.0 or spread <= 0.0:
            raise ValueError('window and spread must be positive, settling not negative')
        self.window_s = window_s
        self.settle_s = settle_s
        self.spread = spread
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.factor_z = 1.0
        self.taken = 0
        self.refused = 0
        self.wanted = at_start
        self._news: Optional[str] = None
        self._rest_since: Optional[float] = None
        self._window_start: Optional[float] = None
        self._count = 0
        self._sum = [0.0, 0.0, 0.0]
        self._low = [0.0, 0.0, 0.0]
        self._high = [0.0, 0.0, 0.0]

    def request(self) -> None:
        """Ask for a new reference at the next complete window at rest."""
        self.wanted = True
        self._window_start = None

    def update(self, now: float, reading: Vector, at_rest: bool) -> Vector:
        """Take one reading with the time of its reception and return it referred to level."""
        if self.wanted:
            self._collect(now, reading, at_rest)
        return (
            reading[0] - self.offset_x,
            reading[1] - self.offset_y,
            reading[2] * self.factor_z,
        )

    def take_news(self) -> Optional[str]:
        """Return once the text of the last taking or refusal, for the log."""
        news, self._news = self._news, None
        return news

    def _collect(self, now: float, reading: Vector, at_rest: bool) -> None:
        """Add the reading to the window at rest and close the window when it is complete."""
        if not at_rest:
            self._rest_since = None
            self._window_start = None
            return
        if self._rest_since is None:
            self._rest_since = now
        if now - self._rest_since < self.settle_s:
            return
        if self._window_start is None:
            self._window_start = now
            self._count = 1
            self._sum = list(reading)
            self._low = list(reading)
            self._high = list(reading)
            return
        self._count += 1
        for axis in range(3):
            self._sum[axis] += reading[axis]
            self._low[axis] = min(self._low[axis], reading[axis])
            self._high[axis] = max(self._high[axis], reading[axis])
        if now - self._window_start >= self.window_s:
            self._close_window()
            self._window_start = None

    def _close_window(self) -> None:
        """Take the reference from the window, or refuse the window and wait for the next."""
        mean = [self._sum[axis] / self._count for axis in range(3)]
        steady = all(self._high[axis] - self._low[axis] <= self.spread for axis in range(3))
        upright = abs(mean[2] - STANDARD_GRAVITY) <= Z_TOLERANCE * STANDARD_GRAVITY
        if not (steady and upright):
            self.refused += 1
            self._news = 'level reference refused: mean x %.3f, y %.3f, z %.3f m/s^2, %s' % (
                mean[0],
                mean[1],
                mean[2],
                'readings not steady' if not steady else 'z too far from gravity',
            )
            return
        self.offset_x = mean[0]
        self.offset_y = mean[1]
        self.factor_z = STANDARD_GRAVITY / mean[2]
        self.taken += 1
        self.wanted = False
        self._news = 'level reference taken: offset x %.3f, y %.3f m/s^2, factor of z %.4f' % (
            self.offset_x,
            self.offset_y,
            self.factor_z,
        )
