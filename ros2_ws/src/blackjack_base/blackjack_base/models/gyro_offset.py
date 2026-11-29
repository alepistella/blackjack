# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Offset of the gyroscope of the rover base, estimated while the rover is at rest.

Not a machine: a calculation with a small memory. At rest the gyroscope reports
a constant rate (bench record of 2026-11-28: 0.0058 rad/s on z, 20 degrees per
minute once integrated). The mean of the readings over a window at rest is
taken as the offset and subtracted from every reading (BJ-SRS-ODO-018); at
rest, what is left inside the noise seen in that window is published as zero
(BJ-SRS-ODO-020). A
window is refused when its readings spread too much, which is a rover moved by
hand, or when its mean is too large to be an offset, which is a steady
rotation. The memory is bounded: sums and extremes of one window, no list.
"""

from typing import Optional

Rate = tuple[float, float, float]
ZERO: Rate = (0.0, 0.0, 0.0)
CHANGE_WORTH_A_LINE = 0.005  # rad/s on one axis
SHARE_OF_A_NEW_WINDOW = 0.2  # of its difference from the estimate, after the first
BAND_FACTOR = 1.5  # times the largest departure from the mean in the accepted window


class GyroOffset:
    """Estimate of the offset of the three axes and its removal from a reading."""

    def __init__(
        self,
        window_s: float = 2.0,
        settle_s: float = 0.5,
        spread: float = 0.20,
        limit: float = 0.05,
        enabled: bool = True,
    ) -> None:
        if window_s <= 0.0 or settle_s < 0.0 or spread <= 0.0 or limit <= 0.0:
            raise ValueError('window, spread and limit must be positive, settling not negative')
        self.window_s = window_s
        self.settle_s = settle_s
        self.spread = spread
        self.limit = limit
        self.enabled = enabled
        self.offset: Rate = ZERO
        self.band: Rate = ZERO  # at rest a rate inside it is noise (BJ-SRS-ODO-020)
        self.accepted = 0
        self.rejected = 0
        self._told: Optional[Rate] = None
        self._rest_since: Optional[float] = None
        self._window_start: Optional[float] = None
        self._count = 0
        self._sum = [0.0, 0.0, 0.0]
        self._low = [0.0, 0.0, 0.0]
        self._high = [0.0, 0.0, 0.0]

    def update(self, now: float, rate: Rate, at_rest: bool) -> Rate:
        """Take one reading with the time of its reception and return it without the offset."""
        if self.enabled:
            self._collect(now, rate, at_rest)
        corrected = [rate[axis] - self.offset[axis] for axis in range(3)]
        if self.enabled and at_rest and self.accepted > 0:
            for axis in range(3):
                if abs(corrected[axis]) <= self.band[axis]:
                    corrected[axis] = 0.0
        return (corrected[0], corrected[1], corrected[2])

    def take_change(self) -> Optional[Rate]:
        """Return the estimate once when it is new or has changed enough for a log line."""
        if self.accepted == 0:
            return None
        told = self._told
        if told is not None and all(
            abs(self.offset[axis] - told[axis]) <= CHANGE_WORTH_A_LINE for axis in range(3)
        ):
            return None
        self._told = self.offset
        return self.offset

    def _collect(self, now: float, rate: Rate, at_rest: bool) -> None:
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
            self._open_window(now, rate)
            return
        self._count += 1
        for axis in range(3):
            self._sum[axis] += rate[axis]
            self._low[axis] = min(self._low[axis], rate[axis])
            self._high[axis] = max(self._high[axis], rate[axis])
        if now - self._window_start >= self.window_s:
            self._close_window()
            self._window_start = None

    def _open_window(self, now: float, rate: Rate) -> None:
        """Start a window with its first reading."""
        self._window_start = now
        self._count = 1
        self._sum = list(rate)
        self._low = list(rate)
        self._high = list(rate)

    def _close_window(self) -> None:
        """Accept the mean of the window as the offset, or refuse the window."""
        mean = [self._sum[axis] / self._count for axis in range(3)]
        steady = all(self._high[axis] - self._low[axis] <= self.spread for axis in range(3))
        small = all(abs(mean[axis]) <= self.limit for axis in range(3))
        if steady and small:
            share = 1.0 if self.accepted == 0 else SHARE_OF_A_NEW_WINDOW
            new = [
                self.offset[axis] + share * (mean[axis] - self.offset[axis]) for axis in range(3)
            ]
            self.offset = (new[0], new[1], new[2])
            band = [
                BAND_FACTOR * max(self._high[axis] - mean[axis], mean[axis] - self._low[axis])
                for axis in range(3)
            ]
            self.band = (band[0], band[1], band[2])
            self.accepted += 1
        else:
            self.rejected += 1
