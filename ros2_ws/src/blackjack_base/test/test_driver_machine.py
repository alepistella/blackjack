# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the driver machine of the rover base, on a simulated channel and clock."""

import json

import pytest

from blackjack_base.core.bj_states import ST_EMERGENCY
from blackjack_base.core.bj_states import ST_FAILURE
from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.core.bj_states import ST_INIT
from blackjack_base.core.bj_states import ST_STOPPED
from blackjack_base.core.bj_states import Ugv02DriverBoardStates as S
from blackjack_base.models.command_limits import SpeedLimits
from driver_rig import DriverRig

VELOCITY = 13
STOP = 0
STOP_RESET = 999


def speeds(rig: DriverRig) -> list[tuple[float, float]]:
    """Return (X, Z) of the velocity lines sent to the base."""
    return [(line['X'], line['Z']) for _, line in rig.lines(VELOCITY)]


# ---------------------------------------------------------------- start


@pytest.mark.req('BJ-SRS-LNK-005')
def test_the_link_is_configured_at_every_set_up() -> None:
    """Echo off, feedback interval and continuous feedback are sent before IDLE."""
    rig = DriverRig(feedback_interval_ms=50)
    assert rig.run_until(ST_IDLE)
    setup = [line for _, line in rig.sent if line['T'] in (143, 142, 131)]
    assert setup == [{'T': 143, 'cmd': 0}, {'T': 142, 'cmd': 50}, {'T': 131, 'cmd': 1}]
    rig.clear()
    rig.driver.reset()
    assert rig.run_until(ST_IDLE)
    assert [line['T'] for _, line in rig.sent if line['T'] in (143, 142, 131)] == [143, 142, 131]


@pytest.mark.req('BJ-SRS-SAF-011', 'BJ-SRS-DRV-007')
def test_at_rest_zero_speed_is_sent_at_ten_hertz() -> None:
    """The command in force at the start is zero, and it is sent like any other."""
    rig = DriverRig()
    rig.start()
    rig.run(4.0)
    sent = speeds(rig)
    assert 36 <= len(sent) <= 44  # 10 Hz +-10 % over 4 s
    assert set(sent) == {(0.0, 0.0)}
    assert rig.driver.state == ST_IDLE


@pytest.mark.req('BJ-SRS-SAF-011')
def test_a_command_given_before_the_start_is_not_used() -> None:
    """What was asked while the machine was not in operation is refused, not kept."""
    rig = DriverRig()
    assert rig.driver.offer_command(0.3, 0.0, rig.now) == 'not in operation'
    rig.start()
    rig.run(1.0)
    assert set(speeds(rig)) == {(0.0, 0.0)}


# ---------------------------------------------------------------- commands


@pytest.mark.req('BJ-SRS-DRV-007', 'BJ-SRS-DRV-001')
def test_the_command_in_force_is_sent_at_ten_hertz() -> None:
    """A command renewed at 10 Hz reaches the base at 10 Hz, and the state is MOVING."""
    rig = DriverRig()
    rig.start()
    for _ in range(40):
        assert rig.driver.offer_command(0.2, -0.5, rig.now) is None
        rig.run(0.1)
    sent = speeds(rig)
    assert 36 <= len(sent) <= 44
    assert set(sent) == {(0.2, -0.5)}
    assert rig.driver.state == S.MOVING
    times = [when for when, _ in rig.lines(VELOCITY)]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert min(gaps) >= 0.089 and max(gaps) <= 0.111


@pytest.mark.req('BJ-SRS-DRV-007')
def test_commands_faster_than_ten_hertz_do_not_raise_the_rate() -> None:
    """A source at 50 Hz still gives 10 Hz on the link; the latest value is sent."""
    rig = DriverRig()
    rig.start()
    for index in range(200):
        rig.driver.offer_command(0.1 + 0.001 * (index % 50), 0.0, rig.now)
        rig.run(0.02)
    assert 36 <= len(speeds(rig)) <= 45


@pytest.mark.req('BJ-SRS-DRV-008')
def test_a_command_reaches_the_link_within_fifty_milliseconds() -> None:
    """At 10 Hz, 95 commands in 100 are handed to the channel within 50 ms."""
    rig = DriverRig()
    rig.start()
    delays = []
    for index in range(1000):
        value = round(0.1 + 0.0001 * index, 4)
        asked = rig.now
        rig.driver.offer_command(value, 0.0, rig.now)
        rig.run(0.1)
        first = [when for when, line in rig.lines(VELOCITY) if line['X'] == value]
        delays.append(first[0] - asked if first else 1.0)
    delays.sort()
    assert delays[949] <= 0.050


