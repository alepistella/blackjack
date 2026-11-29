# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Manager of the Arduino Router Bridge of the VENTUNO Q.

The Bridge is the link between Linux and the STM32 microcontroller.

The Bridge is one channel shared by several users (the UART relay to the
rover base, the control of the microcontroller). Each user works on a topic:
a pair of Bridge method names, one for each direction. The manager is the
only class that calls the Bridge.

Frames are text lines. Python to microcontroller uses Bridge.notify, which
does not wait for an answer. Microcontroller to Python arrives in a Bridge
thread; the handler only appends to a queue, the state machine does the rest.

Ownership of the link. A method of the router has one provider at a time
(BJ-ICD-001 chapter 5): the process that provides the receive methods is the
link owner. This manager asks for them in SETUP and treats a refusal as link
not owned (BJ-SRS-LNK-002): it waits in WAIT_FOR_LINK, with no error, and asks
again every two seconds, so that it takes the link as soon as the owner leaves it; it gives them
back when its process stops it and
whenever it leaves normal operation (BJ-SRS-LNK-003), so that another
process can take the link. The calls to the library that may wait (connect,
provide, unprovide) are made one per pass, each after a log line
(BJ-SRS-LOG-007).

The bridge object is the client of the router: `arduino.router_bridge.Bridge`
in the ROS container, the `Bridge` of the App Lab runtime in the console.
connect, disconnect and unprovide are used when the object has them.

States
    0      INIT            give the methods back, clear the queues
    10     SETUP           connect, then ask for the receive methods, one call per pass
    15     WAIT_FOR_LINK   precondition: the methods are free; asked again every 2 s
    20     IDLE            pick the next piece of work
    30     RECEIVE         move received frames to the users of their topic
    40     TRANSMIT        send one queued frame
    50     BRIDGE_RESTART  NOT YET IMPLEMENTED
    8000   STOPPING        send what is queued, give the methods back
    8100   STOPPED         the link is free for another process
    10000  FAILURE
    99999  ERROR
