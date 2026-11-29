# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Base class of every Blackjack state machine (rule D-103).

One subclass per file, one file per physical machine or per channel manager.

Contract:
  * The ticker calls loop_manager(now) when the machine is due. loop_manager
    runs the handler of the current state once and returns. No handler waits:
    it enters, checks, does one bounded piece of work and leaves.
  * A condition that must hold before the next phase has its own precondition
    state (name WAIT_FOR_...). The machine stays there, one pass per call,
    until the condition holds or its timeout expires.
  * Any failure goes to ST_ERROR. ERROR counts the error. Within MAX_RETRIES
    it waits retry_interval_s and restarts from ST_INIT. Beyond that the
    machine goes to ST_FAILURE and stays there until reset().
  * The state changes in one function only, change_machine_state(state,
    do_actions): on_exit_state(current), new state stored, on_enter_state(new).
    The two actions run only when do_actions is true.
  * entered_state_in holds the time at which the current state was entered
    (R19); in_state_for(now) is the time spent in it.
  * A machine may set failure_restart_s: after that time in FAILURE it
    restarts from INIT with a fresh error count.
  * A state that is foreseen but not written yet is registered with nyi():
    it logs "NOT YET IMPLEMENTED" and returns to ST_IDLE.
  * The process that owns the machine may stop it and start it again
    (deactivation and activation of a managed node): request_stop() takes
    the machine, from any state, to ST_STOPPING, where it does its last
    actions and leaves its resources, then to ST_STOPPED, where it does
    nothing; request_start() restarts it from ST_INIT. A stop comes before
    the emergency: a stopped machine holds no resource to act with.
