# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the gamepad machine, with a pipe in place of the joystick device."""

import os
import struct
import sys

import pytest

from blackjack_base.core.bj_emergency import BjEmergency
from blackjack_base.core.bj_log import BjLog
from blackjack_base.core.bj_states import GamepadStates
from blackjack_base.core.bj_states import ST_EMERGENCY
from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.machines.board_lamp import BoardLamp
from blackjack_base.machines.gamepad import Gamepad
from blackjack_base.machines.gamepad import stick_to_speed

# Not run on Windows: the gamepad is the joystick device of Linux.
pytestmark = pytest.mark.skipif(sys.platform == 'win32', reason='needs a Linux device')

WAITING = GamepadStates.WAIT_FOR_DEVICE
ARMED = GamepadStates.ARMED
BUTTON, AXIS, INITIAL = 0x01, 0x02, 0x80
START, STOP_BUTTON = 11, 10


class FakeDriver:
    """Driver seen by the gamepad: it records the commands and the authority."""

    def __init__(self) -> None:
        self.commands: list[tuple[float, float, str]] = []
        self.holder: str | None = None

    def offer_command(self, linear: float, angular: float, now: float, source: str = '') -> None:
        """Record a command."""
        self.commands.append((linear, angular, source))

    def hold_authority(self, holder: str, now: float) -> None:
        """Record the holder of the authority."""
        self.holder = holder

    def release_authority(self, holder: str) -> None:
        """Forget the holder of the authority."""
        if self.holder == holder:
            self.holder = None


