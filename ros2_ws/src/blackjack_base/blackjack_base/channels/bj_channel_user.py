# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Port of one user on an exclusive channel.

Not a machine: two bounded queues. A channel manager owns the channel and
serves its users in turn; a user never touches the channel itself.
"""

import collections


class BjChannelUser:
    """The two queues of one user of a channel."""

    def __init__(self, name: str, rx_depth: int = 256, tx_depth: int = 64) -> None:
        self.name = name
        # Frames received, oldest first.
        self.rx: collections.deque[bytes] = collections.deque(maxlen=rx_depth)
        self.tx: collections.deque[bytes] = collections.deque()  # frames waiting to be sent
        self.tx_depth = tx_depth
        # False for a user that only sends: received frames are not queued for it.
        self.listens = True
        self.rx_dropped = 0
        self.tx_refused = 0
        self.tx_dropped = 0

    def send(self, frame: bytes) -> bool:
        """Queue one frame (bytes). Returns False at once if the queue is full."""
        if len(self.tx) >= self.tx_depth:
            self.tx_refused += 1
            return False
        self.tx.append(bytes(frame))
        return True

    def send_first(self, frame: bytes) -> None:
        """
        Queue one frame before every other: the frames that wait are dropped.

        For a stop. A stop that waits behind older commands lets them reach the
        robot first, and after a stop none of them may be sent anyway.
        """
        self.tx_dropped += len(self.tx)
        self.tx.clear()
        self.tx.append(bytes(frame))

    def receive(self) -> bytes | None:
        """Return the oldest received frame, or None. Never waits."""
        return self.rx.popleft() if self.rx else None

    def deliver(self, frame: bytes) -> None:
        """Queue a received frame for the user."""
        if len(self.rx) == self.rx.maxlen:
            self.rx_dropped += 1
        self.rx.append(frame)