@pytest.mark.req('BJ-SRS-DRV-003')
def test_a_command_above_the_limits_is_scaled_by_one_factor() -> None:
    """Linear and angular speed keep their ratio when a limit is passed."""
    rig = DriverRig(limits=SpeedLimits(max_linear=0.50, max_angular=2.0, max_track=0.50))
    rig.start()
    assert rig.driver.offer_command(1.0, 2.0, rig.now) is None
    rig.run(0.2)
    linear, angular = speeds(rig)[-1]
    assert angular / linear == pytest.approx(2.0)
    assert abs(linear) + abs(angular) * 0.172 / 2.0 <= 0.50 + 1e-9
    assert linear <= 0.5 and angular <= 2.0


@pytest.mark.req('BJ-SRS-DRV-012')
def test_limits_above_the_hard_limits_are_refused_at_creation() -> None:
    """The machine is not created with limits that pass the hard ones."""
    with pytest.raises(ValueError, match='max_linear'):
        DriverRig(limits=SpeedLimits(max_linear=0.8))
    rig = DriverRig(limits=SpeedLimits(max_linear=0.1, max_angular=0.5, max_track=0.2))
    rig.start()
    rig.driver.offer_command(0.4, 0.0, rig.now)
    rig.run(0.2)
    assert speeds(rig)[-1] == (0.1, 0.0)


@pytest.mark.req('BJ-SRS-DRV-004', 'BJ-SRS-DRV-011')
def test_a_command_that_is_not_valid_is_refused_and_does_not_renew() -> None:
    """Not finite or out of the plane: refused, counted, and the time-out still runs."""
    rig = DriverRig()
    rig.start()
    assert rig.driver.offer_command(0.2, 0.0, rig.now) is None
    rig.run(0.3)
    for _ in range(4):  # 0.4 s more of commands that are refused
        assert rig.driver.offer_command(float('nan'), 0.0, rig.now) == 'value not valid'
        assert rig.driver.offer_command(0.2, 0.0, rig.now, others=(0.1, 0.0, 0.0, 0.0)) == (
            'value not valid'
        )
        rig.run(0.1)
    assert rig.driver.commands_refused == 8
    assert rig.driver.state == ST_IDLE  # the valid command is 0.7 s old: timed out
    assert speeds(rig)[-1] == (0.0, 0.0)


@pytest.mark.req('BJ-SRS-DRV-005')
def test_a_stamped_command_too_old_or_from_the_future_is_refused() -> None:
    """The stamp may differ from the time of the driver by 0.5 s at most."""
    rig = DriverRig()
    rig.start()
    assert rig.driver.offer_command(0.2, 0.0, rig.now, stamp_age=0.6) == 'stamp out of range'
    assert rig.driver.offer_command(0.2, 0.0, rig.now, stamp_age=-0.6) == 'stamp out of range'
    assert rig.driver.offer_command(0.2, 0.0, rig.now, stamp_age=float('nan')) == (
        'stamp out of range'
    )
    assert rig.driver.offer_command(0.2, 0.0, rig.now, stamp_age=0.5) is None
    assert rig.driver.offer_command(0.2, 0.0, rig.now, stamp_age=-0.5) is None
    assert rig.driver.commands_refused == 3


@pytest.mark.req('BJ-SRS-DRV-006')
def test_a_command_not_renewed_for_half_a_second_becomes_zero() -> None:
    """The command in force is replaced by zero speed, and zero is sent on."""
    rig = DriverRig()
    rig.start()
    rig.driver.offer_command(0.2, 0.0, rig.now)
    asked = rig.now
    rig.run(2.0)
    moving = [when for when, line in rig.lines(VELOCITY) if line['X'] != 0.0]
    assert max(moving) - asked <= 0.5 + 0.005
    assert max(moving) - asked >= 0.4
    assert rig.driver.state == ST_IDLE
    assert speeds(rig)[-1] == (0.0, 0.0)
    assert rig.driver.command_timeouts == 1