class FakeMatrix:
    """LED matrix seen by the gamepad: it records what was asked."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def request_animation(self, name: str) -> bool:
        """Record the animation asked."""
        self.asked.append('anim ' + name)
        return True

    def request_brightness(self, level: int) -> bool:
        """Record the brightness asked."""
        self.asked.append('bright %d' % level)
        return True


class Rig:
    """A gamepad machine wired to fakes; the device is a pipe that can be plugged and pulled."""

    def __init__(self, plugged: bool = True, **values: object) -> None:
        self.log = BjLog(to_stdout=False)
        self.driver = FakeDriver()
        self.matrix = FakeMatrix()
        self.emergency = BjEmergency(self.log)
        self.read_fd: int | None = None
        self.write_fd: int | None = None
        self.now = 0.0
        self.axes: dict[int, int] = {}
        if plugged:
            self.plug()
        self.lamp: BoardLamp | None = None
        if 'refusal_lamp' in values:
            self.lamp = BoardLamp(self.log, 'test/LAMP', str(values.pop('refusal_lamp')))
            values['lamp'] = self.lamp
        self.pad = Gamepad(
            self.log, 'test/GAMEPAD', self.driver, self.matrix, opener=self._open, **values
        )
        self.pad.emergency = self.emergency

    def plug(self) -> None:
        """Make the device appear, with the initial state a real device reports."""
        self.read_fd, self.write_fd = os.pipe()
        os.set_blocking(self.read_fd, False)
        for axis in range(2):
            self.event(AXIS | INITIAL, axis, 0)
        self.event(BUTTON | INITIAL, START, 0)

    def pull(self) -> None:
        """Make the device disappear: the next read fails."""
        assert self.write_fd is not None and self.read_fd is not None
        os.close(self.write_fd)
        os.close(self.read_fd)
        self.write_fd = None

    def _open(self, path: str) -> int:
        if self.write_fd is None or self.read_fd is None:
            raise FileNotFoundError(path)
        for axis, value in sorted(self.axes.items()):
            # A real device reports where its axes are every time it is opened.
            os.write(self.write_fd, struct.pack('<IhBB', 0, value, AXIS | INITIAL, axis))
        return os.dup(self.read_fd)

    def event(self, kind: int, number: int, value: int) -> None:
        """Write one event of the joystick interface of Linux."""
        assert self.write_fd is not None
        if kind & AXIS:
            self.axes[number] = value
        os.write(self.write_fd, struct.pack('<IhBB', 0, value, kind, number))

    def press(self, button: int) -> None:
        """Press and release a button."""
        self.event(BUTTON, button, 1)
        self.event(BUTTON, button, 0)

    def stick(self, forward: float, left: float) -> None:
        """Put the left stick: raw values are negative forward and negative to the left."""
        self.event(AXIS, 1, round(-forward * 32767))
        self.event(AXIS, 0, round(-left * 32767))

    def run(self, seconds: float = 0.1) -> None:
        """Run the machine every 20 ms for a time."""
        for _ in range(round(seconds / 0.02)):
            self.now += 0.02
            self.pad.loop_manager(self.now)
            if self.lamp is not None:
                self.lamp.loop_manager(self.now)

    def said(self, text: str) -> bool:
        """Return True when a log line holds the text."""
        return any(text in line for line in self.log.ring)


@pytest.mark.req('BJ-SRS-PAD-006')
def test_the_speed_is_proportional_to_the_stick_outside_the_dead_zone() -> None:
    """Zero inside the dead zone, then a straight line to the largest speed."""
    assert stick_to_speed(0, -1.0, 0.15, 0.5) == 0.0
    assert stick_to_speed(-4000, -1.0, 0.15, 0.5) == 0.0  # 0.12 of the travel
    assert stick_to_speed(-32767, -1.0, 0.15, 0.5) == pytest.approx(0.5)
    assert stick_to_speed(32767, -1.0, 0.15, 0.5) == pytest.approx(-0.5)
    half = stick_to_speed(round(-0.575 * 32767), -1.0, 0.15, 0.5)
    assert half == pytest.approx(0.25, abs=0.001)  # half of the travel left after the dead zone
    assert stick_to_speed(-32768, -1.0, 0.15, 0.5) == pytest.approx(0.5)  # never beyond


@pytest.mark.req('BJ-SRS-PAD-001', 'BJ-SRS-PAD-002', 'BJ-SRS-PAD-013')
def test_without_the_gamepad_the_machine_waits_and_takes_it_when_it_appears() -> None:
    """No device is not an error; it is looked for again every 2 s."""
    rig = Rig(plugged=False)
    rig.run(5.0)
    assert rig.pad.state == WAITING and rig.pad.error_count == 0
    assert not rig.pad.present and not rig.pad.armed
    rig.plug()
    rig.run(2.2)
    assert rig.pad.state == ST_IDLE and rig.pad.present and not rig.pad.armed
    assert rig.said('gamepad found')


@pytest.mark.req('BJ-SRS-PAD-003', 'BJ-SRS-PAD-007', 'BJ-SRS-PAD-012')
def test_at_the_start_the_gamepad_is_disarmed_the_stick_does_nothing_and_the_matrix_pulses() -> (
    None
):
    """Disarmed: no command whatever the stick, animation pulse asked once."""
    rig = Rig()
    rig.run(0.2)
    assert rig.pad.state == ST_IDLE and not rig.pad.armed
    rig.stick(1.0, 0.0)
    rig.run(1.0)
    assert rig.driver.commands == [] and rig.driver.holder is None
    assert rig.matrix.asked == ['anim pulse']


@pytest.mark.req('BJ-SRS-PAD-004', 'BJ-SRS-PAD-005', 'BJ-SRS-PAD-012', 'BJ-SRS-DRV-014')
def test_start_arms_and_the_left_stick_drives() -> None:
    """Armed: authority taken, matrix solid at full brightness, commands at every pass."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    assert rig.pad.state == ARMED and rig.pad.armed and rig.driver.holder == 'gamepad'
    assert rig.matrix.asked == ['anim pulse', 'anim solid', 'bright 7']
    assert rig.said('armed')
    rig.stick(1.0, 0.0)
    rig.run(0.5)
    linear, angular, source = rig.driver.commands[-1]
    assert linear == pytest.approx(0.5) and angular == 0.0 and source == 'gamepad'
    assert len(rig.driver.commands) >= 20  # every pass of 20 ms, far more than 10 a second
    rig.stick(0.0, 1.0)
    rig.run(0.1)
    assert rig.driver.commands[-1][:2] == (0.0, pytest.approx(2.0))  # left is positive
    rig.stick(-1.0, -1.0)
    rig.run(0.1)
    assert rig.driver.commands[-1][:2] == (pytest.approx(-0.5), pytest.approx(-2.0))


