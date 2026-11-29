# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the queue and of the parser between the log of the machines and ROS."""

import pytest

from blackjack_base.core.bj_log import BjLog
from blackjack_base.ros.log_sink import ERROR
from blackjack_base.ros.log_sink import FATAL
from blackjack_base.ros.log_sink import INFO
from blackjack_base.ros.log_sink import LogSink
from blackjack_base.ros.log_sink import parse
from blackjack_base.ros.log_sink import WARN


def line(module: str, state: str, message: str) -> str:
    """Return one line as the log of the machines writes it."""
    return BjLog(to_stdout=False).write(module, state, message)


@pytest.mark.req('BJ-SRS-LOG-001', 'BJ-SRS-LOG-003')
def test_the_four_fields_and_the_reason_are_taken_apart() -> None:
    """Module, state number and name, message, and the reason of a state change."""
    record = parse(
        line(
            'bj/UGV02',
            '60 LINK_LOST',
            '20 IDLE -> 60 LINK_LOST / reason 8 FEEDBACK_LOST / no feedback',
        ),
        123,
    )
    assert (record.time_ns, record.module, record.state, record.state_name) == (
        123,
        'bj/UGV02',
        60,
        'LINK_LOST',
    )
    assert record.message.startswith('20 IDLE -> 60 LINK_LOST')
    assert record.reason_id == 8 and record.level == INFO and record.source_uptime_ms == 0


@pytest.mark.req('BJ-SRS-LOG-003')
def test_the_level_follows_the_state_and_the_message() -> None:
    """ERROR and FAILURE states, the stop latch, refusals and trips are not INFO."""
    assert parse(line('m', '99999 ERROR', 'error 1 of 3'), 0).level == ERROR
    assert parse(line('m', '10000 FAILURE', 'machine stopped'), 0).level == FATAL
    assert parse(line('m', '9000 EMERGENCY', 'emergency in force'), 0).level == WARN
    assert parse(line('m', '20 IDLE', 'command refused: stamp out of range'), 0).level == WARN
    assert parse(line('m', '20 IDLE', 'unprovide bj_uart_rx failed: OSError()'), 0).level == ERROR
    assert (
        parse(line('bj/EMERGENCY', 'ACTIVE', 'emergency raised by test: asked'), 0).level == WARN
    )
    assert parse(line('m', '20 IDLE', 'first feedback received'), 0).level == INFO


@pytest.mark.req('BJ-SRS-LOG-005')
def test_a_line_of_the_sketch_keeps_its_clock_in_a_field() -> None:
    """The clock of the sketch leaves the text and goes to its own field."""
    record = parse(
        line('bj/SKETCH-BRIDGE', '20', 'watchdog tripped: no alive (sketch clock 4120 ms)'), 0
    )
    assert record.message == 'watchdog tripped: no alive'
    assert record.source_uptime_ms == 4120
    assert record.state == 20 and record.state_name == ''  # the sketch sends the number only
    assert record.level == WARN


@pytest.mark.req('BJ-SRS-LOG-001')
def test_a_state_that_is_not_a_number_and_a_short_line_are_accepted() -> None:
    """Lines of the composition (state BUILD) and a damaged line do not stop the sink."""
    record = parse(line('bj/MAIN', 'BUILD', 'creating the machines'), 0)
    assert record.state == 0 and record.state_name == 'BUILD'
    record = parse('only one field', 5)
    assert record.module == '' and record.message == '' and record.time_ns == 5


@pytest.mark.req('BJ-SRS-LOG-008')
def test_a_full_queue_drops_and_counts() -> None:
    """Taking a line never waits; what does not fit is counted."""
    sink = LogSink(depth=3)
    for index in range(5):
        sink.take(line('m', '20 IDLE', 'line %d' % index), index)
    assert sink.taken == 3 and sink.dropped == 2
    first = sink.records(at_most=2)
    assert [record.message for record in first] == ['line 0', 'line 1']
    assert [record.message for record in sink.records()] == ['line 2']
    assert sink.records() == []
