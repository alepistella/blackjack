# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
The STM32 microcontroller of the Arduino VENTUNO Q, seen from Linux.

Physical machine: the microcontroller that runs the Blackjack sketch. It
relays the UART of the rover base and drives the 8 x 13 LED matrix. This
class talks to it over one topic of the Bridge: text commands down, one
status line per second up.

Commands sent to the sketch
    anim <name>      animation of the LED matrix, one of ANIMATIONS
    bright <0..7>    brightness of the animation
    ping             asks for a status line at once
    emergency on     sets the stop latch, which the sketch holds
    emergency off    releases it

The alive message is not sent here: the driver of the base sends it, from
the execution context that forwards the commands (BJ-SRS-SAF-008).

The stop latch: the sketch is its authority. This machine sends the orders
left in the emergency of the robot and reports to it the latch read from
every status line; a status older than LATCH_STALE_S, or with no latch in
it, is reported as unknown, which the emergency takes as set.

Status line received (JSON)
    {"fw":"0.1.0","up":123,"anim":"scan","bright":5,"rx":10,"tx":4,"rxdrop":0,"txdrop":0}

States
    0      INIT                 leave the Bridge topic, clear the data
    10     SETUP                attach to the Bridge topic
    12     WAIT_FOR_CHANNEL_READY  precondition: the Bridge manager is ready
    14     WAIT_FOR_MCU_STATUS  precondition: one status line from the sketch
    20     IDLE                 read status lines, check their age, pick the next command
    30     SEND_COMMAND         hand one command to the Bridge
    40     USER_BUTTON_EVENTS   NOT YET IMPLEMENTED
    50     RGB_LED_CONTROL      NOT YET IMPLEMENTED
    60     SKETCH_VERSION_CHECK NOT YET IMPLEMENTED
    10000  FAILURE
    99999  ERROR