@pytest.mark.req('BJ-SRS-PAD-004')
def test_arming_is_refused_with_the_stick_away_from_rest() -> None:
    """A press of START with the stick pushed is refused and logged."""
    rig = Rig()
    rig.run(0.2)
    rig.stick(0.6, 0.0)
    rig.press(START)
    rig.run(0.2)
    assert rig.pad.state == ST_IDLE and rig.driver.commands == []
    assert rig.said('arming refused: left stick not at rest')


@pytest.mark.req('BJ-SRS-PAD-004', 'BJ-SRS-PAD-008', 'BJ-SRS-PAD-012', 'BJ-SRS-DRV-014')
def test_start_again_disarms_with_one_zero_command() -> None:
    """Disarmed by the button: zero speed once, authority given back, matrix pulse."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    rig.stick(0.8, 0.0)
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    assert rig.pad.state == ST_IDLE and not rig.pad.armed and rig.driver.holder is None
    assert rig.driver.commands[-1] == (0.0, 0.0, 'gamepad')
    count = len(rig.driver.commands)
    rig.run(0.5)  # the stick is still pushed: nothing more is offered
    assert len(rig.driver.commands) == count
    assert rig.matrix.asked[-1] == 'anim pulse' and rig.said('disarmed: arm button')


@pytest.mark.req('BJ-SRS-PAD-009', 'BJ-SRS-PAD-003', 'BJ-SRS-PAD-008')
def test_the_stop_button_asks_for_the_stop_latch_and_disarms() -> None:
    """The stop button while armed: latch asked, zero speed, disarmed until it is gone."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    rig.stick(1.0, 0.0)
    rig.run(0.1)
    rig.press(STOP_BUTTON)
    rig.run(0.1)
    assert rig.emergency.active and not rig.pad.armed and rig.driver.holder is None
    assert rig.pad.state == ST_EMERGENCY
    assert rig.driver.commands[-1] == (0.0, 0.0, 'gamepad')
    rig.run(0.5)
    assert rig.emergency.active and not rig.pad.armed  # the stick alone does nothing
    rig.stick(0.0, 0.0)
    rig.emergency.release('test')  # released by another: the gamepad stays disarmed
    rig.run(2.5)
    assert rig.pad.state == ST_IDLE and not rig.pad.armed  # disarmed after the latch
    rig.stick(1.0, 0.0)
    rig.run(0.2)
    assert rig.driver.commands[-1] == (0.0, 0.0, 'gamepad')