@pytest.mark.req('BJ-SRS-DRV-013')
def test_refusals_are_logged_once_per_second_for_each_cause() -> None:
    """A source that sends bad commands at 100 Hz does not fill the log."""
    rig = DriverRig()
    rig.start()
    for _ in range(300):  # 3 s
        rig.driver.offer_command(float('inf'), 0.0, rig.now)
        rig.driver.offer_command(0.1, 0.0, rig.now, stamp_age=2.0)
        rig.run(0.01)
    assert rig.driver.commands_refused == 600
    assert 3 <= rig.log_count('command refused: value not valid') <= 4
    assert 3 <= rig.log_count('command refused: stamp out of range') <= 4


# ---------------------------------------------------------------- lines of the base


@pytest.mark.req('BJ-SRS-LNK-004', 'BJ-SRS-LNK-009')
def test_lines_that_are_not_valid_are_counted_and_the_next_ones_are_read() -> None:
    """Text that is not JSON and lines longer than 512 characters are discarded."""
    rig = DriverRig()
    rig.start()
    before = rig.driver.feedback_frames
    rig.deliver('garbage {{{')
    rig.deliver('[1, 2, 3]')
    rig.deliver('{"T":1001,"pad":"' + 'x' * 600 + '"}')
    rig.deliver(json.dumps(rig.feedback_line()))
    rig.step()
    assert rig.driver.rx_invalid == 3
    assert rig.driver.feedback_frames == before + 1
    status = rig.driver.link_status(rig.now)
    assert status['rx_invalid'] == 3
    assert status['rx_lines'] >= 4
    assert status['rx_bytes'] > 600
    assert status['tx_lines'] >= 3
    assert status['rx_dropped'] == 0 and status['tx_dropped'] == 0


@pytest.mark.req('BJ-SRS-LNK-011')
def test_a_feedback_line_with_a_field_missing_is_not_used() -> None:
    """The line is counted as invalid and the values before it stay in force."""
    rig = DriverRig()
    rig.start()
    rig.feedback_on = False
    frames = rig.driver.feedback_frames
    line = rig.feedback_line()
    del line['odr']
    rig.deliver(json.dumps(line))
    line = rig.feedback_line()
    line['v'] = 'high'
    rig.deliver(json.dumps(line))
    rig.step()
    assert rig.driver.rx_invalid == 2
    assert rig.driver.feedback_frames == frames


@pytest.mark.req('BJ-SRS-LNK-008')
def test_every_line_in_both_directions_is_given_to_the_listeners() -> None:
    """A listener receives direction, time and text of each line of the link."""
    rig = DriverRig()
    seen = []
    rig.driver.listeners.append(
        lambda kind, payload: seen.append((kind, payload)) if kind == 'line' else None
    )
    rig.start()
    rig.run(0.3)
    received = [payload for _, payload in seen if payload[0] == 'RX']
    sent = [payload for _, payload in seen if payload[0] == 'TX']
    assert len(received) >= 5 and len(sent) >= 5
    assert json.loads(received[-1][2])['T'] == 1001
    assert json.loads(sent[-1][2])['T'] in (13, 126)
    assert all(isinstance(when, float) for _, when, _ in received + sent)


@pytest.mark.req('BJ-SRS-ODO-003', 'BJ-SRS-ODO-006')
def test_the_feedback_drives_the_odometry() -> None:
    """Counts become metres; a jump of a counter is counted and not travelled."""
    rig = DriverRig()
    rig.start()
    rig.driver.odometry.reset()
    rig.counts_per_feedback = (1, 1)  # 0.2 m/s
    rig.run(5.0)
    rig.counts_per_feedback = (0, 0)
    assert rig.driver.odometry.distance == pytest.approx(1.0, abs=0.03)
    assert rig.driver.feedback is not None
    assert rig.driver.feedback.voltage == pytest.approx(12.28)
    rig.left = 0
    rig.right = 0  # the base restarted
    rig.run(0.2)
    assert rig.driver.odometry.distance == pytest.approx(1.0, abs=0.03)
    assert rig.driver.link_status(rig.now)['odometer_jumps'] == 1


@pytest.mark.req('BJ-SRS-ODO-010')
def test_the_orientation_of_the_base_is_asked_at_five_hertz() -> None:
    """The driver asks with command 126 and keeps the quaternion of the answer."""
    rig = DriverRig()
    rig.start()
    rig.run(2.0)
    assert 9 <= len(rig.lines(126)) <= 11
    rig.deliver('{"T":1002,"q0":1.0,"q1":0.0,"q2":0.0,"q3":0.5}')
    rig.deliver('{"T":1002,"q0":"x"}')
    rig.step()
    assert rig.driver.orientation == (1.0, 0.0, 0.0, 0.5)
    assert rig.driver.rx_invalid == 1


