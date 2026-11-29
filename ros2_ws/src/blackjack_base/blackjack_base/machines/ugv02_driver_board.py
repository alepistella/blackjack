# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
The Waveshare UGV02 driver board (ESP32) as one state machine.

Physical machine: the driver board of the UGV02 base. It is reached through
a channel manager (the router of the VENTUNO Q, or a serial port on a
bench); this class never opens a port.

Interface towards the layers above, all calls return at once:
    offer_command(linear_x, angular_z, now, ...)   a velocity command; the
                       answer is None when it is accepted, or the cause of
                       the refusal
    request_velocity(linear_x, angular_z)          the same, for the consoles
    request_emergency_stop() / request_reset_emergency()
    request_raw(command_dict, reply_type=None)
    request_stop() / request_start()               from the base class
    feedback           latest feedback line in SI units
    odometry           pose and twist from the two odometers
    orientation        latest quaternion computed by the base
    link_status(now)   counters and conditions of the link
    telemetry          latest raw values, grouped by domain
    listeners          callables (kind, payload): 'line', 'feedback',
                       'orientation', 'telemetry', 'reply', 'command'

The command model is the one of BJ-SRS-001: there is always one command in
force, zero at the start. It is sent to the base at 10 Hz, zero included.
A valid command replaces it; when no valid command arrives for 0.5 s it
becomes zero again. A command is never queued: only the latest counts.

States
    0      INIT                     leave the channel, clear data and queues
    10     SETUP                    attach to the channel
    12     WAIT_FOR_CHANNEL_READY   precondition: the channel is open
    14     CONFIGURE_LINK           echo off, feedback interval, feedback flow on
    16     WAIT_FOR_FIRST_FEEDBACK  precondition: one valid feedback line received
    20     IDLE                     command in force zero, sent at 10 Hz
    30     SEND_COMMAND             hand one queued raw command to the channel
    40     WAIT_FOR_REPLY           precondition: reply of the expected type, or timeout
    50     MOVING                   command in force not zero, sent at 10 Hz
    60     LINK_LOST                no valid feedback for 1.0 s: stop of the base at
                                    2 Hz, three attempts to configure the link again
    65     BATTERY_LOCK             battery low for 5 s: zero speed only
    70     IMU_CALIBRATION          NOT YET IMPLEMENTED
    80     MOTOR_PID_CONFIG         NOT YET IMPLEMENTED
    90     HEART_BEAT_CONFIG        NOT YET IMPLEMENTED
    100    OLED_CONTROL             NOT YET IMPLEMENTED
    110    LED_CONTROL              NOT YET IMPLEMENTED
    120    GIMBAL_CONTROL           NOT YET IMPLEMENTED
    130    MISSION_FILES            NOT YET IMPLEMENTED
    140    WIFI_CONFIG              NOT YET IMPLEMENTED
    150    BOARD_INFO               NOT YET IMPLEMENTED
    160    BOARD_REBOOT             NOT YET IMPLEMENTED
    8000   STOPPING                 zero speed, then the channel is left
    8100   STOPPED                  nothing until a start is asked
    9000   EMERGENCY                stop the base, repeat the stop, wait for the release
    10000  FAILURE                  restart from INIT after 5 s
    99999  ERROR

Inputs, written by others and read by the states: the command in force with
its time, the queue of raw commands, the time of the last valid feedback and
the times since which the battery is low or high. Modes are states: the
rover moves when the machine is in MOVING, the link is lost in LINK_LOST,
the battery locks the motion in BATTERY_LOCK, the stop latch is set when it
is in EMERGENCY.