"""

import collections
from typing import Any
from typing import Callable

from .bj_channel_user import BjChannelUser
from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_state_machine import ErrorPolicy
from ..core.bj_states import BridgeChannelStates as S
from ..core.bj_states import REASON_CHANNEL_NOT_READY
from ..core.bj_states import REASON_IO_ERROR
from ..core.bj_states import REASON_LINK_NOT_OWNED
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP
from ..core.bj_states import ST_STOPPED


class BridgeTopic:
    """
    View of one topic of the Bridge.

    Has the interface a machine expects from a channel: open_user,
    close_user, is_ready, name, taps, counters.
    """

    def __init__(self, manager: Any, name: str, rx_method: str, tx_method: str) -> None:
        self.manager = manager
        self.name = name
        self.rx_method = rx_method
        self.tx_method = tx_method
        self.users: list[BjChannelUser] = []
        self.taps: list[Callable[[str, bytes, str], None]] = []
        self.rx_frames = 0
        self.tx_frames = 0
        # Filled from the Bridge thread.
        self.inbox: collections.deque[bytes] = collections.deque(maxlen=512)
        self.provided = False  # the receive method is provided by this process

    def open_user(self, name: str, listen: bool = True) -> BjChannelUser:
        """Attach a user to the channel and return its queues; listen False: it only sends."""
        user = BjChannelUser(name)
        user.listens = listen
        self.users.append(user)
        return user

    def close_user(self, user: BjChannelUser) -> None:
        """Detach a user from the channel."""
        if user in self.users:
            self.users.remove(user)

    def is_ready(self) -> bool:
        """Return True when the channel is open and can carry frames."""
        return self.manager.is_ready()

    def waiting_for_owner(self) -> bool:
        """Return True while another process owns the link: not ready, and not a fault."""
        return self.manager.waiting_for_link()

    def on_bridge_frame(self, frame: bytes) -> None:
        """Bridge thread. Must only queue."""
        self.inbox.append(frame)


class BridgeChannelManager(BjStateMachine):
    """State machine that owns the Router Bridge and serves its topics."""

    TRANSITIONS = S.TRANSITIONS
    # Others need this machine during an emergency: it keeps running.
    STOPS_ON_EMERGENCY = False

    CONNECT_TIMEOUT_S = 0.02  # BJ-SRS-QLT-002
    FAILURE_RESTART_S = 5.0
    STOPPING_TIMEOUT_S = 0.3
    LINK_RETRY_S = 2.0
    LINK_WAIT_LOG_S = 30.0

    def __init__(
        self, log: BjLog, bridge: Any, name: str = 'BRIDGE', period_s: float = 0.002
    ) -> None:
        super().__init__(name, log, period_s)
        self.bridge = bridge  # client of the router: provide, notify, and more (see above)
        self.failure_restart_s = self.FAILURE_RESTART_S
        # The link held by another process is not a fault of this one: it is
        # asked again every half second, for as long as a take-over may take.
        self.error_policy_by_reason[REASON_LINK_NOT_OWNED] = ErrorPolicy(
            8, 0.5, self.FAILURE_RESTART_S
        )
        self.topics: list[BridgeTopic] = []
        self._connected = False
        self._registered = False
        self._next_topic = 0
        self._tx: tuple[BridgeTopic, str, bytes] | None = None  # (topic, user name, frame)
        self.add_state(S.WAIT_FOR_LINK, 'WAIT_FOR_LINK', self.state_wait_for_link, quiet=True)
        self._link_asked = 0.0
        self._waiting = False  # the wait for the link was already told in the log
        self._link_wait_logged = 0.0
        self.add_state(S.RECEIVE, 'RECEIVE', self.state_receive, quiet=True)
        self.add_state(S.TRANSMIT, 'TRANSMIT', self.state_transmit, quiet=True)
        self.add_state(S.BRIDGE_RESTART, 'BRIDGE_RESTART')

    def topic(self, name: str, rx_method: str, tx_method: str) -> BridgeTopic:
        """Create a topic: a view of the Bridge for one user."""
        topic = BridgeTopic(self, name, rx_method, tx_method)
        self.topics.append(topic)
        return topic

    def is_ready(self) -> bool:
        """Return True when the channel is open and can carry frames."""
        return self._registered and self.state in (ST_IDLE, S.RECEIVE, S.TRANSMIT)

    def frame_in_flight(self) -> bool:
        """Return True while a frame taken from a user is not yet handed to the router."""
        return self._tx is not None

    def release(self) -> None:
        """Free the resources of the machine at once: the link is given back."""
        self._tx = None
        self._registered = False
        for topic in self.topics:
            topic.inbox.clear()
            if topic.provided:
                topic.provided = False
                if hasattr(self.bridge, 'unprovide'):
                    self.say('library call: unprovide(%s)' % topic.rx_method)
                    try:
                        self.bridge.unprovide(topic.rx_method)
                    except Exception as exc:  # the router may be gone: nothing to give back
                        self.say('unprovide %s failed: %r' % (topic.rx_method, exc))

    def close(self) -> None:
        """Give the link back and close the connection to the router. For the end of a process."""
        self.release()
        if self._connected and hasattr(self.bridge, 'disconnect'):
            self.say('library call: disconnect()')
            try:
                self.bridge.disconnect()
            except Exception as exc:
                self.say('disconnect failed: %r' % (exc,))
        self._connected = False

    def state_init(self, now: float) -> None:
        """Handle state INIT: give the methods back, clear the queues."""
        self.release()
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: connect, then ask for the receive methods, one call per pass."""
        if not self._connected and hasattr(self.bridge, 'connect'):
            self.say('library call: connect(timeout=%.2f s)' % self.CONNECT_TIMEOUT_S)
            try:
                reached = bool(self.bridge.connect(timeout=self.CONNECT_TIMEOUT_S))
            except Exception as exc:
                self.fail('router not reachable: %r' % (exc,), REASON_CHANNEL_NOT_READY)
                return
            if not reached:
                self.fail('router not reachable: connect returned false', REASON_CHANNEL_NOT_READY)
                return
            self._connected = True
            return
        for topic in self.topics:
            if topic.provided:
                continue
            self.say('library call: provide(%s) for topic %s' % (topic.rx_method, topic.name))
            try:
                self.bridge.provide(topic.rx_method, topic.on_bridge_frame)
            except ValueError as exc:
                self._wait_for_link(now, topic.rx_method, exc)
                return
            except Exception as exc:
                self._connected = False  # the connection is asked again at the next attempt
                self.fail('provide %s: %r' % (topic.rx_method, exc), REASON_IO_ERROR)
                return
            topic.provided = True
            return
        self._registered = True
        self._waiting = False
        self.operational()
        self.change_machine_state(ST_IDLE, True)

    def _wait_for_link(self, now: float, method: str, refusal: Exception) -> None:
        """Leave SETUP for WAIT_FOR_LINK: what was taken is given back, the rest is awaited."""
        self.release()
        self.error_reason_id = REASON_LINK_NOT_OWNED
        self.last_error = 'link not owned, %s refused: %s' % (method, refusal)
        self._link_asked = now
        if self._waiting:  # a new attempt that was refused again: said once, not every time
            self.change_machine_state(S.WAIT_FOR_LINK, True)
            return
        self._waiting = True
        self._link_wait_logged = now
        self.change_machine_state(S.WAIT_FOR_LINK, True, self.last_error, REASON_LINK_NOT_OWNED)

    def waiting_for_link(self) -> bool:
        """
        Return True while another process owns the link and this one waits for it.

        It holds also while the methods are being asked again after a refusal:
        the users of the channel would otherwise meet, between two waits, a
        channel that is neither ready nor awaited (finding F-7).
        """
        return self.state == S.WAIT_FOR_LINK or (self._waiting and self.state == ST_SETUP)

    def state_wait_for_link(self, now: float) -> None:
        """Handle state WAIT_FOR_LINK. Precondition: the router methods are free."""
        if now - self._link_asked < self.LINK_RETRY_S:
            return
        if now - self._link_wait_logged >= self.LINK_WAIT_LOG_S:
            self._link_wait_logged = now
            self.say('still waiting for the link: another process owns it')
        self.change_machine_state(ST_SETUP, False)  # SETUP asks again, one call per pass

    def state_stopping(self, now: float) -> None:
        """
        Handle state STOPPING: send what is queued, then give the methods back.

        The machines that use the channel are stopped before it: their last
        lines (zero speed for the base) are still in the queues. One line per
        pass; after STOPPING_TIMEOUT_S the methods are given back anyway.
        """
        pending = self._tx is not None or (self._registered and self._pick_next_frame())
        if pending and self.in_state_for(now) <= self.STOPPING_TIMEOUT_S:
            self._transmit_one(stopping=True)
            return
        self.release()
        self.change_machine_state(ST_STOPPED, True)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: pick the next piece of work."""
        if any(topic.inbox for topic in self.topics):
            self.change_machine_state(S.RECEIVE, True)
        elif self._tx is not None or self._pick_next_frame():
            self.change_machine_state(S.TRANSMIT, True)

    def state_receive(self, now: float) -> None:
        """Handle state RECEIVE: move received frames to the users of their topic."""
        for topic in self.topics:
            for _ in range(min(len(topic.inbox), 32)):  # bounded work per call
                frame = topic.inbox.popleft()
                if isinstance(frame, str):
                    frame = frame.encode('utf-8', errors='replace')
                frame = bytes(frame).rstrip(b'\r\n')
                if not frame:
                    continue
                topic.rx_frames += 1
                for tap in topic.taps:
                    tap('RX', frame, '')
                for user in topic.users:
                    if user.listens:
                        user.deliver(frame)
        self.change_machine_state(ST_IDLE, True)

    def _transmit_one(self, stopping: bool = False) -> bool:
        """
        Send the frame that was picked; return False when the router refuses.

        A refusal is an error of the channel, except while stopping: there the
        line is dropped with a log line, and the stop goes on.
        """
        if self._tx is None:
            return True
        topic, user_name, frame = self._tx
        text = frame.decode('utf-8', errors='replace').rstrip('\r\n')
        try:
            self.bridge.notify(topic.tx_method, text)
        except Exception as exc:
            self._connected = False  # the connection is asked again at the next attempt
            self._tx = None
            if stopping:
                self.say(
                    'notify %s failed while stopping, line dropped: %r' % (topic.tx_method, exc)
                )
            else:
                self.fail('notify %s: %r' % (topic.tx_method, exc), REASON_IO_ERROR)
            return False
        topic.tx_frames += 1
        for tap in topic.taps:
            tap('TX', text.encode('utf-8'), user_name)
        self._tx = None
        return True

    def state_transmit(self, now: float) -> None:
        """Handle state TRANSMIT: send one queued frame."""
        if self._transmit_one():
            self.change_machine_state(ST_IDLE, True)

    def _pick_next_frame(self) -> bool:
        """Take the next frame to send, serving the users in turn."""
        pairs = [(topic, user) for topic in self.topics for user in topic.users]
        count = len(pairs)
        for step in range(count):
            topic, user = pairs[(self._next_topic + step) % count]
            if user.tx:
                self._tx = (topic, user.name, user.tx.popleft())
                self._next_topic = (self._next_topic + step + 1) % count
                return True
        return False