"""

from typing import Callable
from typing import NamedTuple

from .bj_emergency import BjEmergency
from .bj_log import BjLog
from .bj_states import MAX_RETRIES
from .bj_states import REASON_EMERGENCY
from .bj_states import REASON_EMERGENCY_RELEASED
from .bj_states import REASON_ERROR_UNSPECIFIED
from .bj_states import REASON_EXCEPTION
from .bj_states import REASON_ILLEGAL_TRANSITION
from .bj_states import REASON_NAMES
from .bj_states import REASON_NO_HANDLER
from .bj_states import REASON_NONE
from .bj_states import REASON_OPERATOR_RESET
from .bj_states import REASON_RESTART_AFTER_FAILURE
from .bj_states import REASON_RETRIES_EXHAUSTED
from .bj_states import REASON_RETRY
from .bj_states import REASON_START_REQUESTED
from .bj_states import REASON_STOP_REQUESTED
from .bj_states import RETRY_INTERVAL_S
from .bj_states import ros_lifecycle_state
from .bj_states import ST_EMERGENCY
from .bj_states import ST_ERROR
from .bj_states import ST_FAILURE
from .bj_states import ST_IDLE
from .bj_states import ST_INIT
from .bj_states import ST_SETUP
from .bj_states import ST_STOPPED
from .bj_states import ST_STOPPING
from .bj_states import STANDARD_STATE_NAMES


class ErrorPolicy(NamedTuple):
    """How a machine recovers from an error (R8). The approach is one, the numbers vary."""

    max_retries: int  # attempts to restart from INIT before FAILURE
    retry_interval_s: float  # wait in ERROR before each attempt
    failure_restart_s: float | None  # time in FAILURE before INIT; None: until reset


class BjStateMachine:
    """Base class of every Blackjack state machine."""

    # Transitions that the machine may make: {state: (states it may go to)}.
    # Every machine takes its table from core/bj_states.py (R20). None: no
    # check, allowed only for the machines of the tests.
    TRANSITIONS: dict[int, tuple[int, ...]] | None = None
    # True: while the emergency is in force the machine leaves its state and
    # does its emergency action. False: it keeps running, because others need
    # it during an emergency (channel managers, the console).
    STOPS_ON_EMERGENCY = True

    def __init__(
        self,
        name: str,
        log: BjLog,
        period_s: float,
        max_retries: int = MAX_RETRIES,
        retry_interval_s: float = RETRY_INTERVAL_S,
    ) -> None:
        self.name = name
        self.log = log
        self.period_s = period_s  # default call period of loop_manager
        self.state_period_s: dict[int, float] = {}  # optional period per state
        self.max_retries = max_retries
        self.retry_interval_s = retry_interval_s
        self.state = ST_INIT
        # Rule R19: time at which the current state was entered, set by
        # change_machine_state() and by nothing else. Same clock as loop_manager().
        self.entered_state_in = 0.0
        # Seconds in FAILURE after which the machine restarts from INIT by
        # itself. None: it stays in FAILURE until reset().
        self.failure_restart_s: float | None = None
        self.error_count = 0
        self.last_error = ''
        # Reason of the last error and of the last state change (R22).
        self.error_reason_id = REASON_NONE
        self.state_reason_id = REASON_NONE
        # Error policies that differ from the default one, by reason of the error.
        # A change that the transition table forbids is a defect of the code:
        # no retry, the machine stops until a reset.
        self.error_policy_by_reason: dict[int, ErrorPolicy] = {
            REASON_ILLEGAL_TRANSITION: ErrorPolicy(0, 0.0, None),
        }
        # State to return to after a state entered with call_machine_state().
        self.return_state = ST_IDLE
        # Emergency of the robot, given by the ticker. None: no emergency exists.
        self.emergency: BjEmergency | None = None
        self.next_due = 0.0  # maintained by the ticker
        self._error_counted = False
        self._error_time = 0.0
        self._failure_logged = False
        self._emergency_released_resources = False
        # Input: a stop was asked by the process and no start has followed.
        self._stop_requested = False
        self._now = 0.0
        self.state_names = dict(STANDARD_STATE_NAMES)
        self.quiet_states: set[int] = set()  # see add_state(quiet=True)
        self.handlers: dict[int, Callable[[float], None]] = {
            ST_INIT: self.state_init,
            ST_SETUP: self.state_setup,
            ST_IDLE: self.state_idle,
            ST_STOPPING: self.state_stopping,
            ST_STOPPED: self._state_stopped,
            ST_EMERGENCY: self.state_emergency,
            ST_ERROR: self._state_error,
            ST_FAILURE: self._state_failure,
        }

    # ---- declaration helpers -------------------------------------------
    def add_state(
        self,
        number: int,
        name: str,
        handler: Callable[[float], None] | None = None,
        quiet: bool = False,
    ) -> None:
        """
        Register a state.

        Without a handler the state is a placeholder. With quiet, changes
        between IDLE and this state are not logged.
        """
        self.state_names[number] = name
        if quiet:
            self.quiet_states.add(number)
        self.handlers[number] = handler if handler is not None else self.nyi

    def state_text(self, number: int | None = None) -> str:
        """Return a state as 'number NAME'."""
        number = self.state if number is None else number
        return '%d %s' % (number, self.state_names.get(number, 'UNKNOWN'))

    def say(self, message: str) -> None:
        """Write a log line with the name and the state of this machine."""
        self.log.write(self.name, self.state_text(), message)

    # ---- transitions (rules R18, R20, R22) ---------------------------------
    def transition_allowed(self, old: int, new: int, reason_id: int = REASON_NONE) -> bool:
        """Return True when the machine may go from one state to another (R20)."""
        if self.TRANSITIONS is None or new in (ST_ERROR, ST_EMERGENCY, ST_STOPPING):
            return True
        if old == ST_STOPPING:
            return new == ST_STOPPED
        if old == ST_STOPPED:
            return new == ST_INIT and reason_id == REASON_START_REQUESTED
        if new == ST_INIT and reason_id == REASON_OPERATOR_RESET:
            return True
        if old == ST_INIT:
            return new == ST_SETUP
        if old == ST_ERROR:
            return new in (ST_INIT, ST_FAILURE)
        if old in (ST_FAILURE, ST_EMERGENCY):
            return new == ST_INIT
        return new in self.TRANSITIONS.get(old, ())

    def change_machine_state(
        self, state: int, do_actions: bool, reason: str = '', reason_id: int = REASON_NONE
    ) -> None:
        """
        Change the state of the machine. No other code may do it.

        It does three things, in this order: calls on_exit_state(current
        state), stores the new state, calls on_enter_state(new state). The
        two functions are called only when do_actions is true.

        reason is free text for the log. reason_id is one of the REASON_...
        numbers of core/bj_states.py: it is kept in state_reason_id, so that
        the exit and enter actions and the states can tell why the machine
        is where it is. It is given for errors, recovery and emergency.

        A change that the transition table of the machine does not allow is
        not made: the machine goes to ERROR with REASON_ILLEGAL_TRANSITION.
        The change is logged, except between IDLE and a state declared quiet
        (frame-level states, one change per frame).
        """
        old = self.state
        if not self.transition_allowed(old, state, reason_id):
            self.fail(
                'transition %s -> %s is not in the transition table'
                % (self.state_text(old), self.state_text(state)),
                REASON_ILLEGAL_TRANSITION,
            )
            return
        if do_actions:
            self.on_exit_state(old)
        self.state = state
        self.state_reason_id = reason_id
        self.entered_state_in = self._now
        if reason or not (old in self.quiet_states or state in self.quiet_states):
            text = '%s -> %s' % (self.state_text(old), self.state_text(state))
            if reason_id != REASON_NONE:
                text += ' / reason %d %s' % (reason_id, REASON_NAMES.get(reason_id, 'UNKNOWN'))
            if reason:
                text += ' / ' + reason
            self.say(text)
        if do_actions:
            self.on_enter_state(state)

    def call_machine_state(
        self, state: int, do_actions: bool, reason: str = '', reason_id: int = REASON_NONE
    ) -> None:
        """
        Go to a state that serves several states, remembering where to return.

        The current state is kept in return_state; the state that is entered
        leaves with return_machine_state(). One level only: a state entered
        by a call does not call another one.
        """
        self.return_state = self.state
        self.change_machine_state(state, do_actions, reason, reason_id)

    def return_machine_state(self, do_actions: bool) -> None:
        """Go back to the state that made the last call_machine_state()."""
        self.change_machine_state(self.return_state, do_actions)

    def on_exit_state(self, state: int) -> None:
        """Actions on leaving a state. Must return at once. Default: none."""

    def on_enter_state(self, state: int) -> None:
        """Actions on entering a state. Must return at once. Default: none."""

    def fail(self, reason: str, reason_id: int = REASON_ERROR_UNSPECIFIED) -> None:
        """Record an error with its reason and go to the ERROR state."""
        self.last_error = reason
        self.error_reason_id = reason_id
        self.error_count += 1  # every pass through fail counts
        self._error_counted = False
        try:
            self.change_machine_state(ST_ERROR, True, reason, reason_id)
        except Exception as exc:  # a failing action must not hide the error
            self.say('state action failed on the way to ERROR: %r' % (exc,))
            self.change_machine_state(ST_ERROR, False, reason, reason_id)

    def error_policy(self) -> ErrorPolicy:
        """Return the recovery policy for the reason of the last error."""
        return self.error_policy_by_reason.get(
            self.error_reason_id,
            ErrorPolicy(self.max_retries, self.retry_interval_s, self.failure_restart_s),
        )

    def ros_lifecycle(self) -> str:
        """Return the ROS 2 lifecycle state that the current state corresponds to."""
        return ros_lifecycle_state(self.state)

    def operational(self) -> None:
        """Call when IDLE is reached after a complete INIT and SETUP."""
        self.error_count = 0

    def reset(self) -> None:
        """Operator action: leave FAILURE or ERROR and start again."""
        self.error_count = 0
        self._failure_logged = False
        self.change_machine_state(ST_INIT, True, 'reset requested', REASON_OPERATOR_RESET)

    def request_stop(self) -> None:
        """Ask the machine to stop: last actions, resources left, then nothing."""
        self._stop_requested = True

    def request_start(self) -> None:
        """Ask a stopped machine to start again from INIT."""
        self._stop_requested = False
        if self.state in (ST_STOPPING, ST_STOPPED):
            if self.state == ST_STOPPING:
                self.change_machine_state(ST_STOPPED, True)
            self.error_count = 0
            self._failure_logged = False
            self.change_machine_state(ST_INIT, True, 'start requested', REASON_START_REQUESTED)

    def stopped(self) -> bool:
        """Return True when the machine was stopped by its process, or is stopping."""
        return self.state in (ST_STOPPING, ST_STOPPED)

    def in_state_for(self, now: float) -> float:
        """Return the seconds spent in the current state."""
        return now - self.entered_state_in

    # ---- entry point called by the ticker --------------------------------
    def loop_manager(self, now: float) -> None:
        """
        Run the machine once. Called by the ticker.

        The emergency comes first (R21): while it is in force, a machine
        that stops on emergency does not run the state it was in; it goes to
        EMERGENCY and does its emergency action.
        """
        self._now = now
        stopping = self.state in (ST_STOPPING, ST_STOPPED)
        if self._stop_requested and not stopping:
            self.change_machine_state(ST_STOPPING, True, 'stop requested', REASON_STOP_REQUESTED)
            stopping = True
        emergency = self.emergency is not None and self.emergency.active
        if emergency and self.STOPS_ON_EMERGENCY and self.state != ST_EMERGENCY and not stopping:
            self.change_machine_state(ST_EMERGENCY, True, 'emergency in force', REASON_EMERGENCY)
        handler = self.handlers.get(self.state)
        if handler is None:
            self.fail('no handler for state %d' % self.state, REASON_NO_HANDLER)
            return
        try:
            handler(now)
        except Exception as exc:  # a handler must never stop the ticker
            if self.state == ST_STOPPING:
                # A stop must end: no retry from here, the resources are left at once.
                self.say('exception while stopping, resources left at once: %r' % (exc,))
                self._leave_after_failed_stop()
                return
            self.fail('exception in %s: %r' % (self.state_text(), exc), REASON_EXCEPTION)

    def _leave_after_failed_stop(self) -> None:
        """End a stop whose last actions failed: free the resources and be STOPPED."""
        try:
            self.release()
        except Exception as exc:
            self.say('release failed: %r' % (exc,))
        self.change_machine_state(ST_STOPPED, False)

    def period_now(self) -> float:
        """Return the call period of the current state, in seconds."""
        return self.state_period_s.get(self.state, self.period_s)

    # ---- standard states -------------------------------------------------
    def state_init(self, now: float) -> None:
        """Handle state INIT. Every machine provides its own."""
        raise NotImplementedError

    def state_setup(self, now: float) -> None:
        """Handle state SETUP. Every machine provides its own."""
        raise NotImplementedError

    def state_idle(self, now: float) -> None:
        """Handle state IDLE. Every machine provides its own."""
        raise NotImplementedError

    def nyi(self, now: float) -> None:
        """Handle a state that is declared and not yet implemented."""
        self.say('NOT YET IMPLEMENTED')
        self.change_machine_state(ST_IDLE, True)

    def state_emergency(self, now: float) -> None:
        """
        Handle state EMERGENCY: shut down cleanly, then wait for the release.

        Default emergency action: the resources are freed once, on entry.
        When the emergency is released the machine restarts from INIT. A
        machine with something to do in an emergency provides its own.
        """
        if self.emergency is not None and self.emergency.active:
            if not self._emergency_released_resources:
                self._emergency_released_resources = True
                self.release()
            return
        self._emergency_released_resources = False
        self.change_machine_state(ST_INIT, True, 'emergency released', REASON_EMERGENCY_RELEASED)

    def state_stopping(self, now: float) -> None:
        """
        Handle state STOPPING: do the last actions, leave the resources.

        Default: the resources are freed at once. A machine with something to
        do before it leaves (the driver sends zero speed) provides its own
        and ends in STOPPED.
        """
        self.release()
        self.change_machine_state(ST_STOPPED, True)

    def _state_stopped(self, now: float) -> None:
        """Handle state STOPPED: nothing is done until request_start()."""

    def release(self) -> None:
        """Free the resources at once. Called on entry to ERROR and by INIT."""

    def _state_error(self, now: float) -> None:
        """Handle state ERROR: count, release, wait, retry from INIT."""
        policy = self.error_policy()
        if not self._error_counted:
            self._error_counted = True
            self._error_time = now
            try:
                self.release()
            except Exception as exc:
                self.say('release failed: %r' % (exc,))
            if self.error_count > policy.max_retries:
                self.change_machine_state(
                    ST_FAILURE,
                    True,
                    'error %d exceeds %d retries: %s'
                    % (self.error_count, policy.max_retries, self.last_error),
                    REASON_RETRIES_EXHAUSTED,
                )
                return
            self.say(
                'error %d of %d, retry in %.1f s: %s'
                % (self.error_count, policy.max_retries, policy.retry_interval_s, self.last_error)
            )
            return
        if now - self._error_time >= policy.retry_interval_s:
            self.change_machine_state(
                ST_INIT,
                True,
                'retry %d of %d' % (self.error_count, policy.max_retries),
                REASON_RETRY,
            )

    def _state_failure(self, now: float) -> None:
        """Handle state FAILURE: stay stopped until reset() or the restart time."""
        restart_s = self.error_policy().failure_restart_s
        if not self._failure_logged:
            self._failure_logged = True
            if restart_s is None:
                self.say('machine stopped, reset() required: ' + self.last_error)
            else:
                self.say(
                    'machine stopped, restart from INIT in %.1f s: %s'
                    % (restart_s, self.last_error)
                )
        # Nothing waits here: each call compares the time spent in the state.
        if restart_s is not None and self.in_state_for(now) >= restart_s:
            self.error_count = 0
            self._failure_logged = False
            self.change_machine_state(
                ST_INIT,
                True,
                'restart after %.1f s in FAILURE' % restart_s,
                REASON_RESTART_AFTER_FAILURE,
            )
