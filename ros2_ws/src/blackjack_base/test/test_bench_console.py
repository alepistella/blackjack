# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the bench terminal: the line channel on standard input and its console."""

import io
import os
import sys
from typing import Any

import pytest

from blackjack_base.channels.stdio_channel_manager import StdioChannelManager
from blackjack_base.core.bj_log import BjLog
from blackjack_base.core.bj_states import OperatorConsoleStates
from blackjack_base.core.bj_states import ST_ERROR
from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.core.bj_states import StdioChannelStates
from blackjack_base.machines.operator_console import OperatorConsole

# Not run on Windows: the terminal of the bench console is read with select on a pipe: Linux only.
pytestmark = pytest.mark.skipif(sys.platform == 'win32', reason='needs a Linux device')


class FakeBoard:
    """Stands for the driver machine: it records what the console asks."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.telemetry: dict[str, dict[str, Any]] = {}
        self.feedback_frames = 7
        self.operational = True

    def request_velocity(self, linear: float, angular: float) -> bool:
        """Record a velocity request."""
        self.calls.append(('velocity', linear, angular))
        return True

    def request_wheel_speeds(self, left: float, right: float) -> bool:
        """Record a request by track speeds."""
        self.calls.append(('wheels', left, right))
        return False

    def request_raw(self, command: dict, reply_type: int | None = None) -> bool:
        """Record a raw command."""
        self.calls.append(('raw', command, reply_type))
        return True

    def request_emergency_stop(self) -> bool:
        """Record a request of the stop latch."""
        self.calls.append(('estop',))
        return True

    def request_reset_emergency(self) -> bool:
        """Record a release of the stop latch."""
        self.calls.append(('reset',))
        return True

    def is_operational(self) -> bool:
        """Return whether the machine is in normal operation."""
        return self.operational

    def feedback_age(self, now: float) -> float | None:
        """Return the age of the feedback."""
        return 0.02

    def state_text(self) -> str:
        """Return the state as text."""
        return '20 IDLE'


class FakeLink:
    """Stands for the channel manager of the link: taps and counters."""

    name = 'bj/TTY'

    def __init__(self) -> None:
        self.taps: list = []
        self.rx_frames = 0
        self.tx_frames = 0


class Bench:
    """The line channel on a pipe in place of the keyboard, and the console."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, summary_every_s: float = 0.0) -> None:
        read_end, self.write_end = os.pipe()
        self.keyboard = os.fdopen(read_end, 'rb', buffering=0)
        monkeypatch.setattr('sys.stdin', self.keyboard)
        self.log = BjLog(to_stdout=False)
        self.lines = StdioChannelManager(self.log, name='bj/STDIO')
        self.link = FakeLink()
        self.board = FakeBoard()
        self.console = OperatorConsole(
            self.log, self.lines, self.link, self.board, summary_every_s=summary_every_s
        )
        self.now = 10.0

    def type(self, text: str) -> None:  # noqa: A003  what the operator does
        """Type some text on the keyboard."""
        os.write(self.write_end, text.encode('utf-8'))

    def run(self, passes: int = 12) -> None:
        """Run the two machines for some passes of 50 ms."""
        for _ in range(passes):
            self.now += 0.05
            self.lines.loop_manager(self.now)
            self.console.loop_manager(self.now)

    def logged(self, part: str) -> bool:
        """Return True when a log line contains a text."""
        return any(part in line for line in self.log.ring)

    def close(self) -> None:
        """Close the pipe."""
        for close in (lambda: os.close(self.write_end), self.keyboard.close):
            try:
                close()
            except OSError:
                pass


