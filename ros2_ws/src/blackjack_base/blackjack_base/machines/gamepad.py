# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Gamepad: a USB game controller that commands the rover (BJ-SRS-PAD-001 to 015).

One class for the physical object, a state machine (BJ-SRS-QLT-003). It reads
the joystick device of Linux itself, never waiting: the device is opened with
O_NONBLOCK and read until it has nothing more. Each event is 8 bytes: time in
ms, value, type, number (type 1 button, 2 axis, 0x80 initial state).

States (core/bj_states.py, GamepadStates):
    0      INIT             the device is left
    10     SETUP
    15     WAIT_FOR_DEVICE  precondition: the device exists; looked for every 2 s, no error
    20     IDLE             disarmed: the stick does nothing; LED matrix in pulse
    50     ARMED            the left stick commands the rover; LED matrix solid, brightest
    9000   EMERGENCY        stop latch set: disarmed; back through INIT when it is released

The arm button arms and disarms. The stop button asks for the stop latch. The
gamepad is disarmed at the start, when its device appears, after a stop latch,
when the device cannot be read, and it offers zero speed whenever it is
disarmed. While armed it holds the authority over the driver (BJ-SRS-DRV-014).
"""

import os
import struct
from typing import Any
from typing import Callable

from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import GamepadStates as S  # noqa: N814
from ..core.bj_states import REASON_EMERGENCY_RELEASED
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_INIT
from ..core.bj_states import ST_SETUP
from ..models.command_limits import HARD_LIMITS

EVENT = struct.Struct('<IhBB')
BUTTON, AXIS, INITIAL = 0x01, 0x02, 0x80
FULL_TRAVEL = 32767.0
EVENTS_PER_PASS = 64  # bound of one pass; a pad sends far fewer
SOURCE = 'gamepad'
BRIGHTEST = 7
RELEASE_WAIT_S = 2.0  # time given to the stop latch to be released (BJ-SRS-PAD-017)


def stick_to_speed(raw: int, sign: float, dead_zone: float, largest: float) -> float:
    """Return the speed for a raw axis value: zero in the dead zone, then a straight line."""
    travel = max(-1.0, min(1.0, sign * raw / FULL_TRAVEL))
    size = abs(travel)
    if size <= dead_zone:
        return 0.0
    speed = (size - dead_zone) / (1.0 - dead_zone) * largest
    return speed if travel > 0.0 else -speed


def open_device(path: str) -> int:
    """Open the joystick device for reading without waiting."""
    # O_NONBLOCK does not exist on Windows, and neither does the device: the
    # open fails there as for an absent gamepad, and the machine waits for it.
    return os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))


class Gamepad(BjStateMachine):
    """State machine of the game controller."""

    TRANSITIONS = S.TRANSITIONS
    DEVICE_RETRY_S = 2.0

    def __init__(
        self,
        log: BjLog,
        name: str,
        driver: Any,
        matrix: Any,
        device: str = '/dev/input/js0',
        arm_button: int = 11,
        stop_button: int = 10,
        linear_axis: int = 1,
        angular_axis: int = 0,
        linear_sign: float = -1.0,
        angular_sign: float = -1.0,
        dead_zone: float = 0.30,
        max_linear: float = 0.50,
        max_angular: float = 2.0,
        silence_timeout_s: float = 0.0,
        idle_timeout_s: float = 60.0,
        lamp: Any = None,
        opener: Callable[[str], int] | None = None,
        period_s: float = 0.02,
    ) -> None:
        super().__init__(name, log, period_s)
        if not 0.0 < max_linear <= HARD_LIMITS.max_linear:
            raise ValueError('largest linear speed out of range: %r' % (max_linear,))
        if not 0.0 < max_angular <= HARD_LIMITS.max_angular:
            raise ValueError('largest angular speed out of range: %r' % (max_angular,))
        if not 0.0 <= dead_zone < 1.0:
            raise ValueError('dead zone out of range: %r' % (dead_zone,))
        if not idle_timeout_s >= 0.0:
            raise ValueError('idle_timeout_s out of range: %r' % (idle_timeout_s,))
        self.driver = driver
        self.matrix = matrix
        self.device = device
        self.arm_button = arm_button
        self.stop_button = stop_button
        self.linear_axis = linear_axis
        self.angular_axis = angular_axis
        self.linear_sign = linear_sign
        self.angular_sign = angular_sign
        self.dead_zone = dead_zone
        self.max_linear = max_linear
        self.max_angular = max_angular
        self.silence_timeout_s = silence_timeout_s
        # Armed with the stick at rest for this long: disarmed (BJ-SRS-PAD-018). 0: off.
        self.idle_timeout_s = idle_timeout_s
        self._last_command = 0.0
        self.opener = opener if opener is not None else open_device
        self._fd: int | None = None
        self._axes: dict[int, int] = {}
        self._pressed: list[int] = []
        self._last_try: float | None = None
        self._last_event = 0.0
        self._fresh = False  # True until the first read after the device was opened
        # Lamp that shows a refused arming (BJ-SRS-PAD-016): a machine of its own, or None.
        self.lamp = lamp
        self._cause = ''
        # Release of the stop latch asked by the arm button (BJ-SRS-PAD-017): when.
        self._release_asked: float | None = None
        self.add_state(S.WAIT_FOR_DEVICE, 'WAIT_FOR_DEVICE', self.state_wait_for_device)
        self.add_state(S.ARMED, 'ARMED', self.state_armed)

    # ---- device ------------------------------------------------------------------
    def _try_open(self, now: float) -> bool:
        """Try to open the device, at most once every DEVICE_RETRY_S; never waits."""
        if self._last_try is not None and now - self._last_try < self.DEVICE_RETRY_S:
            return False
        self._last_try = now
        try:
            self._fd = self.opener(self.device)
        except OSError:
            return False
        self._fresh = True
        self._last_event = now
        return True

    def _close(self) -> None:
        """Leave the device."""
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
        self._fd = None
        self._axes = {}
        self._pressed = []

    def _read(self, now: float) -> bool:
        """Take the events that are there; return False when the device cannot be read."""
        if self._fd is None:
            return False
        for _ in range(EVENTS_PER_PASS):
            try:
                data = os.read(self._fd, EVENT.size)
            except BlockingIOError:
                return True
            except OSError:
                return False
            if len(data) < EVENT.size:
                return False  # end of file: the device is gone
            _, value, kind, number = EVENT.unpack(data)
            self._last_event = now
            if kind & AXIS:
                self._axes[number] = value
            elif kind & BUTTON and value and not kind & INITIAL:
                self._pressed.append(number)
        return True

    def _lost(self) -> None:
        """Handle a device that cannot be read: disarm, then look for it again."""
        self._disarm('gamepad lost')
        self.say('gamepad lost: %s cannot be read' % self.device)
        self._close()
        self._last_try = self._now
        self.change_machine_state(S.WAIT_FOR_DEVICE, True)

    def _at_rest(self) -> bool:
        """Return True when the left stick is inside the dead zone on both axes."""
        return self._speeds() == (0.0, 0.0)

    def _speeds(self) -> tuple[float, float]:
        """Return linear and angular speed asked by the left stick."""
        return (
            stick_to_speed(
                self._axes.get(self.linear_axis, 0),
                self.linear_sign,
                self.dead_zone,
                self.max_linear,
            ),
            stick_to_speed(
                self._axes.get(self.angular_axis, 0),
                self.angular_sign,
                self.dead_zone,
                self.max_angular,
            ),
        )

    # ---- arming ------------------------------------------------------------------
    @property
    def present(self) -> bool:
        """Return True while the device is open."""
        return self._fd is not None

    @property
    def armed(self) -> bool:
        """Return True in state ARMED with the device open: armed is a state, not a flag."""
        return self.state == S.ARMED and self._fd is not None

    def _refuse_arming(self, cause: str) -> None:
        """Log a refusal to arm and ask the lamp for its flashes."""
        self.say('arming refused: %s' % cause)
        if self.lamp is not None:
            self.lamp.request_flashes()

    def _disarm(self, cause: str) -> None:
        """Note why the gamepad is leaving ARMED; the exit action does the rest."""
        self._cause = cause

    def _leave_armed(self) -> None:
        """Give zero speed and the authority back, and log the cause."""
        cause = self._cause or 'stop latch'
        self._cause = ''
        self.driver.offer_command(0.0, 0.0, self._now, source=SOURCE)
        self.driver.release_authority(SOURCE)
        self.say('disarmed: %s' % cause)

    def on_exit_state(self, state: int) -> None:
        """Whatever the reason, leaving ARMED stops the rover and frees the driver."""
        if state == S.ARMED:
            self._leave_armed()

    def _stop_asked(self) -> bool:
        """Ask for the stop latch when the stop button was pressed."""
        if self.stop_button not in self._pressed:
            return False
        self._pressed = []
        if self.emergency is not None:
            self.emergency.request(self.name, 'stop button of the gamepad')
        self.say('stop button pressed: stop latch asked')
        return True

    def on_enter_state(self, state: int) -> None:
        """Do what the entry to a state asks: the driver, the matrix, the lamp."""
        if state == S.ARMED:
            self._last_command = self._now
            if self.lamp is not None:
                self.lamp.cancel()  # flashes of an earlier refusal: over
            self.driver.hold_authority(SOURCE, self._now)
            self.matrix.request_animation('solid')
            self.matrix.request_brightness(BRIGHTEST)
            self.say('armed: the left stick commands the rover')
        elif state == ST_IDLE:
            self.matrix.request_animation('pulse')

    # ---- states ------------------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT: leave the device."""
        self._close()
        self._last_try = None
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP."""
        self.change_machine_state(S.WAIT_FOR_DEVICE, True)

    def state_wait_for_device(self, now: float) -> None:
        """Handle state WAIT_FOR_DEVICE. Precondition: the device can be opened."""
        if not self._try_open(now):
            return  # not there: no error, asked again later
        self.say('gamepad found: %s' % self.device)
        self.operational()
        self.change_machine_state(ST_IDLE, True)

    def state_emergency(self, now: float) -> None:
        """
        Handle state EMERGENCY: disarmed; the arm button asks for the release.

        The device stays open. A press of the arm button with the stick at rest
        asks for the release of the stop latch; the gamepad arms when the latch
        is gone within RELEASE_WAIT_S, and refuses the press otherwise
        (BJ-SRS-PAD-017). The latch itself belongs to the sketch.
        """
        if self.emergency is None or not self.emergency.active:
            self.change_machine_state(
                ST_INIT, True, 'emergency released', REASON_EMERGENCY_RELEASED
            )
            return
        if self._release_asked is not None and now - self._release_asked > RELEASE_WAIT_S:
            self._release_asked = None
            self._refuse_arming('stop latch not released')
        if self._fd is None:
            self._try_open(now)
            return
        if not self._read(now):
            self._close()
            self._last_try = now
            return
        pressed, self._pressed = self._pressed, []
        if self._fresh:
            self._fresh = False
            return
        if self.arm_button not in pressed or self._release_asked is not None:
            return
        if not self._at_rest():
            self._refuse_arming('left stick not at rest')
            return
        self._release_asked = now
        self.say('arm button pressed: release of the stop latch asked')
        self.emergency.release(self.name)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: disarmed. The arm button arms, the stick does nothing."""
        if not self._read(now):
            self._lost()
            return
        if self._fresh:
            # What was pressed before the device was opened is not a press of now:
            # the gamepad is disarmed whenever its device appears (BJ-SRS-PAD-003).
            self._fresh = False
            self._pressed = []
            return
        if self._stop_asked():
            self._release_asked = None
            return
        if self._release_asked is not None:
            # The latch this gamepad asked to release is gone: arm, as the press asked.
            self._release_asked = None
            self._pressed = []
            if self._at_rest():
                self.change_machine_state(S.ARMED, True)
            return
        if self.arm_button not in self._pressed:
            self._pressed = []
            return
        self._pressed = []
        if not self._at_rest():
            self._refuse_arming('left stick not at rest')
            return
        self.change_machine_state(S.ARMED, True)

    def state_armed(self, now: float) -> None:
        """Handle state ARMED: one command from the left stick at every pass."""
        if not self._read(now):
            self._lost()
            return
        if self._stop_asked():
            self._disarm('stop button')
            self.change_machine_state(ST_IDLE, True)
            return
        if self.arm_button in self._pressed:
            self._pressed = []
            self._disarm('arm button')
            self.change_machine_state(ST_IDLE, True)
            return
        self._pressed = []
        if self.silence_timeout_s > 0.0 and now - self._last_event > self.silence_timeout_s:
            self._disarm('no event from the gamepad for %.1f s' % self.silence_timeout_s)
            self.change_machine_state(ST_IDLE, True)
            return
        linear, angular = self._speeds()
        if (linear, angular) != (0.0, 0.0):
            self._last_command = now
        elif self.idle_timeout_s > 0.0 and now - self._last_command > self.idle_timeout_s:
            self._disarm('no command from the stick for %.0f s' % self.idle_timeout_s)
            self.change_machine_state(ST_IDLE, True)
            return
        self.driver.offer_command(linear, angular, now, source=SOURCE)

    def release(self) -> None:
        """Leave everything: called when the process stops the machine."""
        if self.armed:
            self._disarm('stop of the process')
            self._leave_armed()
        self._close()
