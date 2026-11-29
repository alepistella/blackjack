# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Machine of a lamp of the board: a LED of Linux that flashes on request.

The lamp is a file of brightness of the LED class of Linux
(`/sys/class/leds/<name>/brightness`). A user asks for a number of flashes and
goes on: the machine switches the lamp on and off from its own states, timed
by the passes of the ticker, and never waits (BJ-SRS-PAD-016, BJ-SRS-QLT-002).

The write goes through the driver of the LED, which may talk to the LED chip
over a bus: it is a call that can take time, so a log line is written before
it. A lamp that is missing, or that cannot be written, is given up and the
machine goes on keeping the times, so that nothing else changes for its user.

The machine does not stop on the emergency: a refusal has to be shown also
while the stop latch is set.
"""

import os

from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import BoardLampStates as S  # noqa: N814
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP

ON, OFF = b'255', b'0'


class BoardLamp(BjStateMachine):
    """A LED of the board that flashes a number of times when asked."""

    TRANSITIONS = S.TRANSITIONS
    STOPS_ON_EMERGENCY = False

    def __init__(
        self,
        log: BjLog,
        name: str,
        path: str = '',
        flashes: int = 5,
        half_period_s: float = 0.5,
        period_s: float = 0.02,
    ) -> None:
        super().__init__(name, log, period_s)
        if flashes < 1 or not half_period_s > 0.0:
            raise ValueError(
                'flashes or half period out of range: %r, %r' % (flashes, half_period_s)
            )
        self.path = path
        self.flashes = flashes
        self.half_period_s = half_period_s
        self.lit = False
        # Orders left by the user, taken by the states (never acted on at once).
        self._asked = False
        self._cancelled = False
        self._left = 0
        self.add_state(S.LAMP_ON, 'LAMP_ON', self.state_lamp_on)
        self.add_state(S.LAMP_OFF, 'LAMP_OFF', self.state_lamp_off)

    # ---- requests of the user ----------------------------------------------------
    def request_flashes(self) -> None:
        """Ask for the flashes; asked again while flashing, they start again."""
        self._asked = True
        self._cancelled = False

    def cancel(self) -> None:
        """Ask to end the flashes and leave the lamp off."""
        self._asked = False
        self._cancelled = True

    # ---- the lamp ----------------------------------------------------------------
    def _write(self, on: bool) -> None:
        """Switch the lamp. A log line first: the driver of the LED may take time."""
        self.lit = on
        if not self.path:
            return
        self.say('lamp %s: writing %s' % ('on' if on else 'off', self.path))
        try:
            # O_NONBLOCK does not exist on Windows, and neither does the lamp file.
            flags = os.O_WRONLY | getattr(os, 'O_NONBLOCK', 0) | os.O_TRUNC
            descriptor = os.open(self.path, flags)
            try:
                os.write(descriptor, ON if on else OFF)
            finally:
                os.close(descriptor)
        except OSError:
            self.path = ''
            self.say('lamp of the refusals cannot be written: not used any more')

    def on_enter_state(self, state: int) -> None:
        """Switch the lamp as the state says: on in LAMP_ON, off everywhere else."""
        if state == S.LAMP_ON:
            self._write(True)
        elif self.lit:
            self._write(False)

    def _take_orders(self, lit_now: bool = False) -> bool:
        """
        Take what the user asked; return True when the flashes are cancelled.

        _left is the number of flashes still to end. A request taken while the
        lamp is lit does not count the flash in course: the full number follows it.
        """
        if self._cancelled:
            self._cancelled = False
            self._left = 0
            return True
        if self._asked:
            self._asked = False
            self._left = self.flashes + (1 if lit_now else 0)
        return False

    # ---- states ------------------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT."""
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: nothing to prepare, the file is opened at every write."""
        self.operational()
        self.change_machine_state(ST_IDLE, True)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: lamp off, waiting for a request."""
        if self._take_orders() or self._left == 0:
            return
        self.change_machine_state(S.LAMP_ON, True)

    def state_lamp_on(self, now: float) -> None:
        """Handle state LAMP_ON: half a period lit."""
        if self._take_orders(lit_now=True):
            self.change_machine_state(ST_IDLE, True)
            return
        if now - self.entered_state_in >= self.half_period_s:
            self._left -= 1  # this flash is over
            self.change_machine_state(S.LAMP_OFF, True)

    def state_lamp_off(self, now: float) -> None:
        """Handle state LAMP_OFF: half a period dark, then the next flash or the end."""
        if self._take_orders():
            self.change_machine_state(ST_IDLE, True)
            return
        if now - self.entered_state_in < self.half_period_s:
            return
        self.change_machine_state(S.LAMP_ON if self._left > 0 else ST_IDLE, True)

    def release(self) -> None:
        """Leave the lamp off: called when the process stops the machine."""
        self._left = 0
        if self.lit:
            self._write(False)
