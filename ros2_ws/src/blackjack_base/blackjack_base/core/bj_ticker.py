# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Ticker: calls loop_manager of every registered machine when it is due.

Not a machine of the rover: it is the scheduler of the standalone process.
Inside ROS 2 its place is taken by the node timers, one per machine.

tick(now) never waits. run() is the standalone main loop: between two ticks
the process waits for the earliest of (a) the next due time, (b) data
readable on a registered channel. That wait is the only place of the code
base where the process is suspended; it is an event wait with a timeout,
not a fixed delay. See ARCHITECTURE.md, open point OP-1.
"""

import select
import time
from typing import Callable

from .bj_emergency import BjEmergency
from .bj_state_machine import BjStateMachine


class BjTicker:
    """Scheduler that calls loop_manager of every machine at its period."""

    def __init__(
        self, max_idle_wait_s: float = 0.050, emergency: BjEmergency | None = None
    ) -> None:
        # Emergency of the robot: every machine added to the ticker receives it.
        self.emergency = emergency
        self.machines: list[BjStateMachine] = []
        # (fd_getter, machine).
        self.wake: list[tuple[Callable[[], int | None], BjStateMachine]] = []
        self.max_idle_wait_s = max_idle_wait_s
        self.stop_requested = False

    def add(
        self, machine: BjStateMachine, wake_fd_getter: Callable[[], int | None] | None = None
    ) -> None:
        """Register a machine, with an optional file descriptor to wait on."""
        machine.emergency = self.emergency
        self.machines.append(machine)
        if wake_fd_getter is not None:
            self.wake.append((wake_fd_getter, machine))

    def tick(self, now: float) -> None:
        """Call loop_manager of every machine that is due."""
        for machine in self.machines:
            if now >= machine.next_due:
                machine.loop_manager(now)
                machine.next_due = now + machine.period_now()

    def run(self, until: Callable[[float], bool] | None = None) -> None:
        """Run the machines until the given condition returns True."""
        while not self.stop_requested:
            now = time.monotonic()
            if until is not None and until(now):
                return
            self.step(now)

    def step(self, now: float | None = None) -> None:
        """
        Run one tick, then wait for the next due time or for data.

        For hosts that own the outer loop: the App Lab runtime calls this
        from its user loop.
        """
        now = time.monotonic() if now is None else now
        self.tick(now)
        now = time.monotonic()
        wait = min([m.next_due for m in self.machines] + [now + self.max_idle_wait_s]) - now
        wait = max(0.0, min(wait, self.max_idle_wait_s))
        fds = {}
        for getter, machine in self.wake:
            fd = getter()
            if fd is not None:
                fds[fd] = machine
        try:
            ready, _, _ = select.select(list(fds), [], [], wait)
        except (OSError, ValueError):
            ready = []
        for fd in ready:
            fds[fd].next_due = 0.0
