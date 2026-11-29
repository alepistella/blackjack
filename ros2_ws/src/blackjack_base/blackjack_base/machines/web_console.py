# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
The operator's web console as one state machine.

Physical machine: the browser from which a person watches and commands the
rover. It reaches this class through the WebUI channel manager. The console
talks to a "base connector": an object with the request_... methods and the
telemetry of Ugv02DriverBoard. Today the connector is the driver board itself
(mode DIRECT). In mode ROS the same calls will go to the motion component of
ROS 2; the console and the page do not change.

Messages from the page
    hello      {}                               asks for the full state
    velocity   {"x": m/s, "z": rad/s}           renewed by the page while a key is held
    wheels     {"l": .., "r": ..}
    stop / estop / reset
    raw        {"json": "<one JSON object>"}
    anim       {"name": ".."}      bright {"level": 0..7}
    namespace  {"name": ".."}
    pose_reset {}
    restart    {}                               restarts the machines stopped in FAILURE

Messages to the page
    state      machines, link counters, namespace, mode, microcontroller status
    telemetry  values grouped by domain, pose from the odometers
    log        new lines of the application log (D-102 format); after a hello,
               the last 300 lines with "replay": true, so a page that
               connects late shows the start of the application
    raw        new frames of the link, with direction
    reply      command and its reply

States
    0      INIT             forget the listeners, clear the buffers
    10     SETUP            attach the listeners to board, link and log
    12     WAIT_FOR_CHANNEL_READY  precondition: the WebUI channel is ready
    20     IDLE             pick the next piece of work
    30     HANDLE_MESSAGE   execute one message from the page
    40     PUSH_TELEMETRY   send telemetry and pose
    50     PUSH_STATE       send the state of the machines
    60     PUSH_LOGS        send new log lines and raw frames
    70     ROS_MODE         NOT YET IMPLEMENTED
    80     SESSION_RECORD   NOT YET IMPLEMENTED
    10000  FAILURE
    99999  ERROR