@pytest.mark.req('BJ-SRS-DIA-003')
def test_the_feedback_rate_is_measured() -> None:
    """The rate is taken over the last second of valid feedback lines."""
    rig = DriverRig()
    rig.start()
    rig.run(2.0)
    assert rig.driver.link_status(rig.now)['feedback_rate_hz'] == pytest.approx(20.0, abs=1.0)


# ---------------------------------------------------------------- link lost


@pytest.mark.req('BJ-SRS-LNK-006', 'BJ-SRS-LNK-012', 'BJ-SRS-LNK-014', 'BJ-SRS-DRV-009')
def test_no_feedback_for_one_second_is_a_lost_link_and_the_base_is_stopped() -> None:
    """The state tells it at once, motion is refused, the stop goes out at 2 Hz."""
    rig = DriverRig()
    rig.start()
    rig.driver.offer_command(0.2, 0.0, rig.now)
    rig.run(0.2)
    rig.feedback_on = False
    silent_from = rig.now
    assert rig.run_until(S.LINK_LOST, timeout_s=2.0)
    assert 0.95 <= rig.now - silent_from <= 1.06
    assert rig.driver.link_status(rig.now)['link_lost'] is True
    rig.clear()
    assert rig.driver.offer_command(0.2, 0.0, rig.now) == 'link lost'
    rig.run(1.99)
    assert len(rig.lines(STOP)) == 4  # at once, then every 0.5 s
    assert all(line['X'] == 0.0 and line['Z'] == 0.0 for _, line in rig.lines(VELOCITY))


@pytest.mark.req('BJ-SRS-LNK-007', 'BJ-SRS-LNK-013')
def test_three_attempts_to_configure_then_failure_then_a_restart() -> None:
    """Attempts every 2.0 s; FAILURE after the third; INIT again 5.0 s later."""
    rig = DriverRig()
    rig.start()
    rig.feedback_on = False
    assert rig.run_until(S.LINK_LOST, timeout_s=2.0)
    lost_at = rig.now
    rig.clear()
    assert rig.run_until(ST_FAILURE, timeout_s=10.0)
    assert rig.now - lost_at == pytest.approx(6.0, abs=0.05)
    attempts = [when - lost_at for when, _ in rig.lines(131)]
    assert len(attempts) == 3
    assert attempts == pytest.approx([0.0, 2.0, 4.0], abs=0.05)
    failed_at = rig.now
    rig.clear()
    rig.feedback_on = True
    assert rig.run_until(ST_IDLE, timeout_s=10.0)
    assert rig.now - failed_at == pytest.approx(5.0, abs=0.3)
    assert rig.lines(VELOCITY) == [] or all(line['X'] == 0.0 for _, line in rig.lines(VELOCITY))


@pytest.mark.req('BJ-SRS-LNK-007', 'BJ-SRS-SAF-011')
def test_feedback_that_returns_ends_the_lost_link_with_zero_in_force() -> None:
    """The machine goes back to IDLE; the command of before the loss is not resumed."""
    rig = DriverRig()
    rig.start()
    rig.driver.offer_command(0.2, 0.0, rig.now)
    rig.run(0.1)
    rig.feedback_on = False
    assert rig.run_until(S.LINK_LOST, timeout_s=2.0)
    rig.run(1.0)
    rig.feedback_on = True
    rig._next_feedback = rig.now
    assert rig.run_until(ST_IDLE, timeout_s=0.2)
    rig.clear()
    rig.run(1.0)
    assert set(speeds(rig)) == {(0.0, 0.0)}
    assert rig.driver.error_count == 0


# ---------------------------------------------------------------- stop latch