@pytest.fixture
def bench(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    """Give a test the bench, started, and close it afterwards."""
    one = Bench(monkeypatch)
    one.run()
    yield one
    one.close()


@pytest.mark.req('BJ-SRS-QLT-003')
def test_typed_lines_reach_the_console_one_by_one(bench: Bench) -> None:
    """The channel splits the input into lines; empty lines are dropped."""
    assert bench.lines.state == ST_IDLE and bench.console.state == ST_IDLE
    assert bench.lines.is_ready()
    assert bench.lines.wake_fd() == bench.keyboard.fileno()
    bench.type('v 0.1 -0.2\n\n  stop  \nv 0.3')
    bench.run()
    assert bench.board.calls == [('velocity', 0.1, -0.2), ('velocity', 0.0, 0.0)]
    bench.type(' 0\n')  # the rest of the line that was not complete
    bench.run()
    assert bench.board.calls[-1] == ('velocity', 0.3, 0.0)


@pytest.mark.req('BJ-SRS-SAF-022', 'BJ-SRS-ODO-010')
def test_the_commands_of_the_operator_reach_the_driver(bench: Bench) -> None:
    """Stop latch, raw commands with their reply type, track speeds."""
    bench.type('estop\nreset\n{"T":126}\n{"T":130}\n{"T":132,"IO4":255}\nw 0.1 0.1\n')
    bench.run(20)
    assert bench.board.calls == [
        ('estop',),
        ('reset',),
        ('raw', {'T': 126}, 1002),
        ('raw', {'T': 130}, None),
        ('raw', {'T': 132, 'IO4': 255}, None),
        ('wheels', 0.1, 0.1),
    ]


@pytest.mark.req('BJ-SRS-QLT-003')
def test_what_is_not_understood_is_said_and_nothing_is_sent(bench: Bench) -> None:
    """A wrong word, a wrong number and JSON that is not a command are refused."""
    bench.type('fly\nv fast 0\n{"X":1}\n[1]\n{bad json\nraw sometimes\n')
    bench.run(20)
    assert bench.board.calls == []
    assert bench.logged('not understood: fly')
    assert bench.logged("rejected 'v fast 0'")
    assert bench.logged('a command is a JSON object with the key T')
    assert bench.logged('not understood: [1]')
    assert bench.logged('not understood: raw sometimes')


@pytest.mark.req('BJ-SRS-LNK-008')
def test_the_raw_view_of_the_link_has_three_levels(bench: Bench) -> None:
    """Commands only, everything, or nothing; feedback lines are hidden by default."""
    tap = bench.link.taps[0]
    tap('RX', b'{"T":1001,"L":0}', '')
    tap('TX', b'{"T":13,"X":0.1,"Z":0}', 'bj/UGV02')
    assert not bench.logged('"T":1001') and bench.logged('"T":13')
    bench.type('raw all\n')
    bench.run()
    tap('RX', b'{"T":1001,"L":1}', '')
    assert bench.logged('{"T":1001,"L":1}')
    bench.type('raw off\n')
    bench.run()
    tap('TX', b'{"T":999}', 'bj/UGV02')
    assert not bench.logged('"T":999')


@pytest.mark.req('BJ-SRS-QLT-003')
def test_the_telemetry_is_printed_by_domain(bench: Bench) -> None:
    """One line per domain, or a note when nothing has arrived yet."""
    bench.type('tel\n')
    bench.run()
    assert bench.logged('no telemetry yet')
    bench.board.telemetry = {'power': {'v': 1228}, 'motion': {'L': 0, 'R': 0}}
    bench.type('tel\n')
    bench.run()
    assert bench.logged('telemetry motion: {"L":0,"R":0}')
    assert bench.logged('telemetry power: {"v":1228}')
    assert bench.console.state == ST_IDLE


@pytest.mark.req('BJ-SRS-DRV-010')
def test_quit_sends_zero_speed_and_waits_for_it_to_leave(bench: Bench) -> None:
    """The console ends when the zero speed is on the link, not before."""
    bench.type('quit\n')
    bench.run(6)
    assert bench.board.calls == [('velocity', 0.0, 0.0)]
    assert bench.console.state == OperatorConsoleStates.LEAVE
    assert not bench.console.finished
    bench.link.tx_frames += 1
    bench.run(2)
    assert bench.console.finished


@pytest.mark.req('BJ-SRS-DRV-010')
def test_the_end_of_the_input_ends_the_console(bench: Bench) -> None:
    """A closed keyboard is a quit; with the driver not in operation nothing is awaited."""
    os.close(bench.write_end)
    bench.board.operational = False
    bench.run(6)
    assert bench.lines.end_of_input
    assert bench.lines.wake_fd() is None
    assert bench.console.finished
    bench.console.release()
    assert bench.link.taps == [] and bench.lines.users == []


@pytest.mark.req('BJ-SRS-QLT-003')
def test_a_summary_of_the_link_is_written_at_its_period(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every few seconds the console says how the link is doing."""
    bench = Bench(monkeypatch, summary_every_s=1.0)
    bench.run(30)
    assert bench.logged('link summary: board 20 IDLE, feedback frames 7, last 0.02 s ago')
    bench.close()


@pytest.mark.req('BJ-SRS-QLT-003')
def test_no_standard_input_is_an_error_of_the_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    """The channel goes to ERROR, as every machine does, and says why."""
    monkeypatch.setattr('sys.stdin', io.StringIO('no file descriptor here'))
    log = BjLog(to_stdout=False)
    lines = StdioChannelManager(log)
    lines.loop_manager(1.0)
    lines.loop_manager(1.05)
    assert lines.state == ST_ERROR
    assert any('standard input not available' in line for line in log.ring)
    assert not lines.is_ready()


@pytest.mark.req('BJ-SRS-QLT-004')
def test_a_state_reached_with_the_input_closed_is_an_error(bench: Bench) -> None:
    """IDLE and RECEIVE check what they need before they use it."""
    bench.lines.fd = None
    bench.lines.loop_manager(bench.now + 0.05)
    assert bench.lines.state == ST_ERROR
    other = StdioChannelManager(bench.log)
    other.state = StdioChannelStates.RECEIVE  # reached by a defect: the state must notice
    other.loop_manager(1.0)
    assert other.state == ST_ERROR