@pytest.mark.req('BJ-SRS-PAD-017', 'BJ-SRS-PAD-003')
def test_start_during_the_stop_latch_releases_it_and_arms() -> None:
    """One press of START with the stick at rest: the latch is released, then armed."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    rig.press(STOP_BUTTON)
    rig.run(0.2)
    assert rig.emergency.active and rig.pad.state == ST_EMERGENCY
    rig.press(START)
    rig.run(0.5)
    assert not rig.emergency.active
    assert rig.pad.state == ARMED and rig.pad.armed and rig.driver.holder == 'gamepad'
    assert rig.said('release of the stop latch asked')
    rig.stick(1.0, 0.0)
    rig.run(0.1)
    assert rig.driver.commands[-1][0] == pytest.approx(0.5)


@pytest.mark.req('BJ-SRS-PAD-017', 'BJ-SRS-PAD-016')
def test_start_during_the_stop_latch_is_refused_with_the_stick_away_from_rest() -> None:
    """The latch is not released while the stick is pushed: nothing may move at once."""
    rig = Rig()
    rig.run(0.2)
    rig.press(STOP_BUTTON)
    rig.run(0.2)
    rig.stick(0.9, 0.0)
    rig.press(START)
    rig.run(0.5)
    assert rig.emergency.active and not rig.pad.armed
    assert rig.said('arming refused: left stick not at rest')


@pytest.mark.req('BJ-SRS-PAD-017', 'BJ-SRS-PAD-016')
def test_a_latch_that_is_not_released_in_time_refuses_the_arming() -> None:
    """The sketch has the last word: with no release in 2 s the press is refused."""

    class HeldLatch(BjEmergency):
        def release(self, source: str) -> None:
            self.asked = source

    rig = Rig()
    rig.emergency = HeldLatch(rig.log)
    rig.pad.emergency = rig.emergency
    rig.run(0.2)
    rig.press(STOP_BUTTON)
    rig.run(0.2)
    rig.press(START)
    rig.run(1.9)
    assert rig.emergency.asked == 'test/GAMEPAD' and not rig.said('arming refused')
    rig.run(0.3)
    assert rig.said('arming refused: stop latch not released') and not rig.pad.armed
    rig.emergency._set(False, 'test', '')  # released much later, by another
    rig.run(2.5)
    assert rig.pad.state == ST_IDLE and not rig.pad.armed  # the old press arms nothing
    rig.press(STOP_BUTTON)
    rig.run(0.2)
    rig.press(START)
    rig.run(0.2)
    rig.stick(0.9, 0.0)  # pushed after the press, before the latch is gone
    rig.run(0.2)
    rig.emergency._set(False, 'test', '')
    rig.run(1.0)
    assert rig.pad.state == ST_IDLE and not rig.pad.armed


@pytest.mark.req('BJ-SRS-PAD-017', 'BJ-SRS-PAD-010')
def test_a_gamepad_pulled_during_the_stop_latch_is_found_again() -> None:
    """Pulled and plugged while the latch is set: START still releases and arms."""
    rig = Rig()
    rig.run(0.2)
    rig.press(STOP_BUTTON)
    rig.run(0.2)
    rig.pull()
    rig.run(0.2)
    assert not rig.pad.present and rig.pad.state == ST_EMERGENCY
    rig.run(2.2)  # looked for again, not there
    assert not rig.pad.present
    rig.plug()
    rig.run(2.2)
    assert rig.pad.present
    rig.press(START)
    rig.run(0.5)
    assert rig.pad.armed and not rig.emergency.active


@pytest.mark.req('BJ-SRS-PAD-009')
def test_the_stop_button_works_also_while_disarmed() -> None:
    """The stop button while disarmed asks for the stop latch all the same."""
    rig = Rig()
    rig.run(0.2)
    rig.press(STOP_BUTTON)
    rig.run(0.1)
    assert rig.emergency.active


@pytest.mark.req('BJ-SRS-PAD-010', 'BJ-SRS-PAD-008', 'BJ-SRS-PAD-002', 'BJ-SRS-PAD-003')
def test_a_gamepad_pulled_while_armed_disarms_and_stops() -> None:
    """The device cannot be read any more: zero speed, disarmed, looked for again."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    rig.stick(1.0, 0.0)
    rig.run(0.1)
    rig.pull()
    rig.run(0.1)
    assert rig.pad.state == WAITING and not rig.pad.armed and not rig.pad.present
    assert rig.driver.commands[-1] == (0.0, 0.0, 'gamepad') and rig.driver.holder is None
    assert rig.pad.error_count == 0 and rig.said('gamepad lost')
    rig.plug()
    rig.run(2.2)
    assert rig.pad.state == ST_IDLE and not rig.pad.armed  # back, and disarmed


@pytest.mark.req('BJ-SRS-PAD-011')
def test_a_silent_gamepad_is_disarmed_when_the_check_is_on() -> None:
    """With a silence time-out, no event for that time disarms; with 0 it does not."""
    rig = Rig(silence_timeout_s=1.0)
    rig.run(0.2)
    rig.press(START)
    rig.run(0.5)
    assert rig.pad.armed
    rig.run(1.0)
    assert not rig.pad.armed and rig.said('disarmed: no event')
    quiet = Rig()
    quiet.run(0.2)
    quiet.press(START)
    quiet.run(3.0)
    assert quiet.pad.armed