@pytest.mark.req('BJ-SRS-SAF-003', 'BJ-SRS-SAF-004', 'BJ-SRS-SAF-014', 'BJ-SRS-DRV-009')
def test_the_stop_latch_stops_the_base_at_once_and_keeps_it_stopped() -> None:
    """Stop within 100 ms, repeated every 0.5 s, and no motion line until the release."""
    rig = DriverRig()
    rig.start()
    rig.driver.offer_command(0.3, 0.0, rig.now)
    rig.run(0.3)
    rig.clear()
    rig.emergency.request('test', 'stop latch set')
    set_at = rig.now
    rig.run(2.2)
    stops = [when for when, _ in rig.lines(STOP)]
    assert stops[0] - set_at <= 0.100
    assert len(stops) == 5  # at once, then at 0.5, 1.0, 1.5 and 2.0 s
    assert rig.lines(VELOCITY) == []
    assert rig.driver.state == ST_EMERGENCY
    assert rig.driver.offer_command(0.3, 0.0, rig.now) == 'stop latch set'
    rig.run(0.5)
    assert rig.lines(VELOCITY) == []


@pytest.mark.req('BJ-SRS-SAF-003')
def test_the_stop_does_not_wait_behind_the_commands_that_wait_in_the_channel() -> None:
    """A slow channel holds forty motion lines: the stop goes first and they are dropped."""
    rig = DriverRig()
    rig.start()
    rig.driver.offer_command(0.3, 0.0, rig.now)
    rig.run(0.3)
    port = rig.driver.port
    assert port is not None
    for _ in range(40):  # the channel manager did not take them yet
        port.tx.append(json.dumps({'T': VELOCITY, 'X': 0.3, 'Z': 0.0}).encode('ascii'))
    rig.emergency.request('test', 'stop latch set')
    for _ in range(3):  # the driver runs, the channel still takes nothing
        rig.now += 0.005
        rig.driver.loop_manager(rig.now)
    waiting = [json.loads(frame) for frame in port.tx]
    assert waiting and waiting[0] == {'T': STOP}
    assert [line for line in waiting if line['T'] == VELOCITY] == []
    assert port.tx_dropped == 40


@pytest.mark.req('BJ-SRS-DRV-006', 'BJ-SRS-DRV-010')
def test_zero_after_a_motion_does_not_wait_behind_the_motion_lines_in_the_channel() -> None:
    """Command not renewed, or stop of the node, with a slow channel: zero goes first."""
    for stop in ('time-out', 'stop of the node'):
        rig = DriverRig()
        rig.start()
        rig.driver.offer_command(0.3, 0.0, rig.now)
        rig.run(0.3)
        port = rig.driver.port
        assert port is not None
        for _ in range(40):  # the channel manager did not take them yet
            port.tx.append(json.dumps({'T': VELOCITY, 'X': 0.3, 'Z': 0.0}).encode('ascii'))
        if stop == 'stop of the node':
            rig.driver.request_stop()
        else:
            rig.now += 0.6  # longer than the time-out of a command
        for _ in range(4):  # the driver runs, the channel still takes nothing
            rig.now += 0.005
            rig.driver.loop_manager(rig.now)
        waiting = [json.loads(frame) for frame in port.tx]
        assert waiting and waiting[0] == {'T': VELOCITY, 'X': 0.0, 'Z': 0.0}, stop
        assert [line for line in waiting if line['T'] == VELOCITY and line['X']] == [], stop


@pytest.mark.req('BJ-SRS-DRV-006', 'BJ-SRS-SAF-003')
def test_at_rest_and_in_motion_no_line_is_dropped_from_the_channel() -> None:
    """Only a stop drops what waits: zero at rest and renewed commands drop nothing."""
    rig = DriverRig()
    rig.start()
    rig.run(1.0)
    rig.driver.offer_command(0.3, 0.0, rig.now)
    rig.run(0.4)
    port = rig.driver.port
    assert port is not None and port.tx_dropped == 0


@pytest.mark.req('BJ-SRS-SAF-007', 'BJ-SRS-SAF-017')
def test_after_the_release_the_base_is_reset_and_the_machine_restarts() -> None:
    """Reset of the stop of the base first, then INIT; motion comes only after it."""
    rig = DriverRig()
    rig.start()
    rig.emergency.request('test', 'stop latch set')
    rig.run(1.0)
    rig.clear()
    rig.emergency.release('test')
    passed_init = False
    for _ in range(4000):
        rig.step()
        passed_init = passed_init or rig.driver.state == ST_INIT
        if passed_init and rig.driver.state == ST_IDLE:
            break
    assert passed_init and rig.driver.state == ST_IDLE
    rig.driver.offer_command(0.2, 0.0, rig.now)
    rig.run(0.3)
    kinds = [line['T'] for _, line in rig.sent]
    first_motion = next(i for i, (_, line) in enumerate(rig.sent) if line.get('X', 0.0) != 0.0)
    assert STOP_RESET in kinds[:first_motion]
    assert kinds.index(STOP_RESET) < kinds.index(143)  # before the link is configured again