The alive message for the sketch (BJ-SRS-SAF-008) is sent by this machine,
at every pass of its main loop and in every state but STOPPED: the sketch
must hear the same execution context that forwards the commands.
"""

import collections
import math
from typing import Any
from typing import Callable

from . import ugv02_protocol as proto
from ..channels.bj_channel_user import BjChannelUser
from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_state_machine import ErrorPolicy
from ..core.bj_states import REASON_CHANNEL_NOT_READY
from ..core.bj_states import REASON_EMERGENCY_RELEASED
from ..core.bj_states import REASON_FEEDBACK_LOST
from ..core.bj_states import REASON_NO_FEEDBACK
from ..core.bj_states import ST_EMERGENCY
from ..core.bj_states import ST_IDLE
from ..core.bj_states import ST_INIT
from ..core.bj_states import ST_SETUP
from ..core.bj_states import ST_STOPPED
from ..core.bj_states import ST_STOPPING
from ..core.bj_states import Ugv02DriverBoardStates as S
from ..models.command_limits import command_is_valid
from ..models.command_limits import HARD_LIMITS
from ..models.command_limits import scale_command
from ..models.command_limits import SpeedLimits
from ..models.command_limits import validate_limits
from ..models.conversion import convert_feedback
from ..models.conversion import Feedback
from ..models.conversion import FeedbackScales
from ..models.differential_odometry import DifferentialOdometry

# Causes of the refusal of a command, as offer_command() returns them.
REFUSED_NOT_VALID = 'value not valid'
REFUSED_STAMP = 'stamp out of range'
REFUSED_NOT_IN_OPERATION = 'not in operation'
REFUSED_LINK_LOST = 'link lost'
REFUSED_STOP_LATCH = 'stop latch set'
REFUSED_BATTERY = 'battery lock'
REFUSED_AUTHORITY = 'another commander holds the authority'

ZERO = (0.0, 0.0)


class Ugv02DriverBoard(BjStateMachine):
    """State machine of the UGV02 driver board."""

    TRANSITIONS = S.TRANSITIONS

    CHANNEL_READY_TIMEOUT_S = 5.0
    FIRST_FEEDBACK_TIMEOUT_S = 4.0
    REPLY_TIMEOUT_S = 1.0
    FAILURE_RESTART_S = 5.0  # BJ-SRS-LNK-013
    STOP_REPEAT_S = 0.5  # stop of the base in EMERGENCY and with the link lost
    CONFIGURE_ATTEMPTS = 3  # BJ-SRS-LNK-007
    CONFIGURE_ATTEMPT_S = 2.0
    ALIVE_PERIOD_S = 0.2  # BJ-SRS-SAF-008
    ORIENTATION_PERIOD_S = 0.2  # BJ-SRS-ODO-010
    BATTERY_HOLD_S = 5.0  # BJ-SRS-DIA-006
    MAX_LINE_CHARS = 512  # BJ-SRS-LNK-004
    STOPPING_TIMEOUT_S = 0.3
    REFUSAL_LOG_PERIOD_S = 1.0  # BJ-SRS-DRV-013
    # A new command is sent at once when the line before it is at least this
    # old: the rate on the link stays inside 10 Hz +10 %.
    MIN_COMMAND_GAP_FACTOR = 0.91

    def __init__(
        self,
        log: BjLog,
        channel: Any,
        name: str = 'UGV02',
        period_s: float = 0.005,
        feedback_interval_ms: int = 50,
        limits: SpeedLimits = HARD_LIMITS,
        scales: FeedbackScales | None = None,
        odometry: DifferentialOdometry | None = None,
        alive_topic: Any = None,
        command_timeout_s: float = 0.5,
        command_max_age_s: float = 0.5,
        command_rate_hz: float = 10.0,
        link_lost_after_s: float = 1.0,
        battery_warn_voltage: float = 10.5,
        battery_error_voltage: float = 9.9,
    ) -> None:
        refusal = validate_limits(limits)
        if refusal is not None:
            raise ValueError('speed limits refused: ' + refusal)
        super().__init__(name, log, period_s)
        self.channel = channel
        self.alive_topic = alive_topic
        self.failure_restart_s = self.FAILURE_RESTART_S
        # A link that stays lost after its attempts goes straight to FAILURE:
        # the attempts were made in LINK_LOST, with the base held stopped.
        self.error_policy_by_reason[REASON_FEEDBACK_LOST] = ErrorPolicy(
            0, 0.0, self.FAILURE_RESTART_S
        )
        self.port: BjChannelUser | None = None
        self.feedback_interval_ms = feedback_interval_ms
        self.limits = limits
        self.scales = scales if scales is not None else FeedbackScales()
        self.odometry = (
            odometry
            if odometry is not None
            else DifferentialOdometry(
                track_width_m=limits.track_width,
                metres_per_count=self.scales.metres_per_count,
                max_track_speed=limits.max_track,
            )
        )
        self.command_timeout_s = command_timeout_s
        self.command_max_age_s = command_max_age_s
        self.command_period_s = 1.0 / command_rate_hz
        self.link_lost_after_s = link_lost_after_s
        self.battery_warn_voltage = battery_warn_voltage
        self.battery_error_voltage = battery_error_voltage
        # Latest data of the base.
        self.feedback: Feedback | None = None
        self.orientation: tuple[float, float, float, float] | None = None
        self.telemetry: dict[str, dict[str, Any]] = {}
        self.telemetry_time: float | None = None  # time of the last valid feedback
        self.replies: collections.deque[
            tuple[float, dict[str, Any] | None, dict[str, Any] | None]
        ] = collections.deque(maxlen=200)
        # Counters (BJ-SRS-LNK-009).
        self.feedback_frames = 0
        self.rx_lines = 0
        self.rx_bytes = 0
        self.tx_lines = 0
        self.rx_invalid = 0
        self.commands_refused = 0
        self.command_timeouts = 0
        self.unparsed_frames = 0  # lines that were not JSON; part of rx_invalid
        # Callables (kind, payload), must return at once.
        self.listeners: list[Callable[[str, Any], None]] = []
        # Inputs.
        self._command = ZERO  # the command in force: linear m/s, angular rad/s
        self._command_time = 0.0  # time of the last valid command
        self._command_is_new = False  # not yet sent
        self._command_sent_time: float | None = None
        self._velocity_sent: tuple[float, float] = ZERO  # last velocity line handed over
        self._raw_commands: collections.deque[tuple[dict[str, Any], int | None]] = (
            collections.deque(maxlen=64)
        )
        self._pending: tuple[dict[str, Any], int | None, float] | None = None
        self._feedback_times: collections.deque[float] = collections.deque(maxlen=64)
        self._battery_low_since: float | None = None
        self._battery_high_since: float | None = None
        self._refusal_logged: dict[str, float] = {}
        # Commander that alone is heard while it holds the authority (BJ-SRS-DRV-014).
        self._authority: str | None = None
        self._authority_time = 0.0
        # Work data of single states.
        self._config_step = 0
        self._stop_sent: float | None = None
        self._reset_sent: float | None = None
        self._attempts = 0
        self._attempt_time = 0.0
        self._orientation_asked: float | None = None
        self._final_zero_sent = False
        self._alive_port: BjChannelUser | None = None
        self._alive_sent: float | None = None
        self.add_state(
            S.WAIT_FOR_CHANNEL_READY, 'WAIT_FOR_CHANNEL_READY', self.state_wait_for_channel_ready
        )
        self.add_state(S.CONFIGURE_LINK, 'CONFIGURE_LINK', self.state_configure_link)
        self.add_state(
            S.WAIT_FOR_FIRST_FEEDBACK,
            'WAIT_FOR_FIRST_FEEDBACK',
            self.state_wait_for_first_feedback,
        )
        self.add_state(S.SEND_COMMAND, 'SEND_COMMAND', self.state_send_command, quiet=True)
        self.add_state(S.WAIT_FOR_REPLY, 'WAIT_FOR_REPLY', self.state_wait_for_reply, quiet=True)
        self.add_state(S.MOVING, 'MOVING', self.state_moving)
        self.add_state(S.LINK_LOST, 'LINK_LOST', self.state_link_lost)
        self.add_state(S.BATTERY_LOCK, 'BATTERY_LOCK', self.state_battery_lock)
        self.add_state(S.IMU_CALIBRATION, 'IMU_CALIBRATION')
        self.add_state(S.MOTOR_PID_CONFIG, 'MOTOR_PID_CONFIG')
        self.add_state(S.HEART_BEAT_CONFIG, 'HEART_BEAT_CONFIG')
        self.add_state(S.OLED_CONTROL, 'OLED_CONTROL')
        self.add_state(S.LED_CONTROL, 'LED_CONTROL')
        self.add_state(S.GIMBAL_CONTROL, 'GIMBAL_CONTROL')
        self.add_state(S.MISSION_FILES, 'MISSION_FILES')
        self.add_state(S.WIFI_CONFIG, 'WIFI_CONFIG')
        self.add_state(S.BOARD_INFO, 'BOARD_INFO')
        self.add_state(S.BOARD_REBOOT, 'BOARD_REBOOT')

    # ---- interface for the layers above (never waits) ----------------------
    def offer_command(
        self,
        linear_x: float,
        angular_z: float,
        now: float,
        others: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
        stamp_age: float | None = None,
        source: str = 'topic',
    ) -> str | None:
        """
        Offer a velocity command: linear x in m/s, angular z in rad/s.

        source names the commander; while another one holds the authority the
        command is refused (BJ-SRS-DRV-014).

        others is (linear y, linear z, angular x, angular y) of the message;
        stamp_age is the time of the driver minus the stamp of the message,
        None for a message with no stamp. Return None when the command is
        accepted and becomes the command in force, or the cause of the
        refusal. A refused command is counted, logged at most once per second
        for its cause, and does not renew the time-out of the command in force.
        """
        cause = None
        if not command_is_valid(linear_x, others[0], others[1], others[2], others[3], angular_z):
            cause = REFUSED_NOT_VALID
        elif stamp_age is not None and not abs(stamp_age) <= self.command_max_age_s:
            cause = REFUSED_STAMP
        elif self._authority_of_another(source, now):
            cause = REFUSED_AUTHORITY
        elif self.state == ST_EMERGENCY:
            cause = REFUSED_STOP_LATCH
        elif self.state == S.LINK_LOST:
            cause = REFUSED_LINK_LOST
        elif self.state == S.BATTERY_LOCK:
            cause = REFUSED_BATTERY
        elif not self.is_operational():
            cause = REFUSED_NOT_IN_OPERATION
        if cause is not None:
            self.commands_refused += 1
            logged = self._refusal_logged.get(cause)
            if logged is None or now - logged >= self.REFUSAL_LOG_PERIOD_S:
                self._refusal_logged[cause] = now
                self.say(
                    'command refused: %s (linear %r, angular %r, refused so far %d)'
                    % (cause, linear_x, angular_z, self.commands_refused)
                )
            return cause
        self._command = scale_command(float(linear_x), float(angular_z), self.limits)
        self._command_time = now
        self._command_is_new = True
        if source == self._authority:
            self._authority_time = now
        return None

    def hold_authority(self, holder: str, now: float) -> None:
        """Give the authority to one commander: the others are refused while it lasts."""
        if self._authority != holder:
            self.say('authority over the commands taken by %s' % holder)
        self._authority = holder
        self._authority_time = now

    def release_authority(self, holder: str) -> None:
        """Take the authority back from the commander that holds it."""
        if self._authority == holder:
            self._authority = None
            self.say('authority over the commands given back by %s' % holder)

    def _authority_of_another(self, source: str, now: float) -> bool:
        """Return True when a commander other than source holds the authority and is alive."""
        if self._authority is None or source == self._authority:
            return False
        if now - self._authority_time > self.command_timeout_s:
            self.say('authority of %s ended: silent for the time-out' % self._authority)
            self._authority = None
            return False
        return True

    def request_velocity(self, linear_x: float, angular_z: float) -> bool:
        """Offer a velocity command with the time of the last pass; True when accepted."""
        return self.offer_command(linear_x, angular_z, self._now) is None

    def request_wheel_speeds(self, left: float, right: float) -> bool:
        """
        Refuse a command by track speeds.

        The command of the base for it (type 1) is not in the interface of
        the robot (BJ-ICD-001 chapter 4.1) and the sketch never relays it.
        """
        self.say('command by track speeds refused: not in the interface of the robot')
        return False

    def request_emergency_stop(self) -> bool:
        """Raise the emergency of the robot. Return False when there is none to raise."""
        if self.emergency is None:
            return False
        self.emergency.request(self.name, 'emergency stop requested')
        return True

    def request_reset_emergency(self) -> bool:
        """Release the emergency of the robot. Return False when there is none."""
        if self.emergency is None:
            return False
        self.emergency.release(self.name)
        return True

    def request_raw(self, command: dict[str, Any], reply_type: int | None = None) -> bool:
        """Queue a command given as a dictionary, with the reply type to wait for."""
        if len(self._raw_commands) == self._raw_commands.maxlen:
            self.say('command refused, queue full: %r' % (command,))
            return False
        self._raw_commands.append((dict(command), reply_type))
        return True

    def is_operational(self) -> bool:
        """Return True when the machine is in normal operation."""
        return self.state in (ST_IDLE, S.MOVING, S.SEND_COMMAND, S.WAIT_FOR_REPLY)

    def feedback_age(self, now: float) -> float | None:
        """Return the seconds since the last valid feedback line, or None."""
        return None if self.telemetry_time is None else now - self.telemetry_time

    def command_in_force(self) -> tuple[float, float]:
        """Return the command in force: linear m/s, angular rad/s."""
        return self._command

    def link_status(self, now: float) -> dict[str, Any]:
        """Return the counters and the conditions of the link (BJ-ICD-001, LinkStatus)."""
        recent = [when for when in self._feedback_times if now - when <= 1.0]
        return {
            'rx_lines': self.rx_lines,
            'rx_bytes': self.rx_bytes,
            'tx_lines': self.tx_lines,
            'rx_dropped': self.port.rx_dropped if self.port is not None else 0,
            'tx_dropped': self.port.tx_refused if self.port is not None else 0,
            'rx_invalid': self.rx_invalid,
            'commands_refused': self.commands_refused,
            'odometer_jumps': self.odometry.jumps,
            'feedback_rate_hz': float(len(recent)),
            'link_lost': self.state == S.LINK_LOST,
            'battery_lock': self.state == S.BATTERY_LOCK,
            'command_age_s': now - self._command_time,
        }

    # ---- main loop -----------------------------------------------------------
    def loop_manager(self, now: float) -> None:
        """Run the machine once; the alive message for the sketch goes out first."""
        self._send_alive(now)
        super().loop_manager(now)

    def _send_alive(self, now: float) -> None:
        """Send the alive message every ALIVE_PERIOD_S, in every state but STOPPED."""
        if self.alive_topic is None or self.state == ST_STOPPED:
            return
        if self._alive_port is None:
            self._alive_port = self.alive_topic.open_user(self.name + '/ALIVE', listen=False)
        if self._alive_sent is None or now - self._alive_sent >= self.ALIVE_PERIOD_S:
            if self._alive_port.send(b'alive'):
                self._alive_sent = now

    # ---- helpers ---------------------------------------------------------
    def _notify(self, kind: str, payload: Any) -> None:
        """Call every listener with one event."""
        for listener in self.listeners:
            listener(kind, payload)

    def _send(self, command: dict[str, Any], first: bool = False) -> bool:
        """
        Hand a command to the channel; return False when the channel is busy.

        With `first` the command goes before every line that waits, which are
        dropped: for the stop of the base (BJ-SRS-SAF-003).
        """
        if self.port is None:
            return False
        frame = proto.encode(command)
        if first:
            self.port.send_first(frame)
        elif not self.port.send(frame):
            return False
        self.tx_lines += 1
        self._notify('line', ('TX', self._now, frame.decode('ascii').rstrip('\n')))
        self._notify('command', command)
        return True

    def _send_velocity(self, command: tuple[float, float], first: bool = False) -> bool:
        """Hand a velocity line to the channel; `first` as in `_send`."""
        sent = self._send({'T': proto.T_ROS_CTRL, 'X': command[0], 'Z': command[1]}, first)
        if sent:
            self._velocity_sent = command
        return sent

    def _send_command_in_force(self, now: float) -> None:
        """Send the command in force when it is new or when its period has passed."""
        sent = self._command_sent_time
        due = sent is None or now - sent >= self.command_period_s
        early = (
            self._command_is_new
            and sent is not None
            and now - sent >= self.command_period_s * self.MIN_COMMAND_GAP_FACTOR
        )
        # Zero after a motion is a stop: it goes before the motion lines that
        # still wait in the channel, and they are dropped.
        stops = self._command == ZERO and self._velocity_sent != ZERO
        if (due or early or stops) and self._send_velocity(self._command, first=stops):
            self._command_sent_time = now
            self._command_is_new = False

    def _drain(self, now: float) -> dict[str, Any] | None:
        """Take every waiting line from the channel. Bounded by the queue depth."""
        reply = None
        if self.port is None:
            return reply
        while True:
            frame = self.port.receive()
            if frame is None:
                break
            self.rx_lines += 1
            self.rx_bytes += len(frame) + 1  # the line feed is counted
            self._notify('line', ('RX', now, frame.decode('utf-8', errors='replace')))
            data = proto.decode(frame) if len(frame) <= self.MAX_LINE_CHARS else None
            if data is None:
                self.rx_invalid += 1
                self.unparsed_frames += 1
                self._notify('unparsed', frame)
                continue
            kind = data.get('T')
            if kind == proto.T_FEEDBACK_BASE_INFO:
                self._take_feedback(data, now)
            elif kind == proto.T_FEEDBACK_IMU_DATA and not (
                self._pending is not None and self._pending[1] == kind
            ):
                self._take_orientation(data)
            else:
                if kind == proto.T_FEEDBACK_IMU_DATA:
                    self._take_orientation(data)  # asked as a raw command: both uses
                self._notify('reply', data)
                if self._pending is not None and reply is None and kind == self._pending[1]:
                    reply = data
                else:
                    self.replies.append((now, None, data))
        return reply

    def _take_feedback(self, data: dict[str, Any], now: float) -> None:
        """Use one feedback line: SI values, odometry, battery times, listeners."""
        feedback = convert_feedback(data, self.scales)
        if feedback is None:
            self.rx_invalid += 1
            return
        self.feedback = feedback
        self.telemetry = proto.split_by_domain(data)
        self.telemetry_time = now
        self.feedback_frames += 1
        self._feedback_times.append(now)
        self.odometry.update(feedback.left_counts, feedback.right_counts, now)
        if feedback.voltage < self.battery_error_voltage:
            if self._battery_low_since is None:
                self._battery_low_since = now
        else:
            self._battery_low_since = None
        if feedback.voltage > self.battery_warn_voltage:
            if self._battery_high_since is None:
                self._battery_high_since = now
        else:
            self._battery_high_since = None
        self._notify('feedback', (now, feedback))
        self._notify('telemetry', self.telemetry)

    def _take_orientation(self, data: dict[str, Any]) -> None:
        """Use the answer to command 126: the quaternion computed by the base."""
        values = [data.get(key) for key in ('q0', 'q1', 'q2', 'q3')]
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                self.rx_invalid += 1
                return
            if not math.isfinite(value):
                self.rx_invalid += 1
                return
        self.orientation = (
            float(values[0]),  # type: ignore[arg-type]
            float(values[1]),  # type: ignore[arg-type]
            float(values[2]),  # type: ignore[arg-type]
            float(values[3]),  # type: ignore[arg-type]
        )
        self._notify('orientation', (self._now, self.orientation))

    def _clear_command(self) -> None:
        """Set zero as command in force; what was asked before is forgotten."""
        self._command = ZERO
        self._command_is_new = False

    def release(self) -> None:
        """Free the resources of the machine at once."""
        if self.port is not None:
            self.channel.close_user(self.port)
            self.port = None

    # ---- states --------------------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT: leave the channel, clear data and queues."""
        self.release()
        self.feedback = None
        self.orientation = None
        self.telemetry = {}
        self.telemetry_time = None
        self._feedback_times.clear()
        self._raw_commands.clear()
        self._pending = None
        self._config_step = 0
        self._clear_command()
        self._command_sent_time = None
        self._battery_low_since = None
        self._battery_high_since = None
        self._orientation_asked = None
        self.change_machine_state(ST_SETUP, True)

    def state_setup(self, now: float) -> None:
        """Handle state SETUP: attach to the channel."""
        self.port = self.channel.open_user(self.name)
        self.change_machine_state(S.WAIT_FOR_CHANNEL_READY, True)

    def state_wait_for_channel_ready(self, now: float) -> None:
        """Handle state WAIT_FOR_CHANNEL_READY. Precondition: the channel is open."""
        if self.channel.is_ready():
            self.change_machine_state(S.CONFIGURE_LINK, True)
        elif getattr(self.channel, 'waiting_for_owner', bool)():
            return  # another process owns the link: waiting for it is not a fault
        elif self.in_state_for(now) > self.CHANNEL_READY_TIMEOUT_S:
            self.fail(
                'channel %s not ready after %.1f s'
                % (self.channel.name, self.CHANNEL_READY_TIMEOUT_S),
                REASON_CHANNEL_NOT_READY,
            )

    def _configure_step(self) -> bool:
        """Send one line of the configuration of the link; True when all are sent."""
        steps = (
            {'T': proto.T_UART_ECHO_MODE, 'cmd': 0},
            {'T': proto.T_FEEDBACK_FLOW_INTERVAL, 'cmd': int(self.feedback_interval_ms)},
            {'T': proto.T_BASE_FEEDBACK_FLOW, 'cmd': 1},
        )
        if self._config_step < len(steps):
            if self._send(steps[self._config_step]):  # one line per call
                self._config_step += 1
            return False
        return True

    def state_configure_link(self, now: float) -> None:
        """Handle state CONFIGURE_LINK: echo off, feedback interval, feedback flow on."""
        if self._configure_step():
            self.change_machine_state(S.WAIT_FOR_FIRST_FEEDBACK, True)

    def state_wait_for_first_feedback(self, now: float) -> None:
        """Handle state WAIT_FOR_FIRST_FEEDBACK. Precondition: one valid feedback line."""
        self._drain(now)
        if self.telemetry_time is not None:
            self.say('first feedback received, domains: ' + ', '.join(sorted(self.telemetry)))
            self.operational()
            self.change_machine_state(ST_IDLE, True)
        elif self.in_state_for(now) > self.FIRST_FEEDBACK_TIMEOUT_S:
            self.fail(
                'no feedback from the board within %.1f s' % self.FIRST_FEEDBACK_TIMEOUT_S,
                REASON_NO_FEEDBACK,
            )

    def _operate(self, now: float) -> bool:
        """
        Do the work common to IDLE and MOVING; return False when the state was left.

        Read the base, watch the link and the battery, let the command in
        force expire, send it, ask the orientation.
        """
        self._drain(now)
        age = self.feedback_age(now)
        if age is not None and age > self.link_lost_after_s:
            self.change_machine_state(
                S.LINK_LOST, True, 'no valid feedback for %.2f s' % age, REASON_FEEDBACK_LOST
            )
            return False
        low = self._battery_low_since
        if low is not None and now - low >= self.BATTERY_HOLD_S:
            self.change_machine_state(
                S.BATTERY_LOCK,
                True,
                'battery below %.1f V for %.0f s' % (self.battery_error_voltage, now - low),
            )
            return False
        if self._command != ZERO and now - self._command_time > self.command_timeout_s:
            self._clear_command()
            self.command_timeouts += 1
            self.say(
                'command not renewed for %.1f s: zero speed in force' % self.command_timeout_s
            )
        self._send_command_in_force(now)
        asked = self._orientation_asked
        if asked is None or now - asked >= self.ORIENTATION_PERIOD_S:
            if self._send({'T': proto.T_GET_IMU_DATA}):
                self._orientation_asked = now
        return True

    def state_idle(self, now: float) -> None:
        """Handle state IDLE: command in force zero, sent at 10 Hz."""
        if not self._operate(now):
            return
        if self._command != ZERO:
            self.change_machine_state(S.MOVING, True)
        elif self._raw_commands:
            self.call_machine_state(S.SEND_COMMAND, True)

    def state_moving(self, now: float) -> None:
        """Handle state MOVING: command in force not zero, sent at 10 Hz."""
        if not self._operate(now):
            return
        if self._command == ZERO:
            self.change_machine_state(ST_IDLE, True)
        elif self._raw_commands:
            self.call_machine_state(S.SEND_COMMAND, True)

    def state_send_command(self, now: float) -> None:
        """Handle state SEND_COMMAND: hand one queued raw command to the channel."""
        self._drain(now)
        if not self._raw_commands:
            self.return_machine_state(True)
            return
        command, reply_type = self._raw_commands[0]
        if not self._send(command):
            return  # channel queue full: try at the next call
        self._raw_commands.popleft()
        if reply_type is None:
            self.return_machine_state(True)
        else:
            self._pending = (command, reply_type, now)
            self.change_machine_state(S.WAIT_FOR_REPLY, True)

    def state_wait_for_reply(self, now: float) -> None:
        """Handle state WAIT_FOR_REPLY. Precondition: reply of the expected type, or timeout."""
        reply = self._drain(now)
        self._send_command_in_force(now)  # the command in force does not wait for a reply
        if self._pending is None:  # nothing is awaited: back to the caller
            self.return_machine_state(True)
            return
        command, reply_type, sent = self._pending
        if reply is not None:
            self.replies.append((now, command, reply))
            self._pending = None
            self.return_machine_state(True)
        elif now - sent > self.REPLY_TIMEOUT_S:
            self.replies.append((now, command, None))
            self.say(
                'no reply of type %r to %r within %.1f s'
                % (reply_type, command, self.REPLY_TIMEOUT_S)
            )
            self._pending = None
            self.return_machine_state(True)

    def state_link_lost(self, now: float) -> None:
        """
        Handle state LINK_LOST: hold the base stopped and try to get the link back.

        The stop of the base goes out at once and every STOP_REPEAT_S. The
        configuration of the link is sent again CONFIGURE_ATTEMPTS times, one
        every CONFIGURE_ATTEMPT_S. A valid feedback line ends the state; when
        none comes after the last attempt the machine goes to FAILURE.
        """
        entered = self.entered_state_in
        self._drain(now)
        if self.telemetry_time is not None and self.telemetry_time > entered:
            self.say('feedback is back after %.1f s' % (now - entered))
            self.change_machine_state(ST_IDLE, True)
            return
        if self._stop_sent is None or now - self._stop_sent >= self.STOP_REPEAT_S:
            # The first stop goes before every line that waits in the channel.
            if self._send({'T': proto.T_EMERGENCY_STOP}, first=self._stop_sent is None):
                self._stop_sent = now
            return  # one line per call
        if self._config_step < 3:
            self._configure_step()
            return
        if now - self._attempt_time >= self.CONFIGURE_ATTEMPT_S:
            if self._attempts < self.CONFIGURE_ATTEMPTS:
                self._attempts += 1
                self._attempt_time = now
                self._config_step = 0
                self.say(
                    'link lost: configuring again, attempt %d of %d'
                    % (self._attempts, self.CONFIGURE_ATTEMPTS)
                )
            else:
                self.fail(
                    'link lost: no feedback after %d attempts' % self.CONFIGURE_ATTEMPTS,
                    REASON_FEEDBACK_LOST,
                )

    def state_battery_lock(self, now: float) -> None:
        """Handle state BATTERY_LOCK: zero speed at 10 Hz until the voltage is back."""
        self._drain(now)
        age = self.feedback_age(now)
        if age is not None and age > self.link_lost_after_s:
            self.change_machine_state(
                S.LINK_LOST, True, 'no valid feedback for %.2f s' % age, REASON_FEEDBACK_LOST
            )
            return
        high = self._battery_high_since
        if high is not None and now - high >= self.BATTERY_HOLD_S:
            self._battery_low_since = None
            self.change_machine_state(
                ST_IDLE, True, 'battery above %.1f V for %.0f s' % (self.battery_warn_voltage, 5.0)
            )
            return
        self._send_command_in_force(now)

    # ---- actions on entering a state ------------------------------------------
    def on_enter_state(self, state: int) -> None:
        """Forget what must not survive the entry to a state where motion is not allowed."""
        if state in (ST_EMERGENCY, S.LINK_LOST, S.BATTERY_LOCK, ST_STOPPING):
            self._clear_command()
            self._raw_commands.clear()
            self._pending = None
            self._stop_sent = None
            self._reset_sent = None
        if state == S.LINK_LOST:
            self._attempts = 1  # the first attempt is made at once
            self._attempt_time = self._now
            self._config_step = 0
            self.say('link lost: configuring again, attempt 1 of %d' % self.CONFIGURE_ATTEMPTS)
        if state == S.BATTERY_LOCK:
            self._command_is_new = True  # zero speed at once
        if state == ST_STOPPING:
            self._final_zero_sent = False

    # ---- stop asked by the process -----------------------------------------------
    def state_stopping(self, now: float) -> None:
        """
        Handle state STOPPING: zero speed as the last line, then leave the channel.

        The channel is left when the channel manager has taken the line, or
        after STOPPING_TIMEOUT_S when it does not take it.
        """
        if self.port is None and self.channel.is_ready():
            self.port = self.channel.open_user(self.name)  # zero speed must get through
        if not self._final_zero_sent and self._send_velocity(ZERO, first=True):
            self._final_zero_sent = True
            return
        taken = self.port is None or (self._final_zero_sent and not self.port.tx)
        if taken or self.in_state_for(now) > self.STOPPING_TIMEOUT_S:
            self.release()
            if self._alive_port is not None and self.alive_topic is not None:
                self.alive_topic.close_user(self._alive_port)
                self._alive_port = None
            self.change_machine_state(ST_STOPPED, True)

    # ---- emergency (R21) -----------------------------------------------------
    def state_emergency(self, now: float) -> None:
        """
        Handle state EMERGENCY: stop the base and keep it stopped.

        The stop command goes to the driver board at once and is repeated
        every STOP_REPEAT_S, in case a line is lost. Nothing else is sent.
        When the stop latch is released the stop of the base is reset and,
        once the channel manager has taken that line, the machine restarts
        from INIT: the link is configured again, as at
        the start, and zero is the command in force.
        """
        if self.port is None and self.channel.is_ready():
            self.port = self.channel.open_user(self.name)  # the stop must get through
        self._drain(now)
        if self.emergency is not None and self.emergency.active:
            self._reset_sent = None
            sent = self._stop_sent
            if sent is None or now - sent >= self.STOP_REPEAT_S:
                # Before every line that waits in the channel: a slow channel
                # must not let older motion lines reach the base after the stop.
                if self._send({'T': proto.T_EMERGENCY_STOP}, first=True):
                    self._stop_sent = now
            return
        if self._reset_sent is None:
            if self.port is None or self._send({'T': proto.T_RESET_EMERGENCY}):
                self._reset_sent = now
            return  # channel busy: the reset is sent at the next call
        # INIT leaves the channel: the reset must have been taken by the manager first.
        waiting = self.port is not None and bool(self.port.tx)
        if waiting and now - self._reset_sent <= self.STOPPING_TIMEOUT_S:
            return
        self.change_machine_state(ST_INIT, True, 'emergency released', REASON_EMERGENCY_RELEASED)
