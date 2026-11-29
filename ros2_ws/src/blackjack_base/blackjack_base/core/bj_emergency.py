# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
The emergency of the robot: one flag that every machine sees (R21, D-118).

The specification calls it the stop latch. Not a machine: a shared input.
The main loop of every machine (loop_manager of the base class) looks at it
before it runs the state of the machine. While it is active a machine that
stops on emergency does its emergency action instead of its state; when it
is released the machine restarts from INIT, so the robot comes back as it
was at the start.

On the robot the latch is held by the sketch of the microcontroller, which
is its authority (BJ-SRS-SAF-001): this object is then a copy of it, made
with follows_sketch=True, and it obeys these rules:

  * the copy is set until the latch has been read from the status of the
    sketch, and again whenever that status is unknown (BJ-SRS-SAF-015);
  * a request sets the copy at once and leaves an order for the sketch;
  * a release only leaves an order: the copy is cleared when the sketch
    reports its latch released, and by nothing else (BJ-SRS-SAF-006).

The machine of the microcontroller sends the orders and reports the status.
Without a sketch (a bench with a serial port) the flag is local: request
and release act on it directly.
"""

import collections

from .bj_log import BjLog


class BjEmergency:
    """Emergency flag of the robot, with who raised it and why."""

    def __init__(self, log: BjLog, name: str = 'EMERGENCY', follows_sketch: bool = False) -> None:
        self.log = log
        self.name = name
        self.follows_sketch = follows_sketch
        self.active = follows_sketch  # with a sketch: set until its latch is read
        self.source = 'start' if follows_sketch else ''
        self.reason = 'stop latch of the sketch not yet read' if follows_sketch else ''
        self.count = 0  # emergencies raised by a request since the start
        # With a sketch: its latch as last reported (None: unknown), whether a
        # request waits for the sketch to confirm it, and the orders to send.
        self.latch: bool | None = None
        self.held = False
        self.orders: collections.deque[str] = collections.deque(maxlen=8)

    def request(self, source: str, reason: str) -> None:
        """Raise the emergency. Raising it again changes nothing."""
        if self.follows_sketch:
            if self.held or self.latch is True:
                return
            self.held = True
            self.orders.append('on')
            self.count += 1
            self._set(True, source, reason)
            return
        if self.active:
            return
        self.count += 1
        self._set(True, source, reason)

    def release(self, source: str) -> None:
        """Release the emergency. The machines restart from INIT."""
        if self.follows_sketch:
            self.held = False
            if not self.orders or self.orders[-1] != 'off':
                self.orders.append('off')
            self.log.write(self.name, self._state_text(), 'release asked by %s' % source)
            self._follow()
            return
        if self.active:
            self._set(False, source, '')

    def sketch_reports(self, latch: bool | None) -> None:
        """Take the latch as the sketch reports it; None when its status is unknown."""
        self.latch = latch
        if latch is True:
            self.held = False  # confirmed: from now on the sketch holds it
        self._follow()

    def _follow(self) -> None:
        """Compute the copy from the latch of the sketch and from a pending request."""
        if self.held:
            return
        if self.latch is None:
            self._set(True, 'sketch', 'status of the sketch unknown: latch taken as set')
        elif self.latch:
            self._set(True, 'sketch', 'stop latch set in the sketch')
        else:
            self._set(False, 'sketch', '')

    def _state_text(self) -> str:
        """Return the state field of the log lines of this object."""
        return 'ACTIVE' if self.active else 'RELEASED'

    def _set(self, active: bool, source: str, reason: str) -> None:
        """Store the flag and log its change."""
        if active == self.active:
            return
        self.active = active
        if active:
            self.source = source
            self.reason = reason
            self.log.write(self.name, 'ACTIVE', 'emergency raised by %s: %s' % (source, reason))
        else:
            self.log.write(self.name, 'RELEASED', 'emergency released by %s' % source)