@pytest.mark.req('BJ-SRS-PAD-003')
def test_a_stop_of_the_process_disarms_and_leaves_the_device() -> None:
    """request_stop while armed: zero speed, authority given back, device closed."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    rig.pad.request_stop()
    rig.run(0.1)
    assert rig.pad.stopped() and not rig.pad.armed and not rig.pad.present
    assert rig.driver.commands[-1] == (0.0, 0.0, 'gamepad') and rig.driver.holder is None


@pytest.mark.req('BJ-SRS-PAD-014')
def test_values_beyond_the_hard_limits_are_refused_at_configuration() -> None:
    """Largest speeds above the hard limits, or a dead zone out of range, raise at once."""
    log = BjLog(to_stdout=False)
    for wrong in (
        {'max_linear': 0.6},
        {'max_angular': 6.5},
        {'dead_zone': 1.0},
        {'max_linear': 0.0},
    ):
        with pytest.raises(ValueError):
            Gamepad(log, 'test/GAMEPAD', FakeDriver(), FakeMatrix(), **wrong)


@pytest.mark.req('BJ-SRS-PAD-001')
def test_the_real_device_is_opened_without_waiting_and_a_missing_one_is_no_error() -> None:
    """With no opener given the machine opens the path itself; a path that is not there waits."""
    log = BjLog(to_stdout=False)
    pad = Gamepad(log, 'test/GAMEPAD', FakeDriver(), FakeMatrix(), device='/dev/input/no_such_js')
    for step in range(200):
        pad.loop_manager(0.02 * step)
    assert pad.state == WAITING and pad.error_count == 0


@pytest.mark.req('BJ-SRS-PAD-002', 'BJ-SRS-PAD-010')
def test_a_gamepad_pulled_while_disarmed_is_looked_for_again() -> None:
    """Losing the device while disarmed is not an error either."""
    rig = Rig()
    rig.run(0.2)
    rig.pull()
    rig.run(0.1)
    assert rig.pad.state == WAITING and rig.pad.error_count == 0 and rig.driver.commands == []


@pytest.mark.req('BJ-SRS-PAD-010')
def test_a_device_that_fails_under_the_machine_is_a_lost_gamepad() -> None:
    """A read refused by the operating system is handled as a device that is gone."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    assert rig.pad._fd is not None
    os.close(rig.pad._fd)  # the descriptor dies under the machine
    rig.run(0.1)
    assert rig.pad.state == WAITING and not rig.pad.armed and rig.pad.error_count == 0
    assert not rig.pad._read(rig.now)  # with no device there is nothing to read