"""

import collections
import json
from typing import Any
from typing import Callable

from ..channels.bj_channel_user import BjChannelUser
from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import REASON_CHANNEL_NOT_READY
from ..core.bj_states import REASON_FEEDBACK_LOST
from ..core.bj_states import REASON_NO_FEEDBACK
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP
from ..core.bj_states import VentunoQMcuStates as S

ANIMATIONS = ('off', 'scan', 'pulse', 'rain', 'radar', 'link', 'solid')


class VentunoQMcu(BjStateMachine):
    """State machine of the VENTUNO Q microcontroller, seen from Linux."""

    TRANSITIONS = S.TRANSITIONS
    # Others need this machine during an emergency: it keeps running.
    STOPS_ON_EMERGENCY = False

    CHANNEL_READY_TIMEOUT_S = 5.0
    FIRST_STATUS_TIMEOUT_S = 6.0
    STATUS_STALE_S = 4.0
    FAILURE_RESTART_S = 5.0  # the sketch may start after Linux: never stay stopped
    LATCH_STALE_S = 1.0  # BJ-SRS-SAF-015

    def __init__(
        self,
        log: BjLog,
        topic: Any,
        name: str = 'MCU',
        period_s: float = 0.020,
        start_animation: str = 'scan',
    ) -> None:
        super().__init__(name, log, period_s)
        self.topic = topic
        self.failure_restart_s = self.FAILURE_RESTART_S
        self.port: BjChannelUser | None = None
        self.status: dict[str, Any] = {}
        self.status_time: float | None = None
        self.start_animation = start_animation
        self.listeners: list[Callable[[str, Any], None]] = []
        # What the sketch was last told about the emergency. Not a mode of this
        # machine: a copy of what was sent, to send each change once.
        self._emergency_told = False
        self._no_latch_logged = False
        self._commands: collections.deque[str] = collections.deque(maxlen=16)
        self.add_state(
            S.WAIT_FOR_CHANNEL_READY, 'WAIT_FOR_CHANNEL_READY', self.state_wait_for_channel_ready
        )
        self.add_state(
            S.WAIT_FOR_MCU_STATUS, 'WAIT_FOR_MCU_STATUS', self.state_wait_for_mcu_status
        )
        self.add_state(S.SEND_COMMAND, 'SEND_COMMAND', self.state_send_command, quiet=True)
        self.add_state(S.USER_BUTTON_EVENTS, 'USER_BUTTON_EVENTS')
        self.add_state(S.RGB_LED_CONTROL, 'RGB_LED_CONTROL')
        self.add_state(S.SKETCH_VERSION_CHECK, 'SKETCH_VERSION_CHECK')

    # ---- interface for the layers above (never waits) -----------------------
    def request_animation(self, name: str) -> bool:
        """Ask the sketch for an animation of the LED matrix."""
        if name not in ANIMATIONS:
            self.say('animation refused, not one of %s: %r' % (', '.join(ANIMATIONS), name))
            return False
        return self._queue('anim ' + name)

    def request_brightness(self, level: int) -> bool:
        """Ask the sketch for a brightness level, 0 to 7."""
        level = int(level)
        if not 0 <= level <= 7:
            self.say('brightness refused, 0 to 7: %r' % (level,))
            return False
        return self._queue('bright %d' % level)

    def is_operational(self) -> bool:
        """Return True when the machine is in normal operation."""
        return self.state in (ST_IDLE, S.SEND_COMMAND)

    def status_age(self, now: float) -> float | None:
        """Return the seconds since the last status line, or None."""
        return None if self.status_time is None else now - self.status_time

    # ---- helpers -------------------------------------------------------------
    def _queue(self, text: str) -> bool:
        """Add a command for the sketch; return False when the queue is full."""
        if len(self._commands) == self._commands.maxlen:
            self.say('command refused, queue full: ' + text)
            return False
        self._commands.append(text)
        return True

    def _drain(self, now: float) -> None:
        """Read the lines from the sketch: status lines and log lines."""
        if self.port is None:
            return
        while True:
            frame = self.port.receive()
            if frame is None:
                return
            try:
                status = json.loads(frame.decode('utf-8', errors='replace'))
            except ValueError:
                self.say('status line not understood: %r' % (frame[:60],))
                continue
            if isinstance(status, dict) and 'log' in status:
                self._take_sketch_log(status)
            elif isinstance(status, dict):
                self.status = status
                self.status_time = now
                self._report_latch(status)
                for listener in self.listeners:
                    listener('mcu', status)

    def _take_sketch_log(self, line: dict[str, Any]) -> None:
        """Pass on a log line of the sketch, with its own module name (BJ-SRS-LOG-005)."""
        prefix = self.name.rsplit('/', 1)[0] + '/' if '/' in self.name else ''
        module = 'SKETCH-%s' % (line.get('mod', '?'),)
        state = line.get('st', 0)
        uptime = line.get('ms', 0)
        record: dict[str, Any] = {
            'module': prefix + module,
            'state': state if isinstance(state, int) else 0,
            'message': str(line['log']),
            'uptime_ms': uptime if isinstance(uptime, int) else 0,
        }
        for listener in self.listeners:
            listener('sketch_log', record)
        self.log.write(
            prefix + module,
            str(line.get('st', '?')),
            '%s (sketch clock %s ms)' % (line['log'], line.get('ms', '?')),
        )

    def release(self) -> None:
        """Free the resources of the machine at once."""
        if self.port is not None:
            self.topic.close_user(self.port)
            self.port = None

    # ---- main loop -------------------------------------------------------------
    def loop_manager(self, now: float) -> None:
        """Run the machine once; the age of the latch is checked in every state."""
        super().loop_manager(now)
        if self.emergency is not None and self.emergency.follows_sketch:
            age = self.status_age(now)
            if age is None or age > self.LATCH_STALE_S:
                self.emergency.sketch_reports(None)

    def _report_latch(self, status: dict[str, Any]) -> None:
        """Report to the emergency of the robot the latch read from a status line."""
        if self.emergency is None or not self.emergency.follows_sketch:
            return
        latch = status.get('em')
        if latch not in (0, 1, True, False):
            if not self._no_latch_logged:
                self._no_latch_logged = True
                self.say(
                    'no stop latch in the status of the sketch (firmware %s): taken as set'
                    % (status.get('fw'),)
                )
            self.emergency.sketch_reports(None)
            return
        self.emergency.sketch_reports(bool(latch))

    # ---- states ----------------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT: leave the Bridge topic, clear the data."""
        self.release()
        self.status = {}
        self.status_time = None
        self._commands.clear()
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: attach to the Bridge topic."""
        self.port = self.topic.open_user(self.name)
        self.change_machine_state(S.WAIT_FOR_CHANNEL_READY, True)

    def state_wait_for_channel_ready(self, now: float) -> None:
        """Handle state WAIT_FOR_CHANNEL_READY. Precondition: the Bridge manager is ready."""
        if self.topic.is_ready():
            self._queue('ping')
            if self.start_animation:
                self._queue('anim ' + self.start_animation)
            self.change_machine_state(S.WAIT_FOR_MCU_STATUS, True)
        elif getattr(self.topic, 'waiting_for_owner', bool)():
            return  # another process owns the link: waiting for it is not a fault
        elif self.in_state_for(now) > self.CHANNEL_READY_TIMEOUT_S:
            self.fail(
                'Bridge not ready after %.1f s' % self.CHANNEL_READY_TIMEOUT_S,
                REASON_CHANNEL_NOT_READY,
            )

    def state_wait_for_mcu_status(self, now: float) -> None:
        """Handle state WAIT_FOR_MCU_STATUS. Precondition: one status line from the sketch."""
        self._drain(now)
        if (
            self._commands
            and self.port is not None
            and self.port.send(self._commands[0].encode('ascii'))
        ):
            self._commands.popleft()  # one command per call
        if self.status_time is not None:
            self.say(
                'sketch answers: firmware %s, animation %s'
                % (self.status.get('fw'), self.status.get('anim'))
            )
            self.operational()
            self.change_machine_state(ST_IDLE, True)
        elif self.in_state_for(now) > self.FIRST_STATUS_TIMEOUT_S:
            self.fail(
                'no status from the sketch within %.1f s' % self.FIRST_STATUS_TIMEOUT_S,
                REASON_NO_FEEDBACK,
            )

    def _tell_emergency(self) -> None:
        """Send to the sketch the orders about the stop latch."""
        if self.emergency is not None and self.emergency.follows_sketch:
            # One order per call, before any other command.
            if self.emergency.orders and len(self._commands) < (self._commands.maxlen or 0):
                self._commands.appendleft('emergency ' + self.emergency.orders.popleft())
            return
        active = self.emergency is not None and self.emergency.active
        if active != self._emergency_told and self._queue(
            'emergency on' if active else 'emergency off'
        ):
            self._emergency_told = active

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: read status lines, check their age, pick the next command."""
        self._drain(now)
        self._tell_emergency()
        age = self.status_age(now)
        if age is not None and age > self.STATUS_STALE_S:
            self.fail('sketch silent, last status %.1f s ago' % age, REASON_FEEDBACK_LOST)
            return
        if self._commands:
            self.change_machine_state(S.SEND_COMMAND, True)

    def state_send_command(self, now: float) -> None:
        """Handle state SEND_COMMAND: hand one command to the Bridge."""
        self._drain(now)
        if (
            self._commands
            and self.port is not None
            and self.port.send(self._commands[0].encode('ascii'))
        ):
            self.say('sent to the sketch: ' + self._commands[0])
            self._commands.popleft()
        if not self._commands:
            self.change_machine_state(ST_IDLE, True)
