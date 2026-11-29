# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Simulated link: the router, the sketch and the rover base, for a host with no rover.

It stands in the place of the client of the router (`arduino.router_bridge.Bridge`):
the channel manager calls connect, provide, unprovide and notify on it, and never
knows the difference (BJ-SRS-DEP-005). Behind those calls it plays:

  * the sketch, as far as Linux can see it: the stop latch, the watchdog on the
    alive message (1.0 s), the allow-list, the hard limits, the motion line not
    renewed (1.0 s), the status line every 0.4 s;
  * the base: configuration commands, velocity command, its own stop after 3.0 s
    without commands, feedback lines at the configured interval with odometers in
    whole centimetres, gyroscope, accelerometer and battery, the answer to 126.

It is a state machine and is run by the same ticker as the other machines: it
has no thread and never waits. The values that a test or a demonstration may
change are plain attributes: `battery_volts`, `feedback_on`, `sketch_on`.

States
    0      INIT    clear the simulated world
    10     SETUP   nothing to open
    20     IDLE    run the sketch and the base for the time that has passed

The real sketch is the reference (apps/blackjack-console/sketch/safety_gate.cpp,
tested on its own); this model is kept as small as the tests of the Linux side need.
"""

import json
import math
from typing import Any
from typing import Callable

from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import SimLinkStates as S
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP
from ..models.command_limits import HARD_LIMITS
from ..models.conversion import FeedbackScales

ALLOW_LIST = (0, 999, 126, 131, 142, 143)
FORBIDDEN = (1, 11)


class SimLink(BjStateMachine):
    """The router, the sketch and the rover base, simulated."""

    TRANSITIONS = S.TRANSITIONS
    STOPS_ON_EMERGENCY = False

    ALIVE_TIMEOUT_S = 1.0
    MOTION_TIMEOUT_S = 1.0
    BASE_TIMEOUT_S = 3.0
    STATUS_PERIOD_S = 0.4
    FIRMWARE = '0.6.0-sim'

    def __init__(self, log: BjLog, name: str = 'SIM', period_s: float = 0.005) -> None:
        super().__init__(name, log, period_s)
        self.methods: dict[str, Callable[[str], None]] = {}
        self.scales = FeedbackScales()
        self.track_width = HARD_LIMITS.track_width
        # What a test or a demonstration may change.
        self.battery_volts = 12.2
        self.feedback_on = True  # False: the base is silent
        self.sketch_on = True  # False: the sketch sends no status
        # What a test may read.
        self.to_base: list[dict[str, Any]] = []  # lines that reached the base, newest last
        self.not_relayed = 0
        self.watchdog_trips = 0
        self.latch = False
        self.tripped = True
        self._reset_world()

    def _reset_world(self) -> None:
        """Bring the simulated sketch and base to their state at power-up."""
        self.x = 0.0
        self.y = 0.0
        self.heading = 0.0
        self._left_m = 28.53  # the odometers do not start from zero on the real base
        self._right_m = 29.19
        self._speed = (0.0, 0.0)  # linear m/s, angular rad/s, as the base runs now
        self._command_time: float | None = None  # last line that reached the base
        self._moving_since: float | None = None  # last motion line relayed by the sketch
        self._alive_time: float | None = None
        self._flow = True
        self._interval_s = 0.05
        self._last_feedback: float | None = None
        self._last_status: float | None = None
        self._last_step: float | None = None
        self._animation = 'off'
        self._brightness = 5
        self._started: float | None = None
        self._rx_lines = 0
        self._tx_lines = 0

    # ---- the calls of the client of the router -----------------------------------
    def connect(self, timeout: float | None = None) -> bool:
        """Open the connection: always there."""
        return True

    def disconnect(self) -> None:
        """Close the connection: the router forgets what was provided."""
        self.methods.clear()

    def provide(self, method: str, handler: Callable[[str], None]) -> None:
        """Register the handler of a method."""
        self.methods[method] = handler

    def unprovide(self, method: str) -> None:
        """Forget the handler of a method."""
        self.methods.pop(method, None)

    def notify(self, method: str, text: str) -> None:
        """Take one line from Linux: for the base or for the sketch."""
        if method == 'bj_uart_tx':
            self._sketch_takes_line(text)
        elif method == 'bj_mcu_cmd':
            self._sketch_takes_command(text.strip())

    # ---- the sketch --------------------------------------------------------------
    def _sketch_takes_command(self, text: str) -> None:
        """Execute one command for the sketch."""
        if text == 'alive':
            self._alive_time = self._now
            return
        if text == 'emergency on':
            self.latch = True
        elif text == 'emergency off':
            self.latch = False
        elif text.startswith('anim '):
            self._animation = text[5:]
        elif text.startswith('bright '):
            self._brightness = int(text[7:])
        self._last_status = None  # a status line at once

    def _sketch_takes_line(self, text: str) -> None:
        """Pass one line for the base through the rules of the sketch."""
        try:
            line = json.loads(text)
        except ValueError:
            line = None
        kind = line.get('T') if isinstance(line, dict) else None
        if not isinstance(kind, int) or isinstance(kind, bool) or kind in FORBIDDEN:
            self.not_relayed += 1
            return
        blocked = self.latch or self.tripped
        if kind == 13:
            linear, angular = line.get('X'), line.get('Z')
            if not all(
                isinstance(v, (int, float)) and math.isfinite(v) for v in (linear, angular)
            ):
                self.not_relayed += 1
                return
            linear = max(-HARD_LIMITS.max_linear, min(HARD_LIMITS.max_linear, float(linear)))
            angular = max(-HARD_LIMITS.max_angular, min(HARD_LIMITS.max_angular, float(angular)))
            if blocked and (linear, angular) != (0.0, 0.0):
                self.not_relayed += 1
                return
            line = {'T': 13, 'X': round(linear, 3), 'Z': round(angular, 3)}
            self._moving_since = self._now if (linear, angular) != (0.0, 0.0) else None
        elif blocked and kind not in ALLOW_LIST:
            self.not_relayed += 1
            return
        self._base_takes_line(line)

    def _sketch_sends_zero(self) -> None:
        """Send zero speed to the base, as the sketch does by itself."""
        self._moving_since = None
        self._base_takes_line({'T': 13, 'X': 0.0, 'Z': 0.0})

    def _run_sketch(self, now: float) -> None:
        """Watchdog, motion line not renewed, status line."""
        alive = self._alive_time is not None and now - self._alive_time < self.ALIVE_TIMEOUT_S
        if self.tripped and alive:
            self.tripped = False
        elif not self.tripped and not alive:
            self.tripped = True
            self.watchdog_trips += 1
            self._sketch_sends_zero()
        moving = self._moving_since
        if moving is not None and now - moving >= self.MOTION_TIMEOUT_S:
            self._sketch_sends_zero()
        status_due = self._last_status is None or now - self._last_status >= self.STATUS_PERIOD_S
        if self.sketch_on and status_due and 'bj_mcu_status' in self.methods:
            self._last_status = now
            self.methods['bj_mcu_status'](json.dumps(self.status(now)))

    def status(self, now: float) -> dict[str, Any]:
        """Return the status line of the sketch."""
        return {
            'fw': self.FIRMWARE,
            'up': int(now - (self._started if self._started is not None else now)),
            'anim': self._animation,
            'bright': self._brightness,
            'rx': self._rx_lines,
            'rxb': self._rx_lines * 150,
            'tx': self._tx_lines,
            'rxdrop': 0,
            'txdrop': 0,
            'em': int(self.latch),
            'wd': int(self.tripped),
            'wdtrips': self.watchdog_trips,
            'notrel': self.not_relayed,
            'limited': 0,
            'mto': 0,
            'rejected': 0,
            'uart': 20,
            'matrix': 9000 if self.latch else 20,
            'bridge': 20,
        }

    # ---- the base ----------------------------------------------------------------
    def _base_takes_line(self, line: dict[str, Any]) -> None:
        """Execute one command, as the firmware of the base does."""
        self._tx_lines += 1
        self.to_base.append(line)
        del self.to_base[:-500]
        kind = line['T']
        if kind == 13:
            self._speed = (float(line['X']), float(line['Z']))
            self._command_time = self._now
        elif kind == 0:
            self._speed = (0.0, 0.0)  # not latched: a new velocity line moves it again (EV-1)
        elif kind == 131:
            self._flow = bool(line.get('cmd'))
        elif kind == 142:
            self._interval_s = max(0.01, float(line.get('cmd', 50)) / 1000.0)
        elif kind == 126:
            half = self.heading / 2.0
            self._from_base(
                {'T': 1002, 'q0': math.cos(half), 'q1': 0.0, 'q2': 0.0, 'q3': math.sin(half)}
            )

    def _from_base(self, line: dict[str, Any]) -> None:
        """Send one line of the base to Linux, when somebody provides the method."""
        handler = self.methods.get('bj_uart_rx')
        if handler is not None and self.feedback_on:
            self._rx_lines += 1
            handler(json.dumps(line, separators=(',', ':')))

    def _run_base(self, now: float) -> None:
        """Move the base for the time that has passed and send the feedback that is due."""
        last = self._last_step if self._last_step is not None else now
        self._last_step = now
        elapsed = now - last
        if self._command_time is not None and now - self._command_time > self.BASE_TIMEOUT_S:
            self._speed = (0.0, 0.0)  # the base stops by itself when nobody talks to it
        linear, angular = self._speed
        self._left_m += (linear - angular * self.track_width / 2.0) * elapsed
        self._right_m += (linear + angular * self.track_width / 2.0) * elapsed
        self.x += linear * math.cos(self.heading) * elapsed
        self.y += linear * math.sin(self.heading) * elapsed
        self.heading += angular * elapsed
        last_sent = self._last_feedback
        due = last_sent is None or now - last_sent >= self._interval_s
        if self._flow and due:
            # As a base with its own clock: the next line is due one interval after
            # this one was due, not after it was sent, so that a caller with a
            # coarse clock (16 ms on Windows) still sees the nominal rate.
            if last_sent is None or now - last_sent >= 2.0 * self._interval_s:
                self._last_feedback = now
            else:
                self._last_feedback = last_sent + self._interval_s
            self._from_base(
                {
                    'T': 1001,
                    'L': round(linear - angular * self.track_width / 2.0, 2),
                    'R': round(linear + angular * self.track_width / 2.0, 2),
                    'ax': 170,
                    'ay': -50,
                    'az': 8464,
                    'gx': 0,
                    'gy': 0,
                    'gz': round(angular / self.scales.gyro),
                    'mx': -30,
                    'my': -317,
                    'mz': 220,
                    'odl': math.floor(self._left_m / self.scales.metres_per_count),
                    'odr': math.floor(self._right_m / self.scales.metres_per_count),
                    'v': round(self.battery_volts / self.scales.volts_per_count),
                }
            )

    # ---- states --------------------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT: clear the simulated world."""
        self._reset_world()
        self.latch = False
        self.tripped = True
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: nothing to open."""
        self._started = now
        self.operational()
        self.change_machine_state(ST_IDLE, True)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: run the sketch and the base for the time that has passed."""
        self._run_sketch(now)
        self._run_base(now)
