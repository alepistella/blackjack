# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Log of the Blackjack software in the format of rule D-102.

One line per event, four fields separated by a tab character:

    TIMESTAMP<TAB>MODULE<TAB>MODULE STATE<TAB>MESSAGE

The square brackets of the rule are the names of the fields, they are not
written.

Not a machine: a formatter with an in-memory ring buffer and a list of sinks.
A sink is a callable that takes the finished line and returns at once.
"""

import collections
import datetime
import sys
from typing import Callable

SEPARATOR = '\t'


class BjLog:
    """Log of the application: four tab-separated fields per line."""

    def __init__(self, ring_size: int = 2000, to_stdout: bool = True) -> None:
        self.ring: collections.deque[str] = collections.deque(maxlen=ring_size)
        self.sinks: list[Callable[[str], None]] = []
        if to_stdout:
            self.sinks.append(self._stdout_sink)

    @staticmethod
    def _stdout_sink(line: str) -> None:
        """Write a line to standard output."""
        sys.stdout.write(line + '\n')
        sys.stdout.flush()

    @staticmethod
    def timestamp() -> str:
        """Return the current UTC time, ISO 8601 with milliseconds."""
        now = datetime.datetime.now(datetime.timezone.utc)
        return now.strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (now.microsecond // 1000)

    def write(self, module: str, state_text: str, message: str) -> str:
        """Write one log line: timestamp, module, module state, message."""
        clean = str(message).replace('\t', ' ').replace('\r', '\\r').replace('\n', '\\n')
        fields = (self.timestamp(), module, state_text, clean)
        line = SEPARATOR.join(fields)
        self.ring.append(line)
        for sink in self.sinks:
            sink(line)
        return line