# ---------------------------------------------------------------- alive


@pytest.mark.req('BJ-SRS-SAF-008')
def test_the_alive_message_goes_out_at_five_hertz_in_every_state() -> None:
    """At rest, in emergency and with the link lost: the sketch always hears Linux."""
    rig = DriverRig()
    rig.start()
    rig.run(2.0)
    assert 9 <= len(rig.alive) <= 11
    assert {text for _, text in rig.alive} == {'alive'}
    rig.clear()
    rig.emergency.request('test', 'stop latch set')
    rig.run(2.0)
    assert 9 <= len(rig.alive) <= 11
    rig.emergency.release('test')
    rig.start()
    rig.feedback_on = False
    assert rig.run_until(ST_FAILURE, timeout_s=10.0)
    rig.clear()
    rig.run(2.0)
    assert 9 <= len(rig.alive) <= 11


# ---------------------------------------------------------------- battery


@pytest.mark.req('BJ-SRS-DIA-006', 'BJ-SRS-DRV-009')
def test_a_low_battery_for_five_seconds_locks_the_motion() -> None:
    """Below the ERROR threshold for 5 s: lock. Above the WARN threshold for 5 s: free."""
    rig = DriverRig(battery_warn_voltage=10.5, battery_error_voltage=9.9)
    rig.start()
    rig.voltage_counts = 985
    rig.run(4.0)
    rig.voltage_counts = 1000  # between the thresholds: the lock is not reached
    rig.run(2.0)
    assert rig.driver.state == ST_IDLE
    rig.voltage_counts = 985
    low_from = rig.now
    assert rig.run_until(S.BATTERY_LOCK, timeout_s=6.0)
    assert rig.now - low_from == pytest.approx(5.0, abs=0.1)
    assert rig.driver.link_status(rig.now)['battery_lock'] is True
    rig.clear()
    assert rig.driver.offer_command(0.2, 0.0, rig.now) == 'battery lock'
    rig.run(2.0)
    assert set(speeds(rig)) == {(0.0, 0.0)}
    assert 18 <= len(speeds(rig)) <= 22
    rig.voltage_counts = 1040  # above ERROR, below WARN: still locked
    rig.run(6.0)
    assert rig.driver.state == S.BATTERY_LOCK
    rig.voltage_counts = 1100
    high_from = rig.now
    assert rig.run_until(ST_IDLE, timeout_s=6.0)
    assert rig.now - high_from == pytest.approx(5.0, abs=0.1)
    assert rig.driver.offer_command(0.2, 0.0, rig.now) is None


# ---------------------------------------------------------------- stop of the machine


@pytest.mark.req('BJ-SRS-DRV-010', 'BJ-SRS-LCM-010', 'BJ-SRS-LNK-003')
def test_a_stop_of_the_machine_sends_zero_and_leaves_the_link() -> None:
    """Zero speed is the last line; then the channel is left and nothing is sent."""
    rig = DriverRig()
    rig.start()
    rig.driver.offer_command(0.3, 0.0, rig.now)
    rig.run(0.25)
    rig.clear()
    rig.driver.request_stop()
    assert rig.run_until(ST_STOPPED, timeout_s=1.0)
    assert rig.sent[-1][1] == {'T': 13, 'X': 0.0, 'Z': 0.0}
    assert rig.uart.users == [] and rig.mcu.users == []
    assert rig.driver.ros_lifecycle() == 'inactive'
    rig.clear()
    rig.run(1.0)
    assert rig.sent == [] and rig.alive == []
    assert rig.driver.offer_command(0.3, 0.0, rig.now) == 'not in operation'


