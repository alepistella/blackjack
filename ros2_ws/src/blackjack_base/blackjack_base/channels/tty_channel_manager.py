# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Manager of one Linux serial port (tty), an exclusive channel.

One instance owns one device node. Users (for example the UGV02 driver board
machine) open a BjChannelUser on it; the manager sends their frames in turn
and delivers every received line to all users.

Frames are lines: bytes terminated by LF. The port is opened non-blocking
with the standard library only (os, termios), so no call can wait.

States
    0      INIT            close the port, clear the buffers
    10     SETUP           open and configure the port
    20     IDLE            port open; pick the next piece of work
    30     RECEIVE         read what is available, split it into lines
    40     TRANSMIT        write the pending frame, as much as the port takes
    50     FLUSH           NOT YET IMPLEMENTED
    60     RECONFIGURE     NOT YET IMPLEMENTED (change of baud rate at run time)
    70     SEND_BREAK      NOT YET IMPLEMENTED
    80     LOOPBACK_TEST   NOT YET IMPLEMENTED
    10000  FAILURE
    99999  ERROR
"""

import os
import select
import termios
from typing import Callable

from .bj_channel_user import BjChannelUser
from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import REASON_IO_ERROR
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP
from ..core.bj_states import TtyChannelStates as S

_BAUD = {
    9600: termios.B9600,
    19200: termios.B19200,
    38400: termios.B38400,
    57600: termios.B57600,
    115200: termios.B115200,
    230400: termios.B230400,
    460800: termios.B460800,
    921600: termios.B921600,
}


class TtyChannelManager(BjStateMachine):
    """State machine that owns one Linux serial port and serves its users."""

    TRANSITIONS = S.TRANSITIONS
    # Others need this machine during an emergency: it keeps running.
    STOPS_ON_EMERGENCY = False

    def __init__(
        self,
        log: BjLog,
        device: str,
        baud: int = 115200,
        name: str = 'TTY',
        period_s: float = 0.002,
        max_line: int = 2048,
    ) -> None:
        super().__init__(name, log, period_s)
        self.device = device
        self.baud = baud
        self.max_line = max_line
        self.fd: int | None = None
        self.users: list[BjChannelUser] = []
        # Callables (direction, frame, user_name), must return at once.
        self.taps: list[Callable[[str, bytes, str], None]] = []
        self._rx_buffer = bytearray()
        self._tx_frame: bytes | None = None  # frame being written
        self._tx_user: str | None = None
        self._tx_offset = 0
        self._next_user = 0
        self.rx_frames = 0
        self.tx_frames = 0
        self.rx_overlong = 0
        self.add_state(S.RECEIVE, 'RECEIVE', self.state_receive, quiet=True)
        self.add_state(S.TRANSMIT, 'TRANSMIT', self.state_transmit, quiet=True)
        self.add_state(S.FLUSH, 'FLUSH')
        self.add_state(S.RECONFIGURE, 'RECONFIGURE')
        self.add_state(S.SEND_BREAK, 'SEND_BREAK')
        self.add_state(S.LOOPBACK_TEST, 'LOOPBACK_TEST')

    # ---- interface for the users ----------------------------------------
    def open_user(self, name: str) -> BjChannelUser:
        """Attach a user to the channel and return its queues."""
        user = BjChannelUser(name)
        self.users.append(user)
        self.say('user attached: ' + name)
        return user

    def close_user(self, user: BjChannelUser) -> None:
        """Detach a user from the channel."""
        if user in self.users:
            self.users.remove(user)
            self.say('user detached: ' + user.name)

    def is_ready(self) -> bool:
        """Return True when the channel is open and can carry frames."""
        return self.fd is not None and self.state in (ST_IDLE, S.RECEIVE, S.TRANSMIT)

    def wake_fd(self) -> int | None:
        """Return the file descriptor the ticker can wait on, or None."""
        return self.fd if self.state == ST_IDLE else None

    # ---- resources --------------------------------------------------------
    def release(self) -> None:
        """Free the resources of the machine at once."""
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        self._rx_buffer.clear()
        self._tx_frame = None
        self._tx_user = None
        self._tx_offset = 0

    def _tap(self, direction: str, frame: bytes, user_name: str) -> None:
        """Hand a frame to every listener of the raw link."""
        for tap in self.taps:
            tap(direction, frame, user_name)

    # ---- states -----------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT: close the port, clear the buffers."""
        self.release()
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: open and configure the port."""
        if self.baud not in _BAUD:
            self.fail('unsupported baud rate %r' % (self.baud,), REASON_IO_ERROR)
            return
        if not os.path.exists(self.device):
            self.fail('device not present: ' + self.device, REASON_IO_ERROR)
            return
        try:
            fd = os.open(self.device, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError as exc:
            self.fail('open %s: %s' % (self.device, exc), REASON_IO_ERROR)
            return
        try:
            attrs = termios.tcgetattr(fd)
            attrs[0] = 0  # input: raw
            attrs[1] = 0  # output: raw
            attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL  # 8N1, no modem lines
            attrs[3] = 0  # no echo, no line editing
            attrs[4] = _BAUD[self.baud]
            attrs[5] = _BAUD[self.baud]
            attrs[6][termios.VMIN] = 0
            attrs[6][termios.VTIME] = 0
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
            termios.tcflush(fd, termios.TCIOFLUSH)
        except (termios.error, OSError) as exc:
            os.close(fd)
            self.fail('configure %s: %s' % (self.device, exc), REASON_IO_ERROR)
            return
        self.fd = fd
        self.say('%s open at %d baud, 8N1, non-blocking' % (self.device, self.baud))
        self.operational()
        self.change_machine_state(ST_IDLE, True)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: port open; pick the next piece of work."""
        if self.fd is None:
            self.fail('state IDLE reached with the port closed')
            return
        readable, _, _ = select.select([self.fd], [], [], 0)  # zero timeout: a poll
        if readable:
            self.change_machine_state(S.RECEIVE, True)
            return
        if self._tx_frame is not None or self._pick_next_frame():
            self.change_machine_state(S.TRANSMIT, True)

    def state_receive(self, now: float) -> None:
        """Handle state RECEIVE: read what is available, split it into lines."""
        if self.fd is None:
            self.fail('state RECEIVE reached with the port closed')
            return
        try:
            data = os.read(self.fd, 4096)
        except BlockingIOError:
            self.change_machine_state(ST_IDLE, True)
            return
        except OSError as exc:
            self.fail('read: %s' % (exc,), REASON_IO_ERROR)
            return
        if not data:
            self.fail('port closed by the other side', REASON_IO_ERROR)
            return
        self._rx_buffer.extend(data)
        while True:
            end = self._rx_buffer.find(b'\n')
            if end < 0:
                break
            frame = bytes(self._rx_buffer[:end]).rstrip(b'\r')
            del self._rx_buffer[: end + 1]
            if frame:
                self.rx_frames += 1
                self._tap('RX', frame, '')
                for user in self.users:
                    user.deliver(frame)
        if len(self._rx_buffer) > self.max_line:
            self.rx_overlong += 1
            self._tap('RX-DROP', bytes(self._rx_buffer[:80]), '')
            self._rx_buffer.clear()
        self.change_machine_state(ST_IDLE, True)

    def state_transmit(self, now: float) -> None:
        """Handle state TRANSMIT: write the pending frame, as much as the port takes."""
        if self._tx_frame is None:
            self.change_machine_state(ST_IDLE, True)
            return
        if self.fd is None:
            self.fail('state TRANSMIT reached with the port closed')
            return
        try:
            offset = self._tx_offset
            written = os.write(self.fd, self._tx_frame[offset:])
        except BlockingIOError:
            return  # port buffer full: try again at the next call
        except OSError as exc:
            self.fail('write: %s' % (exc,), REASON_IO_ERROR)
            return
        self._tx_offset += written
        if self._tx_offset >= len(self._tx_frame):
            self.tx_frames += 1
            self._tap('TX', self._tx_frame.rstrip(b'\n'), self._tx_user or '')
            self._tx_frame = None
            self._tx_user = None
            self._tx_offset = 0
            self.change_machine_state(ST_IDLE, True)

    # ---- helpers ------------------------------------------------------------
    def _pick_next_frame(self) -> bool:
        """Take the next frame to send, serving the users in turn."""
        count = len(self.users)
        for step in range(count):
            user = self.users[(self._next_user + step) % count]
            if user.tx:
                frame = user.tx.popleft()
                if not frame.endswith(b'\n'):
                    frame += b'\n'
                self._tx_frame = frame
                self._tx_user = user.name
                self._tx_offset = 0
                self._next_user = (self._next_user + step + 1) % count
                return True
        return False
