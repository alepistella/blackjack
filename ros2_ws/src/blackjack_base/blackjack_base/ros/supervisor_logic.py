# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Decisions of the supervisor of the managed nodes, with no import from ROS.

Not a machine of the rover: the rule by which the hardware nodes are brought
to active and kept there. The ROS node around it reads the lifecycle state of
every node and gives it here; this class answers with the one transition to
ask next, if any.

Modes
    RUN        the nodes are wanted active, in their order (BJ-SRS-LCM-003)
    RELEASED   the nodes are wanted inactive: the link is free (BJ-SRS-LCM-012)
    LOCKOUT    a node left the active state by itself more than `max_restarts`
               times in `window_s`: nothing is asked until an operator
               releases it (BJ-SRS-LCM-004, LCM-007)

One transition is in flight at a time; one that gets no result within
`transition_timeout_s` is forgotten and decided again.
"""

from typing import NamedTuple

RUN = 'RUN'
RELEASED = 'RELEASED'
LOCKOUT = 'LOCKOUT'

UNCONFIGURED = 'unconfigured'
INACTIVE = 'inactive'
ACTIVE = 'active'

CONFIGURE = 'configure'
ACTIVATE = 'activate'
DEACTIVATE = 'deactivate'


class Request(NamedTuple):
    """One transition to ask to one node."""

    node: str
    transition: str


class Supervisor:
    """Rule that brings the managed nodes to active, keeps them there, or frees the link."""

    def __init__(
        self,
        nodes: tuple[str, ...] = ('mcu', 'base_driver'),
        max_restarts: int = 3,
        window_s: float = 60.0,
        transition_timeout_s: float = 5.0,
        start_released: bool = False,
    ) -> None:
        self.nodes = nodes
        self.max_restarts = max_restarts
        self.window_s = window_s
        self.transition_timeout_s = transition_timeout_s
        # Started released, the system waits for `take_link`: the link belongs to
        # whoever holds it (the console in mode DIRECT) until it is handed over.
        self.mode = RELEASED if start_released else RUN
        self.restarts: list[tuple[float, str]] = []  # time and node of every unasked leave
        self.lockout_reason = ''
        self._was_active: set[str] = set()
        self._in_flight: tuple[Request, float] | None = None
        self._expected_down: set[str] = set()  # nodes this supervisor took out of active
        self._cycle: set[str] = set()  # nodes still to take through inactive (restart)

    # ---- orders of the operator ------------------------------------------------------
    def release_link(self) -> None:
        """Want the nodes inactive and keep them so: the link is free for another owner."""
        if self.mode != LOCKOUT:
            self.mode = RELEASED

    def take_link(self) -> None:
        """Want the nodes active again."""
        if self.mode != LOCKOUT:
            self.mode = RUN

    def restart(self) -> None:
        """Release the LOCKOUT and take every node through inactive: its machines restart."""
        self.restarts.clear()
        self.lockout_reason = ''
        self.mode = RUN
        self._cycle = set(self.nodes)

    # ---- results ---------------------------------------------------------------------
    def result(self, request: Request, succeeded: bool) -> None:
        """Take the result of the transition that was asked."""
        if self._in_flight is not None and self._in_flight[0] == request:
            self._in_flight = None

    # ---- decision --------------------------------------------------------------------
    def step(self, now: float, states: dict[str, str | None]) -> Request | None:
        """Return the transition to ask now, or None. states: lifecycle label of every node."""
        self._note_leaves(now, states)
        if self._in_flight is not None:
            if now - self._in_flight[1] < self.transition_timeout_s:
                return None
            self._in_flight = None
        request = self._decide(states)
        if request is not None:
            self._in_flight = (request, now)
            if request.transition == DEACTIVATE:
                self._expected_down.add(request.node)
        return request

    def _note_leaves(self, now: float, states: dict[str, str | None]) -> None:
        """Count a node that left the active state without being asked to."""
        for node in self.nodes:
            state = states.get(node)
            if state == ACTIVE:
                self._was_active.add(node)
                self._expected_down.discard(node)
            elif state in (INACTIVE, UNCONFIGURED) and node in self._was_active:
                self._was_active.discard(node)
                if node in self._expected_down or self.mode != RUN:
                    continue
                self.restarts.append((now, node))
                self.restarts = [(t, n) for t, n in self.restarts if now - t <= self.window_s]
                if len(self.restarts) > self.max_restarts:
                    self.mode = LOCKOUT
                    self.lockout_reason = '%s left the active state %d times in %.0f s' % (
                        node,
                        len(self.restarts),
                        self.window_s,
                    )

    def _decide(self, states: dict[str, str | None]) -> Request | None:
        """Choose the next transition for the mode in force."""
        if self.mode == LOCKOUT:
            return None
        if self.mode == RELEASED or self._cycle:
            for node in reversed(self.nodes):
                wanted_down = self.mode == RELEASED or node in self._cycle
                if wanted_down and states.get(node) == ACTIVE:
                    return Request(node, DEACTIVATE)
            # Every node to cycle is out of active: the cycle is done.
            self._cycle = {n for n in self._cycle if states.get(n) == ACTIVE}
            if self.mode == RELEASED:
                return None
        for node in self.nodes:
            state = states.get(node)
            if state == UNCONFIGURED:
                return Request(node, CONFIGURE)
            if state == INACTIVE:
                return Request(node, ACTIVATE)
            if state != ACTIVE:
                return None  # unknown or in a transition: the nodes after it wait
        return None

    def operational(self, states: dict[str, str | None]) -> bool:
        """Return True when every node is active and the mode is RUN."""
        return self.mode == RUN and all(states.get(node) == ACTIVE for node in self.nodes)
