# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
From the log of the machines to its fields, for the ROS log and for the topic `log`.

Not a machine and not a node: a queue and a parser, with no import from ROS.
The log of the machines calls take() for every line, from the context that
wrote the line; take() only queues. The node empties the queue from a timer.
A line that the queue cannot take is dropped and counted, so that logging
never delays a machine (BJ-SRS-LOG-008).
"""

import collections
import re
from typing import NamedTuple

from ..core.bj_log import SEPARATOR

DEBUG, INFO, WARN, ERROR, FATAL = 10, 20, 30, 40, 50  # values of rcl_interfaces/msg/Log

REASON = re.compile(r'/ reason (\d+) ')
SKETCH_CLOCK = re.compile(r' \(sketch clock (\d+) ms\)$')
STATE = re.compile(r'^(\d+)(?: (.+))?$')  # '20 IDLE', or the number alone for the sketch

ERROR_STATE = 99999
FAILURE_STATE = 10000
EMERGENCY_STATE = 9000


class LogRecord(NamedTuple):
    """One log line with its fields apart, as the message LogLine carries them."""

    time_ns: int  # time of the Linux side when the line was written
    module: str
    state: int
    state_name: str
    message: str
    level: int
    reason_id: int
    source_uptime_ms: int


def parse(line: str, time_ns: int) -> LogRecord:
    """Return the fields of one line of the log of the machines."""
    fields = line.split(SEPARATOR, 3)
    while len(fields) < 4:
        fields.append('')
    _, module, state_text, message = fields
    found = STATE.match(state_text)
    state = int(found.group(1)) if found else 0
    state_name = (found.group(2) or '') if found else state_text
    reason = REASON.search(message)
    uptime = SKETCH_CLOCK.search(message)
    if uptime:
        message = message[: uptime.start()]
    level = INFO
    if state == FAILURE_STATE:
        level = FATAL
    elif state == ERROR_STATE or ' failed' in message:
        level = ERROR
    elif (
        state == EMERGENCY_STATE
        or 'refused' in message
        or 'tripped' in message
        or (state_name == 'ACTIVE' and 'emergency' in message)
    ):
        level = WARN
    return LogRecord(
        time_ns,
        module,
        state,
        state_name,
        message,
        level,
        int(reason.group(1)) if reason else 0,
        int(uptime.group(1)) if uptime else 0,
    )


class LogSink:
    """Bounded queue between the log of the machines and the node that publishes it."""

    def __init__(self, depth: int = 2000) -> None:
        self.queue: collections.deque[tuple[int, str]] = collections.deque()
        self.depth = depth
        self.dropped = 0
        self.taken = 0

    def take(self, line: str, time_ns: int) -> None:
        """Queue one line with the time at which it was written. Never waits."""
        if len(self.queue) >= self.depth:
            self.dropped += 1
            return
        self.taken += 1
        self.queue.append((time_ns, line))

    def records(self, at_most: int = 200) -> list[LogRecord]:
        """Return the oldest queued lines, parsed, and remove them from the queue."""
        out: list[LogRecord] = []
        while self.queue and len(out) < at_most:
            time_ns, line = self.queue.popleft()
            out.append(parse(line, time_ns))
        return out
