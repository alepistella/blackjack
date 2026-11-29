# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Manager of the web socket of the App Lab WebUI brick.

Exclusive channel towards the browsers. Messages from a browser arrive in the
thread of the web server; the handler only appends them to a queue. Messages
to the browsers are queued by the users and sent a few per call.

A frame is a pair (message type, payload). Payloads are JSON-compatible.

States
    0      INIT        clear the queues
    10     SETUP       register one handler per message type on the WebUI brick
    20     IDLE        pick the next piece of work
    30     RECEIVE     move received messages to the inbox of the user
    40     TRANSMIT    send queued messages, at most BATCH per call
    50     CLIENT_LIST NOT YET IMPLEMENTED (who is connected)
    10000  FAILURE
    99999  ERROR
"""

import collections
from typing import Any
from typing import Callable

from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import REASON_IO_ERROR
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP
from ..core.bj_states import WebUiChannelStates as S


class WebUiChannelManager(BjStateMachine):
    """State machine that owns the WebUI brick and queues its messages."""

    TRANSITIONS = S.TRANSITIONS
    # Others need this machine during an emergency: it keeps running.
    STOPS_ON_EMERGENCY = False

    BATCH = 8

    def __init__(
        self,
        log: BjLog,
        ui: Any,
        message_types: tuple[str, ...],
        name: str = 'WEBUI',
        period_s: float = 0.005,
    ) -> None:
        super().__init__(name, log, period_s)
        self.ui = ui  # WebUI brick: on_message, on_connect, send_message
        self.message_types = tuple(message_types)
        # (type, payload), for the user.
        self.inbox: collections.deque[tuple[str, Any]] = collections.deque(maxlen=256)
        # (type, payload), from the user.
        self.outbox: collections.deque[tuple[str, Any]] = collections.deque(maxlen=512)
        # Filled by the server thread.
        self._from_server: collections.deque[tuple[str, Any]] = collections.deque(maxlen=256)
        self._registered = False
        self.clients = 0
        self.rx_messages = 0
        self.tx_messages = 0
        self.tx_dropped = 0
        self.add_state(S.RECEIVE, 'RECEIVE', self.state_receive, quiet=True)
        self.add_state(S.TRANSMIT, 'TRANSMIT', self.state_transmit, quiet=True)
        self.add_state(S.CLIENT_LIST, 'CLIENT_LIST')

    # ---- interface for the user (never waits) ------------------------------
    def send(self, message_type: str, payload: Any) -> None:
        """Queue a message for the page."""
        if len(self.outbox) == self.outbox.maxlen:
            self.tx_dropped += 1
        self.outbox.append((message_type, payload))

    def receive(self) -> tuple[str, Any] | None:
        """Return the next message from the page, or None."""
        return self.inbox.popleft() if self.inbox else None

    def is_ready(self) -> bool:
        """Return True when the channel is open and can carry frames."""
        return self._registered and self.state in (ST_IDLE, S.RECEIVE, S.TRANSMIT)

    # ---- server thread: queue only -------------------------------------------
    def _handler(self, message_type: str) -> Callable[[str, Any], None]:
        """Return the WebUI callback that queues messages of one type."""

        def on_message(sid: str, data: Any) -> None:
            """Queue one message from the page."""
            self._from_server.append((message_type, data))

        return on_message

    def _on_connect(self, sid: str) -> None:
        """Queue the connection of a page."""
        self.clients += 1
        self._from_server.append(('_connect', None))

    def _on_disconnect(self, sid: str) -> None:
        """Count the disconnection of a page."""
        self.clients = max(0, self.clients - 1)

    def release(self) -> None:
        """Free the resources of the machine at once."""
        self.inbox.clear()
        self.outbox.clear()

    # ---- states -------------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT: clear the queues."""
        self.release()
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: register one handler per message type on the WebUI brick."""
        if not self._registered:
            for message_type in self.message_types:
                self.ui.on_message(message_type, self._handler(message_type))
            self.ui.on_connect(self._on_connect)
            self.ui.on_disconnect(self._on_disconnect)
            self._registered = True
            self.say('handlers registered for: ' + ', '.join(self.message_types))
        self.operational()
        self.change_machine_state(ST_IDLE, True)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: pick the next piece of work."""
        if self._from_server:
            self.change_machine_state(S.RECEIVE, True)
        elif self.outbox:
            self.change_machine_state(S.TRANSMIT, True)

    def state_receive(self, now: float) -> None:
        """Handle state RECEIVE: move received messages to the inbox of the user."""
        for _ in range(min(len(self._from_server), 32)):
            self.inbox.append(self._from_server.popleft())
            self.rx_messages += 1
        self.change_machine_state(ST_IDLE, True)

    def state_transmit(self, now: float) -> None:
        """Handle state TRANSMIT: send queued messages, at most BATCH per call."""
        for _ in range(min(len(self.outbox), self.BATCH)):
            message_type, payload = self.outbox.popleft()
            if self.clients <= 0:
                continue  # nobody listens: drop silently
            try:
                self.ui.send_message(message_type, payload)
            except Exception as exc:
                self.fail('send_message %s: %r' % (message_type, exc), REASON_IO_ERROR)
                return
            self.tx_messages += 1
        self.change_machine_state(ST_IDLE, True)
