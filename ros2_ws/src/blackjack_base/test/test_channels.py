# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the port of a channel user and of the manager of the router channel."""

import pytest

from blackjack_base.channels.bj_channel_user import BjChannelUser
from blackjack_base.channels.bridge_channel_manager import BridgeChannelManager
from blackjack_base.core.bj_log import BjLog
from blackjack_base.core.bj_states import BridgeChannelStates
from blackjack_base.core.bj_states import REASON_LINK_NOT_OWNED
from blackjack_base.core.bj_states import ST_ERROR
from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.core.bj_states import ST_SETUP
from blackjack_base.core.bj_states import ST_STOPPED

WAITING = BridgeChannelStates.WAIT_FOR_LINK


class Router:
    """Stands for the router library: it records, and it can be made to fail."""

    def __init__(self) -> None:
        self.handlers: dict = {}
        self.sent: list[tuple[str, str]] = []
        self.broken = False

    def provide(self, method: str, handler) -> None:  # noqa: ANN001
        """Register the handler of a method."""
        self.handlers[method] = handler

    def notify(self, method: str, text: str) -> None:
        """Take a line for the sketch, or fail as a closed socket does."""
        if self.broken:
            raise OSError('socket closed')
        self.sent.append((method, text))


def run(manager: BridgeChannelManager, passes: int = 20, start: float = 1.0) -> None:
    """Run the manager for some passes."""
    for index in range(passes):
        manager.loop_manager(start + 0.002 * index)


@pytest.mark.req('BJ-SRS-LNK-009', 'BJ-SRS-LOG-008')
def test_a_full_queue_refuses_and_counts() -> None:
    """Sending never waits: a frame that does not fit is refused or dropped, and counted."""
    user = BjChannelUser('test', rx_depth=2, tx_depth=2)
    assert user.send(b'a') and user.send(b'b')
    assert not user.send(b'c')
    assert user.tx_refused == 1
    for frame in (b'1', b'2', b'3'):
        user.deliver(frame)
    assert user.rx_dropped == 1
    assert user.receive() == b'2' and user.receive() == b'3' and user.receive() is None


@pytest.mark.req('BJ-SRS-LNK-001')
def test_lines_travel_both_ways_through_the_router() -> None:
    """A line from the sketch reaches the users that listen; a line of a user is sent."""
    router = Router()
    manager = BridgeChannelManager(BjLog(to_stdout=False), router)
    uart = manager.topic('UART', 'bj_uart_rx', 'bj_uart_tx')
    mcu = manager.topic('MCU-LINK', 'bj_mcu_status', 'bj_mcu_cmd')
    driver = uart.open_user('driver')
    alive = mcu.open_user('alive', listen=False)
    status = mcu.open_user('mcu')
    seen = []
    uart.taps.append(lambda direction, frame, user: seen.append((direction, frame, user)))
    run(manager)
    assert manager.state == ST_IDLE and uart.is_ready()
    router.handlers['bj_uart_rx']('{"T":1001}\r\n')
    router.handlers['bj_mcu_status'](b'{"fw":"0.6.0"}')
    router.handlers['bj_mcu_status']('\r\n')  # an empty line is dropped
    driver.send(b'{"T":0}\n')
    alive.send(b'alive')
    run(manager)
    assert driver.receive() == b'{"T":1001}'
    assert status.receive() == b'{"fw":"0.6.0"}' and status.receive() is None
    assert alive.receive() is None  # it only sends
    assert router.sent == [('bj_uart_tx', '{"T":0}'), ('bj_mcu_cmd', 'alive')]
    assert seen == [('RX', b'{"T":1001}', ''), ('TX', b'{"T":0}', 'driver')]
    assert (uart.rx_frames, uart.tx_frames, mcu.rx_frames, mcu.tx_frames) == (1, 1, 1, 1)
    uart.close_user(driver)
    uart.close_user(driver)  # closing twice is harmless
    assert uart.users == []


