# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Test rig of the driver machine: a channel, a clock and a base that answers.

Not a machine: the rig plays the channel manager (it takes the lines the
driver queued and delivers the lines of the base) and moves the clock by
hand, so that a test is the same at every run and takes no real time.
"""

import json
from typing import Any

from blackjack_base.channels.bj_channel_user import BjChannelUser
from blackjack_base.core.bj_emergency import BjEmergency
from blackjack_base.core.bj_log import BjLog
from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.machines.ugv02_driver_board import Ugv02DriverBoard

STEP_S = 0.005  # period of the driver machine
FEEDBACK_S = 0.05  # period of the feedback of the base


class FakeChannel:
    """A channel with the interface a machine expects, and nothing behind it."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.ready = True
        self.users: list[BjChannelUser] = []

    def open_user(self, name: str, listen: bool = True) -> BjChannelUser:
        """Attach a user to the channel."""
        user = BjChannelUser(name)
        user.listens = listen
        self.users.append(user)
        return user

    def close_user(self, user: BjChannelUser) -> None:
        """Detach a user from the channel."""
        if user in self.users:
            self.users.remove(user)

    def is_ready(self) -> bool:
        """Return True when the channel can carry frames."""
        return self.ready


class DriverRig:
    """The driver machine with a simulated base and a clock moved by the test."""

    def __init__(self, **driver_arguments: Any) -> None:
        self.log = BjLog(to_stdout=False)
        self.uart = FakeChannel('UART')
        self.mcu = FakeChannel('MCU-LINK')
        self.emergency = BjEmergency(self.log)
        self.driver = Ugv02DriverBoard(
            self.log, self.uart, alive_topic=self.mcu, **driver_arguments
        )
        self.driver.emergency = self.emergency
        self.now = 100.0
        self.feedback_on = True
        self.voltage_counts = 1228
        self.left = 2853
        self.right = 2919
        self.counts_per_feedback = (0, 0)
        self.sent: list[tuple[float, dict]] = []  # lines for the base
        self.alive: list[tuple[float, str]] = []  # lines for the sketch
        self._next_feedback = self.now

    def feedback_line(self) -> dict:
        """Return the feedback line the base would send now."""
        return {
            'T': 1001, 'L': 0, 'R': 0, 'ax': 170, 'ay': -50, 'az': 8464, 'gx': 11, 'gy': 9,
            'gz': 6, 'mx': -30, 'my': -317, 'mz': 220, 'odl': self.left, 'odr': self.right,
            'v': self.voltage_counts,
        }  # fmt: skip

    def deliver(self, text: str) -> None:
        """Give the driver one line as if it came from the base."""
        for user in self.uart.users:
            user.deliver(text.encode('utf-8'))

    def step(self) -> None:
        """Move the clock by one period and run the driver once."""
        self.now += STEP_S
        if self.feedback_on and self.now >= self._next_feedback:
            self._next_feedback += FEEDBACK_S
            self.left += self.counts_per_feedback[0]
            self.right += self.counts_per_feedback[1]
            self.deliver(json.dumps(self.feedback_line()))
        self.driver.loop_manager(self.now)
        for user in self.uart.users:
            while user.tx:
                self.sent.append((self.now, json.loads(user.tx.popleft())))
        for user in self.mcu.users:
            while user.tx:
                self.alive.append((self.now, user.tx.popleft().decode('ascii')))

    def run(self, seconds: float) -> None:
        """Run the driver for some simulated seconds."""
        for _ in range(round(seconds / STEP_S)):
            self.step()

    def run_until(self, state: int, timeout_s: float = 30.0) -> bool:
        """Run until the driver is in a state; return False when it does not get there."""
        for _ in range(round(timeout_s / STEP_S)):
            if self.driver.state == state:
                return True
            self.step()
        return self.driver.state == state

    def start(self) -> None:
        """Bring the driver to IDLE and forget what was sent on the way."""
        assert self.run_until(ST_IDLE), self.driver.state_text()
        self.clear()

    def clear(self) -> None:
        """Forget the lines recorded so far."""
        self.sent.clear()
        self.alive.clear()

    def lines(self, kind: int) -> list[tuple[float, dict]]:
        """Return the recorded lines for the base of one type."""
        return [(when, line) for when, line in self.sent if line.get('T') == kind]

    def log_count(self, part: str) -> int:
        """Return how many log lines contain a text."""
        return sum(1 for line in self.log.ring if part in line)