"""

import collections
import json
from typing import Any

from . import ugv02_protocol as proto
from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import REASON_CHANNEL_NOT_READY
from ..core.bj_states import ST_FAILURE
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_SETUP
from ..core.bj_states import ST_STOPPED
from ..core.bj_states import WebConsoleStates as S
from ..models.differential_odometry import DifferentialOdometry

MESSAGE_TYPES = (
    'hello',
    'velocity',
    'wheels',
    'stop',
    'estop',
    'reset',
    'raw',
    'anim',
    'bright',
    'namespace',
    'pose_reset',
    'restart',
    'mode',
)


class WebConsole(BjStateMachine):
    """State machine of the operator's web console."""

    TRANSITIONS = S.TRANSITIONS
    # Others need this machine during an emergency: it keeps running.
    STOPS_ON_EMERGENCY = False

    TELEMETRY_EVERY_S = 0.10
    STATE_EVERY_S = 0.50
    LOGS_EVERY_S = 0.20
    LEAVE_LINK_TIMEOUT_S = 2.5  # inside the 3 s of BJ-SRS-LNK-010

    def __init__(
        self,
        log: BjLog,
        web: Any,
        board: Any,
        link: Any,
        mcu: Any,
        machines: list[BjStateMachine],
        namespace: str,
        name: str = 'CONSOLE',
        period_s: float = 0.010,
        link_manager: Any = None,
    ) -> None:
        super().__init__(name, log, period_s)
        self.web = web
        self.board = board
        self.link = link
        self.mcu = mcu
        self.machines = machines  # every machine, for the state panel
        self.namespace = namespace
        self.link_manager = link_manager  # channel manager of the link, for the change of mode
        self.mode = 'DIRECT'
        self.mode_message = ''  # why the last change of mode was refused, for the page
        self.odometry = DifferentialOdometry()
        self._logs: collections.deque[str] = collections.deque(maxlen=400)
        # Last lines, replayed to a page that connects later.
        self._log_history: collections.deque[str] = collections.deque(maxlen=300)
        self._raw: collections.deque[dict[str, str]] = collections.deque(maxlen=400)
        self._replies: collections.deque[dict[str, Any]] = collections.deque(maxlen=50)
        self._last = {'telemetry': 0.0, 'state': 0.0, 'logs': 0.0}
        self._message: tuple[str, Any] | None = None
        self._attached = False
        self.add_state(
            S.WAIT_FOR_CHANNEL_READY, 'WAIT_FOR_CHANNEL_READY', self.state_wait_for_channel_ready
        )
        self.add_state(S.HANDLE_MESSAGE, 'HANDLE_MESSAGE', self.state_handle_message, quiet=True)
        self.add_state(S.PUSH_TELEMETRY, 'PUSH_TELEMETRY', self.state_push_telemetry, quiet=True)
        self.add_state(S.PUSH_STATE, 'PUSH_STATE', self.state_push_state, quiet=True)
        self.add_state(S.PUSH_LOGS, 'PUSH_LOGS', self.state_push_logs, quiet=True)
        self.add_state(S.ROS_MODE, 'ROS_MODE', self.state_ros_mode)
        self.add_state(S.SESSION_RECORD, 'SESSION_RECORD')

    # ---- listeners: called by other machines, must return at once ------------
    def _on_log(self, line: str) -> None:
        """Keep a log line for the page."""
        self._logs.append(line)

    def _on_raw(self, direction: str, frame: bytes, user_name: str) -> None:
        """Keep a frame of the link for the page."""
        self._raw.append(
            {
                'dir': direction,
                't': self.log.timestamp(),
                'text': frame.decode('utf-8', errors='replace'),
            }
        )

    def _on_board(self, kind: str, payload: Any) -> None:
        """Keep an event of the driver board: telemetry, command or reply."""
        if kind == 'telemetry':
            odometry = payload.get('odometry')
            if odometry and 'odl' in odometry and 'odr' in odometry:
                self.odometry.update(float(odometry['odl']), float(odometry['odr']))
        elif kind == 'reply':
            self._replies.append({'t': self.log.timestamp(), 'reply': payload})
        elif kind == 'command':
            self._replies.append({'t': self.log.timestamp(), 'command': payload})

    def release(self) -> None:
        """Free the resources of the machine at once."""
        if self._attached:
            if self._on_log in self.log.sinks:
                self.log.sinks.remove(self._on_log)
            if self._on_raw in self.link.taps:
                self.link.taps.remove(self._on_raw)
            if self._on_board in self.board.listeners:
                self.board.listeners.remove(self._on_board)
            self._attached = False

    # ---- states ----------------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT: forget the listeners, clear the buffers."""
        self.release()
        self._message = None
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: attach the listeners to board, link and log."""
        self.log.sinks.append(self._on_log)
        self.link.taps.append(self._on_raw)
        self.board.listeners.append(self._on_board)
        self._attached = True
        self.change_machine_state(S.WAIT_FOR_CHANNEL_READY, True)

    def state_wait_for_channel_ready(self, now: float) -> None:
        """Handle state WAIT_FOR_CHANNEL_READY. Precondition: the WebUI channel is ready."""
        if self.web.is_ready():
            self.operational()
            self.change_machine_state(ST_IDLE, True)
        elif self.in_state_for(now) > 5.0:
            self.fail('web channel not ready after 5.0 s', REASON_CHANNEL_NOT_READY)

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: pick the next piece of work."""
        self._message = self.web.receive()
        if self._message is not None:
            next_state = S.HANDLE_MESSAGE
        elif now - self._last['telemetry'] >= self.TELEMETRY_EVERY_S:
            next_state = S.PUSH_TELEMETRY
        elif now - self._last['logs'] >= self.LOGS_EVERY_S:
            next_state = S.PUSH_LOGS
        elif now - self._last['state'] >= self.STATE_EVERY_S:
            next_state = S.PUSH_STATE
        else:
            return
        self.change_machine_state(next_state, True)

    def state_handle_message(self, now: float) -> None:
        """Handle state HANDLE_MESSAGE: execute one message from the page."""
        if self._message is None:  # nothing to handle: back to normal operation
            self.change_machine_state(ST_IDLE, True)
            return
        kind, data = self._message
        self._message = None
        data = data if isinstance(data, dict) else {}
        try:
            if kind in ('hello', '_connect'):
                self._last['state'] = 0.0
                if kind == 'hello':
                    self.web.send('log', {'lines': list(self._log_history), 'replay': True})
            elif kind == 'velocity':
                self.board.request_velocity(float(data.get('x', 0.0)), float(data.get('z', 0.0)))
            elif kind == 'wheels':
                self.board.request_wheel_speeds(
                    float(data.get('l', 0.0)), float(data.get('r', 0.0))
                )
            elif kind == 'stop':
                self.board.request_velocity(0.0, 0.0)
                self.say('stop requested from the console')
            elif kind == 'estop':
                self.board.request_emergency_stop()
                self.say('emergency stop requested from the console')
            elif kind == 'reset':
                self.board.request_reset_emergency()
                self.say('release of the emergency stop requested from the console')
            elif kind == 'raw':
                command = json.loads(str(data.get('json', '')))
                if not isinstance(command, dict) or 'T' not in command:
                    raise ValueError('a command is a JSON object with the key T')
                reply_type = {proto.T_GET_IMU_DATA: proto.T_FEEDBACK_IMU_DATA}.get(command['T'])
                self.board.request_raw(command, reply_type)
                self.say(
                    'raw command from the console: ' + json.dumps(command, separators=(',', ':'))
                )
            elif kind == 'anim':
                self.mcu.request_animation(str(data.get('name', '')))
            elif kind == 'bright':
                self.mcu.request_brightness(int(data.get('level', 0)))
            elif kind == 'pose_reset':
                self.odometry.reset()
                self.say('pose reset requested from the console')
            elif kind == 'restart':
                self._restart_failed()
            elif kind == 'namespace':
                self._rename(str(data.get('name', '')).strip())
            elif kind == 'mode':
                if self._change_mode(str(data.get('mode', '')).strip().upper()):
                    return  # the change goes on in its own state
        except (ValueError, TypeError) as exc:
            self.say('message %s rejected: %s' % (kind, exc))
        self.change_machine_state(ST_IDLE, True)

    def state_push_telemetry(self, now: float) -> None:
        """Handle state PUSH_TELEMETRY: send telemetry and pose."""
        self._last['telemetry'] = now
        age = self.board.feedback_age(now)
        self.web.send(
            'telemetry',
            {
                'domains': self.board.telemetry,
                'age': None if age is None else round(age, 3),
                'frames': self.board.feedback_frames,
                'pose': self.odometry.pose(),
            },
        )
        while self._replies:
            self.web.send('reply', self._replies.popleft())
        self.change_machine_state(ST_IDLE, True)

    def state_push_state(self, now: float) -> None:
        """Handle state PUSH_STATE: send the state of the machines."""
        self._last['state'] = now
        mcu_age = self.mcu.status_age(now)
        self.web.send(
            'state',
            {
                'namespace': self.namespace,
                'mode': self.mode,
                'mode_message': self.mode_message,
                'machines': [
                    {
                        'name': m.name,
                        'state': m.state_text(),
                        'lifecycle': m.ros_lifecycle(),
                        'errors': m.error_count,
                        'last_error': m.last_error,
                    }
                    for m in self.machines
                ],
                'link': {'rx': self.link.rx_frames, 'tx': self.link.tx_frames},
                'emergency': self.emergency is not None and self.emergency.active,
                'mcu': self.mcu.status,
                'mcu_age': None if mcu_age is None else round(mcu_age, 2),
            },
        )
        self.change_machine_state(ST_IDLE, True)

    def state_push_logs(self, now: float) -> None:
        """Handle state PUSH_LOGS: send new log lines and raw frames."""
        self._last['logs'] = now
        if self._logs:
            lines = [self._logs.popleft() for _ in range(min(len(self._logs), 60))]
            self._log_history.extend(lines)
            self.web.send('log', {'lines': lines})
        if self._raw:
            frames = [self._raw.popleft() for _ in range(min(len(self._raw), 60))]
            self.web.send('raw', {'frames': frames})
        self.change_machine_state(ST_IDLE, True)

    # ---- change of mode (BJ-SRS-CON-001, CON-005, CON-010) ------------------------
    def _change_mode(self, target: str) -> bool:
        """
        Start a change of mode; return True when the machine left for state ROS_MODE.

        DIRECT: this application owns the link. ROS: it leaves the link to the
        ROS system and only keeps the sketch alive and the page served. The
        change to ROS is refused while the rover is not at rest.
        """
        self.mode_message = ''
        self._last['state'] = 0.0  # tell the page at once
        if target not in ('DIRECT', 'ROS') or self.link_manager is None:
            self.mode_message = 'mode %r is not one of DIRECT, ROS' % (target,)
            self.say('change of mode refused: ' + self.mode_message)
            return False
        if target == self.mode:
            return False
        if target == 'DIRECT':
            for machine in (self.link_manager, self.mcu, self.board):
                machine.request_start()
            self.mode = 'DIRECT'
            self.say('mode DIRECT: this application takes the link')
            return False
        motion = self.board.telemetry.get('motion', {}) if self.board.telemetry else {}
        at_rest = self.board.command_in_force() == (0.0, 0.0) and not any(
            motion.get(side) for side in ('L', 'R')
        )
        if not at_rest:
            self.mode_message = 'the rover is not at rest: stop it, then change the mode'
            self.say('change of mode refused: ' + self.mode_message)
            return False
        self.say('mode ROS asked: zero speed, then the link is left')
        self.board.request_stop()  # zero speed is the last line of the driver
        self.mcu.request_stop()
        self.change_machine_state(S.ROS_MODE, True)
        return True

    def state_ros_mode(self, now: float) -> None:
        """
        Handle state ROS_MODE: leave the link, in order, on the way to mode ROS.

        The driver and the machine of the microcontroller stop first; then the
        channel manager gives the methods of the router back. After
        LEAVE_LINK_TIMEOUT_S the mode is declared anyway, with a log line.
        """
        machines_stopped = self.board.state == ST_STOPPED and self.mcu.state == ST_STOPPED
        late = self.in_state_for(now) > self.LEAVE_LINK_TIMEOUT_S
        if machines_stopped and not self.link_manager.stopped():
            self.link_manager.request_stop()
        if self.link_manager.state == ST_STOPPED or late:
            if late:
                self.say(
                    'link not left in %.1f s: mode ROS declared anyway' % self.LEAVE_LINK_TIMEOUT_S
                )
                self.link_manager.request_stop()
            self.mode = 'ROS'
            self._last['state'] = 0.0
            self.say('mode ROS: the link is free for the ROS system')
            self.change_machine_state(ST_IDLE, True)

    # ---- helpers ---------------------------------------------------------------
    def _restart_failed(self) -> None:
        """Restart from INIT every machine that is stopped in FAILURE."""
        stopped = [machine for machine in self.machines if machine.state == ST_FAILURE]
        for machine in stopped:
            machine.reset()
        names = ', '.join(machine.name for machine in stopped) or 'none was stopped'
        self.say('restart of the failed machines requested from the console: ' + names)
        self._last['state'] = 0.0

    def _rename(self, namespace: str) -> None:
        """Change the namespace of every machine."""
        if not namespace or not all(c.isalnum() or c == '_' for c in namespace):
            raise ValueError('a namespace is letters, digits and underscore')
        old = self.namespace
        for machine in self.machines:
            base = machine.name.split('/', 1)[-1]
            machine.name = namespace + '/' + base
        self.namespace = namespace
        self.say('namespace changed from %s to %s' % (old, namespace))
        self._last['state'] = 0.0
