# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Simulated UGV02 driver board on a pseudo-terminal, for tests without hardware.

Test tool, written as a state machine like the rest so that it runs under
the same ticker. It answers the subset of the protocol used by the driver.
"""

import json
import os
import pty
import tty

from blackjack_base.core.bj_log import BjLog
from blackjack_base.core.bj_state_machine import BjStateMachine
from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.core.bj_states import ST_SETUP


class SimUgv02Board(BjStateMachine):
    """Simulated UGV02 driver board on a pseudo-terminal."""

    # The simulated rover is outside the robot software: an emergency does not stop it.
    STOPS_ON_EMERGENCY = False

    def __init__(self, log: BjLog, name: str = 'SIM', period_s: float = 0.005) -> None:
        super().__init__(name, log, period_s)
        self.master = None
        self.slave_path = None
        self.flow = True
        self.interval_s = 0.0
        self.mute = False  # True: stop sending feedback (fault injection)
        self.received = []
        self._buffer = bytearray()
        self._last_feedback = 0.0
        self._odl = 0.0
        self._odr = 0.0

    def open(self) -> str:  # noqa: A003  the name a serial port uses
        """Open the simulated serial port."""
        master, slave = pty.openpty()
        tty.setraw(slave)
        os.set_blocking(master, False)
        self.master = master
        self._slave_keepalive = slave
        self.slave_path = os.ttyname(slave)
        return self.slave_path

    def release(self) -> None:
        """Free the resources of the machine at once."""
        pass

    def state_init(self, now: float) -> None:
        """Handle state INIT."""
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP."""
        self.change_machine_state(ST_IDLE, True)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE."""
        try:
            self._buffer.extend(os.read(self.master, 4096))
        except BlockingIOError:
            pass
        while b'\n' in self._buffer:
            line, _, rest = bytes(self._buffer).partition(b'\n')
            self._buffer = bytearray(rest)
            try:
                command = json.loads(line)
            except ValueError:
                continue
            self.received.append(command)
            kind = command.get('T')
            if kind == 131:
                self.flow = bool(command.get('cmd'))
            elif kind == 142:
                self.interval_s = command.get('cmd', 0) / 1000.0
            elif kind == 126:
                self._write({'T': 1002, 'q0': 1.0, 'q1': 0.0, 'q2': 0.0, 'q3': 0.0})
        if self.flow and not self.mute and now - self._last_feedback >= max(self.interval_s, 0.01):
            self._last_feedback = now
            self._odl += 0.1  # centimetres, as the board counts them
            self._odr += 0.1
            self._write(
                {
                    'T': 1001,
                    'L': 0.0,
                    'R': 0.0,
                    'r': 0.5,
                    'p': -0.3,
                    'y': 10.0,
                    'q0': 1.0,
                    'q1': 0.0,
                    'q2': 0.0,
                    'q3': 0.0,
                    'ax': 12,
                    'ay': -8,
                    'az': 8190,
                    'gx': 1,
                    'gy': 0,
                    'gz': -1,
                    'mx': 100,
                    'my': -50,
                    'mz': 30,
                    'odl': int(self._odl),
                    'odr': int(self._odr),
                    'v': 1190,
                }
            )

    def _write(self, frame: bytes) -> None:
        """Write one frame to the simulated serial port."""
        try:
            os.write(self.master, (json.dumps(frame, separators=(',', ':')) + '\r\n').encode())
        except BlockingIOError:
            pass
