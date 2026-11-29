# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
The operator's terminal as one state machine.

Physical machine: the terminal from which a person talks to the rover on the
bench. It takes typed lines from a line channel and turns them into requests
to the driver board. It also writes the raw traffic of the link to the log.
The web console will replace this class; the driver board does not change.

Typed lines
    {"T":130}            any JSON object is sent to the board as it is
    v <x> <z>            velocity request, m/s and rad/s
    w <left> <right>     wheel speed request
    stop                 zero velocity
    estop / reset        emergency stop, release of the emergency stop
    tel                  print the latest telemetry
    raw off|cmd|all      raw log: nothing, all but the periodic feedback, everything
    quit                 zero velocity, then leave

States
    0      INIT              leave the line channel
    10     SETUP             attach to the line channel and to the link taps
    20     IDLE              take one typed line; periodic telemetry summary
    30     PRINT_TELEMETRY   write the latest telemetry, one line per domain
    40     LEAVE             zero velocity queued, wait until it is on the wire
    50     SCRIPT_PLAYBACK   NOT YET IMPLEMENTED
    60     SESSION_RECORD    NOT YET IMPLEMENTED
    10000  FAILURE
    99999  ERROR
"""

import json
from typing import Any

from . import ugv02_protocol as proto
from ..channels.bj_channel_user import BjChannelUser
from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import OperatorConsoleStates as S
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP


class OperatorConsole(BjStateMachine):
    """State machine of the operator's bench terminal."""

    TRANSITIONS = S.TRANSITIONS
    # Others need this machine during an emergency: it keeps running.
    STOPS_ON_EMERGENCY = False

    LEAVE_TIMEOUT_S = 1.0

    def __init__(
        self,
        log: BjLog,
        line_channel: Any,
        link_channel: Any,
        board: Any,
        name: str = 'OPERATOR',
        period_s: float = 0.050,
        summary_every_s: float = 5.0,
    ) -> None:
        super().__init__(name, log, period_s)
        self.line_channel = line_channel
        self.link_channel = link_channel
        self.board = board
        self.port: BjChannelUser | None = None
        self.raw_mode = 'cmd'
        self.summary_every_s = summary_every_s
        self.finished = False
        self._last_summary = 0.0
        self._tx_seen_at_leave = 0
        self.add_state(S.PRINT_TELEMETRY, 'PRINT_TELEMETRY', self.state_print_telemetry)
        self.add_state(S.LEAVE, 'LEAVE', self.state_leave)
        self.add_state(S.SCRIPT_PLAYBACK, 'SCRIPT_PLAYBACK')
        self.add_state(S.SESSION_RECORD, 'SESSION_RECORD')

    # ---- raw log of the link (called by the channel manager, returns at once)
    def raw_tap(self, direction: str, frame: bytes, user_name: str) -> None:
        """Print a frame of the link when the raw view is on."""
        if self.raw_mode == 'off':
            return
        if self.raw_mode == 'cmd' and direction == 'RX' and frame.startswith(b'{"T":1001'):
            return
        self.log.write(self.link_channel.name, direction, frame.decode('utf-8', errors='replace'))

    def release(self) -> None:
        """Free the resources of the machine at once."""
        if self.port is not None:
            self.line_channel.close_user(self.port)
            self.port = None
        if self.raw_tap in self.link_channel.taps:
            self.link_channel.taps.remove(self.raw_tap)

    # ---- states ------------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT: leave the line channel."""
        self.release()
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: attach to the line channel and to the link taps."""
        self.port = self.line_channel.open_user(self.name)
        self.link_channel.taps.append(self.raw_tap)
        self._last_summary = now
        self.operational()
        self.change_machine_state(
            ST_IDLE,
            True,
            'type a JSON command, or: v x z | w l r | stop | estop | reset | tel | '
            'raw off|cmd|all | quit',
        )

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: take one typed line; periodic telemetry summary."""
        line = self.port.receive() if self.port is not None else None
        if line is not None:
            self._interpret(line.decode('utf-8', errors='replace'), now)
            return
        if self.line_channel.end_of_input:
            self.change_machine_state(S.LEAVE, True, 'input closed')
            return
        if self.summary_every_s and now - self._last_summary >= self.summary_every_s:
            self._last_summary = now
            age = self.board.feedback_age(now)
            self.say(
                'link summary: board %s, feedback frames %d, last %s, rx %d, tx %d'
                % (
                    self.board.state_text(),
                    self.board.feedback_frames,
                    'never' if age is None else '%.2f s ago' % age,
                    self.link_channel.rx_frames,
                    self.link_channel.tx_frames,
                )
            )

    def state_print_telemetry(self, now: float) -> None:
        """Handle state PRINT_TELEMETRY: write the latest telemetry, one line per domain."""
        if not self.board.telemetry:
            self.say('no telemetry yet')
        for domain in sorted(self.board.telemetry):
            self.say(
                'telemetry %s: %s'
                % (domain, json.dumps(self.board.telemetry[domain], separators=(',', ':')))
            )
        self.change_machine_state(ST_IDLE, True)

    def state_leave(self, now: float) -> None:
        """Handle state LEAVE: zero velocity queued, wait until it is on the wire."""
        if self.in_state_for(now) == 0.0:
            return
        sent = self.link_channel.tx_frames > self._tx_seen_at_leave
        if (
            sent
            or self.in_state_for(now) > self.LEAVE_TIMEOUT_S
            or not self.board.is_operational()
        ):
            self.finished = True

    # ---- helpers -------------------------------------------------------------
    def _interpret(self, text: str, now: float) -> None:
        """Execute one line typed by the operator."""
        words = text.split()
        try:
            if text.startswith('{'):
                command = json.loads(text)
                if not isinstance(command, dict) or 'T' not in command:
                    raise ValueError('a command is a JSON object with the key T')
                reply_type = {
                    proto.T_BASE_FEEDBACK: proto.T_FEEDBACK_BASE_INFO,
                    proto.T_GET_IMU_DATA: proto.T_FEEDBACK_IMU_DATA,
                }.get(command['T'])
                self.board.request_raw(
                    command, None if reply_type == proto.T_FEEDBACK_BASE_INFO else reply_type
                )
                self.say('queued raw command %s' % (text,))
            elif words[0] == 'v' and len(words) == 3:
                self.board.request_velocity(float(words[1]), float(words[2]))
                self.say('queued velocity x=%s m/s z=%s rad/s' % (words[1], words[2]))
            elif words[0] == 'w' and len(words) == 3:
                self.board.request_wheel_speeds(float(words[1]), float(words[2]))
                self.say('queued wheel speeds left=%s right=%s' % (words[1], words[2]))
            elif words[0] == 'stop':
                self.board.request_velocity(0.0, 0.0)
                self.say('queued zero velocity')
            elif words[0] == 'estop':
                self.board.request_emergency_stop()
                self.say('emergency stop requested')
            elif words[0] == 'reset':
                self.board.request_reset_emergency()
                self.say('release of the emergency stop requested')
            elif words[0] == 'tel':
                self.change_machine_state(S.PRINT_TELEMETRY, True)
            elif words[0] == 'raw' and len(words) == 2 and words[1] in ('off', 'cmd', 'all'):
                self.raw_mode = words[1]
                self.say('raw log: ' + words[1])
            elif words[0] == 'quit':
                self.board.request_velocity(0.0, 0.0)
                self._tx_seen_at_leave = self.link_channel.tx_frames
                self.change_machine_state(S.LEAVE, True, 'zero velocity queued')
            else:
                self.say('not understood: ' + text)
        except (ValueError, IndexError) as exc:
            self.say('rejected %r: %s' % (text, exc))
