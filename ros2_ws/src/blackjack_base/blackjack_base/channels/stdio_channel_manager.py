# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Manager of the standard input of the process, as a line channel.

Used on the bench so that an operator can type commands while the ticker
runs. Reading uses a zero-timeout poll followed by one read, so it never
waits for the keyboard.

States
    0      INIT        clear the buffer
    10     SETUP       check that standard input is usable
    20     IDLE        poll for typed characters
    30     RECEIVE     read them and split them into lines
    40     TRANSMIT    NOT YET IMPLEMENTED (output goes through the log)
    10000  FAILURE
    99999  ERROR
"""

import os
import select
import sys

from .bj_channel_user import BjChannelUser
from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import REASON_IO_ERROR
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP
from ..core.bj_states import StdioChannelStates as S


class StdioChannelManager(BjStateMachine):
    """State machine that owns standard input and delivers typed lines."""

    TRANSITIONS = S.TRANSITIONS
    # Others need this machine during an emergency: it keeps running.
    STOPS_ON_EMERGENCY = False

    def __init__(self, log: BjLog, name: str = 'STDIO', period_s: float = 0.050) -> None:
        super().__init__(name, log, period_s)
        self.fd: int | None = None
        self.users: list[BjChannelUser] = []
        self._buffer = bytearray()
        self.end_of_input = False
        self.add_state(S.RECEIVE, 'RECEIVE', self.state_receive, quiet=True)
        self.add_state(S.TRANSMIT, 'TRANSMIT')

    def open_user(self, name: str) -> BjChannelUser:
        """Attach a user to the channel and return its queues."""
        user = BjChannelUser(name)
        self.users.append(user)
        return user

    def close_user(self, user: BjChannelUser) -> None:
        """Detach a user from the channel."""
        if user in self.users:
            self.users.remove(user)

    def is_ready(self) -> bool:
        """Return True when the channel is open and can carry frames."""
        return self.fd is not None and self.state in (ST_IDLE, S.RECEIVE)

    def wake_fd(self) -> int | None:
        """Return the file descriptor the ticker can wait on, or None."""
        return self.fd if self.state == ST_IDLE and not self.end_of_input else None

    def release(self) -> None:
        """Free the resources of the machine at once."""
        self.fd = None
        self._buffer.clear()

    def state_init(self, now: float) -> None:
        """Handle state INIT: clear the buffer."""
        self.release()
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: check that standard input is usable."""
        try:
            self.fd = sys.stdin.fileno()
        except (AttributeError, ValueError, OSError) as exc:
            self.fail('standard input not available: %r' % (exc,), REASON_IO_ERROR)
            return
        self.operational()
        self.change_machine_state(ST_IDLE, True)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: poll for typed characters."""
        if self.end_of_input:
            return
        if self.fd is None:
            self.fail('state IDLE reached with standard input closed')
            return
        readable, _, _ = select.select([self.fd], [], [], 0)
        if readable:
            self.change_machine_state(S.RECEIVE, True)

    def state_receive(self, now: float) -> None:
        """Handle state RECEIVE: read them and split them into lines."""
        if self.fd is None:
            self.fail('state RECEIVE reached with standard input closed')
            return
        data = os.read(self.fd, 1024)  # readable was reported: returns at once
        if not data:
            self.end_of_input = True
            self.say('end of input')
        self._buffer.extend(data)
        while True:
            end = self._buffer.find(b'\n')
            if end < 0:
                break
            line = bytes(self._buffer[:end]).strip()
            del self._buffer[: end + 1]
            if line:
                for user in self.users:
                    user.deliver(line)
        self.change_machine_state(ST_IDLE, True)