@pytest.mark.req('BJ-SRS-QLT-003')
def test_a_router_that_refuses_a_line_is_an_error_of_the_channel() -> None:
    """The manager goes to ERROR with the reason, and is not ready meanwhile."""
    router = Router()
    log = BjLog(to_stdout=False)
    manager = BridgeChannelManager(log, router)
    uart = manager.topic('UART', 'bj_uart_rx', 'bj_uart_tx')
    user = uart.open_user('driver')
    run(manager)
    router.broken = True
    user.send(b'{"T":0}\n')
    run(manager, passes=6, start=2.0)
    assert manager.state == ST_ERROR
    assert not uart.is_ready()
    assert any('notify bj_uart_tx' in line and 'socket closed' in line for line in log.ring)


class SharedRouter:
    """Stands for the router service: a method has one provider at a time."""

    def __init__(self) -> None:
        self.owners: dict[str, 'RouterClient'] = {}


class RouterClient:
    """One connection to the shared router, with the calls of the client library."""

    def __init__(self, router: SharedRouter, reachable: bool = True) -> None:
        self.router = router
        self.reachable = reachable
        self.connected = False
        self.handlers: dict = {}
        self.sent: list[tuple[str, str]] = []
        self.calls: list[str] = []

    def connect(self, timeout: float | None = None) -> bool:
        """Open the connection, when the router is there."""
        self.calls.append('connect')
        self.connected = self.reachable
        return self.connected

    def disconnect(self) -> None:
        """Close the connection; the router forgets what this client provided."""
        self.calls.append('disconnect')
        self.connected = False
        for method in [m for m, owner in self.router.owners.items() if owner is self]:
            del self.router.owners[method]

    def provide(self, method: str, handler) -> None:  # noqa: ANN001
        """Ask to provide a method; refused while another client provides it."""
        self.calls.append('provide ' + method)
        if self.router.owners.get(method, self) is not self:
            raise ValueError('Method %s is already provided by another client' % method)
        self.router.owners[method] = self
        self.handlers[method] = handler

    def unprovide(self, method: str) -> None:
        """Stop providing a method."""
        self.calls.append('unprovide ' + method)
        if self.router.owners.get(method) is self:
            del self.router.owners[method]

    def notify(self, method: str, text: str) -> None:
        """Send a line to the sketch."""
        self.sent.append((method, text))


def owner(router: SharedRouter, log: BjLog, reachable: bool = True) -> tuple:
    """Return a manager with the two topics of the link, its client and its topics."""
    client = RouterClient(router, reachable)
    manager = BridgeChannelManager(log, client)
    uart = manager.topic('UART', 'bj_uart_rx', 'bj_uart_tx')
    mcu = manager.topic('MCU-LINK', 'bj_mcu_status', 'bj_mcu_cmd')
    return manager, client, uart, mcu


def run_until(manager: BridgeChannelManager, state: int, start: float, seconds: float) -> float:
    """Run until the manager is in a state; return the time, or fail the test."""
    now = start
    while now - start <= seconds:
        manager.loop_manager(now)
        if manager.state == state:
            return now
        now += 0.002
    raise AssertionError('state %d not reached: %s' % (state, manager.state_text()))