@pytest.mark.req('BJ-SRS-PAD-001')
def test_a_flood_of_events_is_taken_over_several_passes() -> None:
    """One pass takes a bounded number of events: the ticker is never held."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    for value in range(200):
        rig.event(AXIS, 1, -100 * value)
    rig.run(0.02)
    assert rig.pad._axes[1] != -19900  # not all of them in one pass
    rig.run(0.2)
    assert rig.pad._axes[1] == -19900


@pytest.mark.req('BJ-SRS-PAD-009')
def test_without_an_emergency_object_the_stop_button_still_disarms() -> None:
    """A machine run alone, as in a bench script, disarms and says it."""
    rig = Rig()
    rig.pad.emergency = None
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    rig.press(STOP_BUTTON)
    rig.run(0.1)
    assert not rig.pad.armed and rig.said('stop button pressed')


@pytest.mark.req('BJ-SRS-PAD-016', 'BJ-SRS-PAD-004')
def test_a_refused_arming_flashes_the_red_lamp_five_times(tmp_path: object) -> None:
    """Five flashes of half a second, half a second apart, then the lamp stays off."""
    lamp = os.path.join(str(tmp_path), 'brightness')
    with open(lamp, 'w') as handle:
        handle.write('0')
    rig = Rig(refusal_lamp=lamp)
    rig.run(0.2)
    rig.stick(0.8, 0.0)
    rig.press(START)
    seen = []
    for _ in range(300):  # 6 s at 20 ms
        rig.run(0.02)
        with open(lamp) as handle:
            seen.append(handle.read().strip() == '255')
    flashes = sum(1 for before, after in zip([False] + seen, seen) if after and not before)
    assert flashes == 5
    assert 0.44 <= seen.count(True) * 0.02 / 5 <= 0.56  # each flash lasts half a second
    assert not seen[-1] and not rig.pad.armed


@pytest.mark.req('BJ-SRS-PAD-016')
def test_a_lamp_that_cannot_be_written_does_not_stop_the_gamepad() -> None:
    """The refusal is still logged, the lamp is given up, the next press arms."""
    rig = Rig(refusal_lamp='/no/such/lamp/brightness')
    rig.run(0.2)
    rig.stick(0.8, 0.0)
    rig.press(START)
    rig.run(0.3)
    assert rig.said('arming refused') and rig.said('lamp of the refusals cannot be written')
    assert rig.pad.error_count == 0
    rig.stick(0.0, 0.0)
    rig.press(START)
    rig.run(0.2)
    assert rig.pad.armed


@pytest.mark.req('BJ-SRS-PAD-006')
def test_the_stick_of_the_bench_at_rest_is_inside_the_default_dead_zone() -> None:
    """Axis 0 of the controller of the bench rests at 0.24 of the travel: it must read zero."""
    rig = Rig()
    rig.run(0.2)
    rig.event(AXIS, 0, -7770)
    rig.press(START)
    rig.run(0.2)
    assert rig.pad.armed and rig.driver.commands[-1][:2] == (0.0, 0.0)


@pytest.mark.req('BJ-SRS-PAD-016')
def test_arming_ends_the_flashes_of_an_earlier_refusal(tmp_path: object) -> None:
    """The lamp does not stay on, nor go on flashing, once the gamepad is armed."""
    lamp = os.path.join(str(tmp_path), 'brightness')
    with open(lamp, 'w') as handle:
        handle.write('0')
    rig = Rig(refusal_lamp=lamp)
    rig.run(0.2)
    rig.stick(0.8, 0.0)
    rig.press(START)
    rig.run(0.2)
    with open(lamp) as handle:
        assert handle.read().strip() == '255'
    rig.stick(0.0, 0.0)
    rig.press(START)
    rig.run(2.0)
    with open(lamp) as handle:
        assert handle.read().strip() == '0'
    assert rig.pad.armed


@pytest.mark.req('BJ-SRS-PAD-018')
def test_an_armed_gamepad_with_the_stick_at_rest_for_60_s_is_disarmed() -> None:
    """Only a stick beyond the dead zone counts: jitter inside it does not keep it armed."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    for _ in range(58):
        rig.stick(0.2, -0.1)  # inside the dead zone of 0.30: not a command
        rig.run(1.0)
    assert rig.pad.armed
    rig.run(2.5)
    assert not rig.pad.armed and rig.pad.state == ST_IDLE and rig.driver.holder is None
    assert rig.said('disarmed: no command from the stick for 60 s')
    assert rig.matrix.asked[-1] == 'anim pulse'


@pytest.mark.req('BJ-SRS-PAD-018')
def test_a_stick_beyond_the_dead_zone_starts_the_60_s_again() -> None:
    """Every command that is not zero renews the time; the time counts from the last one."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(50.0)
    rig.stick(0.8, 0.0)
    rig.run(0.2)
    rig.stick(0.0, 0.0)
    rig.run(55.0)
    assert rig.pad.armed
    rig.run(6.0)
    assert not rig.pad.armed


@pytest.mark.req('BJ-SRS-PAD-018')
def test_the_idle_time_can_be_changed_or_switched_off() -> None:
    """The time is a parameter; 0 switches the check off."""
    rig = Rig(idle_timeout_s=0.0)
    rig.run(0.2)
    rig.press(START)
    rig.run(200.0)
    assert rig.pad.armed
    short = Rig(idle_timeout_s=5.0)
    short.run(0.2)
    short.press(START)
    short.run(5.5)
    assert not short.pad.armed
    with pytest.raises(ValueError, match='idle_timeout_s'):
        Rig(idle_timeout_s=-1.0)


@pytest.mark.req('BJ-SRS-PAD-008')
def test_the_resources_released_while_armed_stop_the_rover() -> None:
    """Whoever frees the machine while it is armed: zero speed, authority back, device left."""
    rig = Rig()
    rig.run(0.2)
    rig.press(START)
    rig.run(0.1)
    rig.stick(1.0, 0.0)
    rig.run(0.1)
    rig.pad.release()
    assert not rig.pad.armed and not rig.pad.present and rig.driver.holder is None
    assert rig.driver.commands[-1] == (0.0, 0.0, 'gamepad')
    assert rig.said('disarmed: stop of the process')