@pytest.mark.req('BJ-SRS-LCM-010', 'BJ-SRS-LCM-009')
def test_a_stop_is_obeyed_in_every_state_and_a_start_begins_from_init() -> None:
    """In emergency, with the link lost, in FAILURE: the machine stops; then it starts."""
    for prepare in ('emergency', 'lost', 'failure', 'setup'):
        rig = DriverRig()
        if prepare != 'setup':
            rig.start()
        if prepare == 'emergency':
            rig.emergency.request('test', 'stop latch set')
            rig.run(0.2)
        elif prepare == 'lost':
            rig.feedback_on = False
            assert rig.run_until(S.LINK_LOST, timeout_s=2.0)
        elif prepare == 'failure':
            rig.feedback_on = False
            assert rig.run_until(ST_FAILURE, timeout_s=10.0)
        rig.driver.request_stop()
        assert rig.run_until(ST_STOPPED, timeout_s=1.0), prepare
        assert rig.uart.users == [], prepare
        rig.emergency.release('test')
        rig.feedback_on = True
        rig._next_feedback = rig.now
        rig.driver.request_start()
        assert rig.run_until(ST_IDLE, timeout_s=10.0), prepare


# ---------------------------------------------------------------- recordings


@pytest.mark.req('BJ-SRS-ODO-003', 'BJ-SRS-LNK-011')
def test_a_recording_of_the_real_base_passes_through_the_driver(vector) -> None:  # noqa: ANN001
    """Forward and back on the stand, 27 Nov 2026: every line is read, about 2 m travelled."""
    rig = DriverRig()
    rig.start()
    rig.feedback_on = False
    rig.driver.odometry.reset()
    received = [
        (when, line)
        for direction, when, line in vector('forward_backward')
        if direction == 'RX' and line is not None
    ]
    start = received[0][0]
    began = rig.now
    for when, line in received:
        while rig.now - began < when - start:
            rig.step()
        rig.deliver(json.dumps(line))
    rig.step()
    assert rig.driver.rx_invalid == 0
    assert 1.6 <= rig.driver.odometry.distance <= 2.4
    assert rig.driver.state in (ST_IDLE, S.MOVING)


@pytest.mark.req('BJ-SRS-LCM-010', 'BJ-SRS-QLT-003')
def test_a_listener_that_fails_during_the_stop_does_not_hold_the_stop() -> None:
    """Seen in the container on 28 Nov 2026: ROS already down when the last line was told."""
    rig = DriverRig()
    rig.start()

    def broken(kind: str, payload: object) -> None:
        raise RuntimeError('publisher gone')

    rig.driver.listeners.append(broken)
    rig.driver.request_stop()
    rig.run(0.1)
    assert rig.driver.state == ST_STOPPED
    assert rig.uart.users == []
    assert rig.log_count('exception while stopping, resources left at once') == 1


@pytest.mark.req('BJ-SRS-DRV-014')
def test_while_a_holder_has_the_authority_other_commands_are_refused() -> None:
    """The gamepad armed: a command of the console is refused, counted and logged."""
    rig = DriverRig()
    rig.start()
    rig.driver.hold_authority('gamepad', rig.now)
    assert rig.driver.offer_command(0.2, 0.0, rig.now) == 'another commander holds the authority'
    assert rig.driver.commands_refused == 1
    assert rig.log_count('command refused: another commander holds the authority') == 1
    assert rig.driver.command_in_force() == (0.0, 0.0)
    assert rig.driver.offer_command(0.2, 0.0, rig.now, source='gamepad') is None
    assert rig.driver.command_in_force() == (0.2, 0.0)


@pytest.mark.req('BJ-SRS-DRV-014')
def test_the_authority_ends_when_it_is_given_back() -> None:
    """After the release every commander is heard again; a stranger cannot release it."""
    rig = DriverRig()
    rig.start()
    rig.driver.hold_authority('gamepad', rig.now)
    rig.driver.release_authority('console')
    assert rig.driver.offer_command(0.2, 0.0, rig.now) is not None
    rig.driver.release_authority('gamepad')
    assert rig.driver.offer_command(0.2, 0.0, rig.now) is None


@pytest.mark.req('BJ-SRS-DRV-014')
def test_the_authority_ends_when_its_holder_is_silent_for_the_command_time_out() -> None:
    """A holder that offers nothing for the time-out of the command loses the authority."""
    rig = DriverRig()
    rig.start()
    rig.driver.hold_authority('gamepad', rig.now)
    rig.driver.offer_command(0.2, 0.0, rig.now, source='gamepad')
    rig.run(0.3)
    assert rig.driver.offer_command(0.1, 0.0, rig.now) is not None  # still held
    rig.run(0.6)  # more than the time-out of 0.5 s with no command of the holder
    assert rig.driver.command_in_force() == (0.0, 0.0)  # the time-out stopped the rover
    assert rig.driver.offer_command(0.1, 0.0, rig.now) is None