@pytest.mark.req('BJ-SRS-LNK-002', 'BJ-SRS-LOG-007')
def test_the_methods_are_asked_at_set_up_and_a_refusal_is_link_not_owned() -> None:
    """While another client provides them the manager is in error and not ready."""
    router = SharedRouter()
    log = BjLog(to_stdout=False)
    first, first_client, first_uart, _ = owner(router, log)
    run_until(first, ST_IDLE, 1.0, 0.1)
    assert first_client.calls == ['connect', 'provide bj_uart_rx', 'provide bj_mcu_status']
    assert sum(1 for line in log.ring if 'library call' in line) == 3  # one before each call
    second, second_client, second_uart, _ = owner(router, log)
    run_until(second, WAITING, 1.0, 0.1)
    assert not second_uart.is_ready() and second_uart.waiting_for_owner()
    assert second.error_reason_id == REASON_LINK_NOT_OWNED and second.error_count == 0
    assert any('link not owned' in line and 'already provided' in line for line in log.ring)
    lines = len(log.ring)
    for index in range(30000):  # one minute of waiting: asked again, told once in a while
        second.loop_manager(2.0 + 0.002 * index)
        # Also while it asks again: a user never sees a channel that is neither ready nor
        # awaited, which it would take for a fault after its own time-out (finding F-7).
        assert second_uart.waiting_for_owner(), second.state
    assert second.state in (WAITING, ST_SETUP)
    assert second_client.calls.count('provide bj_uart_rx') >= 25
    told = [line for line in list(log.ring)[lines:] if 'library call' not in line]
    assert len(told) <= 3 and any('still waiting for the link' in line for line in told)
    assert 'provide bj_uart_rx' in second_client.calls
    assert router.owners['bj_uart_rx'] is first_client  # nothing was taken from the owner
    assert first_uart.is_ready()


@pytest.mark.req('BJ-SRS-LNK-003', 'BJ-SRS-LNK-010')
def test_a_stop_releases_the_methods_and_the_next_owner_takes_them_within_3_s() -> None:
    """The line still queued is sent, the methods are released, the other side takes over."""
    router = SharedRouter()
    log = BjLog(to_stdout=False)
    first, first_client, first_uart, _ = owner(router, log)
    second, second_client, second_uart, _ = owner(router, log)
    run_until(first, ST_IDLE, 1.0, 0.1)
    run_until(second, WAITING, 1.0, 0.1)  # it wants the link and does not get it
    user = first_uart.open_user('driver')
    user.send(b'{"T":13,"X":0.0,"Z":0.0}\n')
    first.request_stop()
    released = run_until(first, ST_STOPPED, 2.0, 0.5)
    assert first_client.sent == [('bj_uart_tx', '{"T":13,"X":0.0,"Z":0.0}')]
    assert first_client.calls[-2:] == ['unprovide bj_uart_rx', 'unprovide bj_mcu_status']
    assert router.owners == {}
    assert not first_uart.is_ready()
    taken = run_until(second, ST_IDLE, released, 3.0)
    assert taken - released <= 3.0
    assert router.owners['bj_uart_rx'] is second_client and second_uart.is_ready()
    # And back: the first owner starts again once the second has stopped.
    second.request_stop()
    run_until(second, ST_STOPPED, taken, 0.5)
    first.request_start()
    run_until(first, ST_IDLE, taken + 0.5, 3.0)
    assert router.owners['bj_mcu_status'] is first_client


@pytest.mark.req('BJ-SRS-LNK-002')
def test_a_router_that_is_not_there_is_an_error_and_is_tried_again() -> None:
    """No connection: ERROR, then a new attempt from INIT; FAILURE is not the end."""
    router = SharedRouter()
    log = BjLog(to_stdout=False)
    manager, client, uart, _ = owner(router, log, reachable=False)
    run_until(manager, ST_ERROR, 1.0, 0.1)
    assert any('router not reachable' in line for line in log.ring)
    client.reachable = True
    run_until(manager, ST_IDLE, 1.1, 3.0)
    assert uart.is_ready()
    manager.close()
    assert client.calls[-1] == 'disconnect' and not uart.is_ready()


@pytest.mark.req('BJ-SRS-LNK-003')
def test_a_router_that_fails_during_the_stop_does_not_hold_the_stop() -> None:
    """The line that cannot be sent is dropped and said; the manager still stops."""
    router = Router()
    log = BjLog(to_stdout=False)
    manager = BridgeChannelManager(log, router)
    uart = manager.topic('UART', 'bj_uart_rx', 'bj_uart_tx')
    user = uart.open_user('driver')
    run(manager)
    router.broken = True
    user.send(b'{"T":13,"X":0.0,"Z":0.0}\n')
    manager.request_stop()
    run(manager, passes=10, start=2.0)
    assert manager.state == ST_STOPPED
    assert any('failed while stopping, line dropped' in line for line in log.ring)
