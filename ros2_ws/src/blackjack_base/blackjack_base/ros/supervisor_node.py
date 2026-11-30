# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Node `supervisor`: brings the managed nodes to active and keeps them there.

Not a managed node itself: it must run when the others do not. Every half
second it asks the lifecycle state of each hardware node (standard service
`get_state`), gives the answers to the rule in supervisor_logic.py and asks
the one transition that the rule returns (standard service `change_state`).
No call waits: requests are sent and their answers are taken when they come.

Services (BJ-ICD-001 chapter 3.2)
    ~/restart_failed   machines in FAILURE restart from INIT, LOCKOUT released
    ~/release_link     hardware nodes deactivated and kept inactive
    ~/take_link        hardware nodes activated again
Topic
    supervisor/state   mode of the supervisor and state of every node, latched
"""

import time
from typing import Any

from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
from lifecycle_msgs.srv import GetState
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from std_msgs.msg import String
from std_srvs.srv import Trigger

from .base_driver_node import latched
from .supervisor_logic import Request
from .supervisor_logic import Supervisor

TRANSITIONS = {
    'configure': Transition.TRANSITION_CONFIGURE,
    'activate': Transition.TRANSITION_ACTIVATE,
    'deactivate': Transition.TRANSITION_DEACTIVATE,
}
STATE_AGE_LIMIT_S = 2.0  # an answer older than this is taken as unknown
STATE_QUERY_TIMEOUT_S = 2.0  # a lost read must not block subsequent polls (LCM-003)


class SupervisorNode(Node):
    """ROS face of the rule of the supervisor."""

    def __init__(self, **arguments: Any) -> None:
        super().__init__('supervisor', **arguments)
        self.declare_parameter('nodes', ['mcu', 'base_driver'])
        self.declare_parameter('max_restarts', 3)
        self.declare_parameter('restart_window', 60.0)
        self.declare_parameter('start_released', False)
        names = tuple(str(name) for name in self.get_parameter('nodes').value)
        self.rule = Supervisor(
            names,
            int(self.get_parameter('max_restarts').value),
            float(self.get_parameter('restart_window').value),
            start_released=bool(self.get_parameter('start_released').value),
        )
        self._get = {name: self.create_client(GetState, name + '/get_state') for name in names}
        self._change = {
            name: self.create_client(ChangeState, name + '/change_state') for name in names
        }
        self._states: dict[str, tuple[str, float]] = {}  # label and time of the answer
        self._asking: dict[str, tuple[Any, float]] = {}  # future and monotonic send time
        self._query_clock = time.monotonic
        self._told = ''
        self._state = self.create_publisher(String, '~/state', latched())
        self.create_service(Trigger, '~/restart_failed', self._on_restart)
        self.create_service(Trigger, '~/release_link', self._on_release)
        self.create_service(Trigger, '~/take_link', self._on_take)
        self.create_timer(0.5, self._step)

    def _now(self) -> float:
        """Return the time of the node in seconds."""
        return self.get_clock().now().nanoseconds * 1.0e-9

    def _known_states(self) -> dict[str, str | None]:
        """Return the state of every node, None when it is not known or too old."""
        now = self._now()
        return {
            name: (
                self._states[name][0] if now - self._states[name][1] <= STATE_AGE_LIMIT_S else None
            )
            if name in self._states
            else None
            for name in self.rule.nodes
        }

    def _step(self) -> None:
        """Ask the states, run the rule, ask the transition it returns, tell the state."""
        query_now = self._query_clock()
        for name, client in self._get.items():
            pending = self._asking.get(name)
            if pending is not None and query_now - pending[1] >= STATE_QUERY_TIMEOUT_S:
                # Invalidate before cancel: cancellation may invoke the callback.
                self._asking.pop(name)
                client.remove_pending_request(pending[0])
                pending[0].cancel()
            if name not in self._asking and client.service_is_ready():
                future = client.call_async(GetState.Request())
                # Register first: an already completed future can call back at once.
                self._asking[name] = (future, query_now)
                future.add_done_callback(lambda done, node=name: self._on_state(node, done))
        states = self._known_states()
        request = self.rule.step(self._now(), states)
        if request is not None:
            self._ask(request)
        text = 'mode %s; %s' % (
            self.rule.mode,
            ', '.join('%s %s' % (name, states[name] or 'unknown') for name in self.rule.nodes),
        )
        if self.rule.lockout_reason:
            text += '; ' + self.rule.lockout_reason
        if text != self._told:
            self._told = text
            self._state.publish(String(data=text))
            self.get_logger().info(text)

    def _on_state(self, name: str, future: Any) -> None:
        """Take the answer of a get_state request."""
        pending = self._asking.get(name)
        if pending is None or pending[0] is not future:
            return  # a late callback cannot retire a newer query or overwrite its state
        self._asking.pop(name)
        result = future.result() if not future.cancelled() and future.exception() is None else None
        if result is not None:
            self._states[name] = (result.current_state.label, self._now())

    def _ask(self, request: Request) -> None:
        """Send one change_state request; its result goes back to the rule."""
        client = self._change[request.node]
        if not client.service_is_ready():
            self.rule.result(request, False)
            return
        self.get_logger().info('asking %s to %s' % (request.node, request.transition))
        message = ChangeState.Request()
        message.transition.id = TRANSITIONS[request.transition]
        future = client.call_async(message)
        future.add_done_callback(lambda done: self._on_changed(request, done))

    def _on_changed(self, request: Request, future: Any) -> None:
        """Take the result of a change_state request."""
        succeeded = future.exception() is None and bool(future.result().success)
        if not succeeded:
            self.get_logger().warning('%s did not %s' % (request.node, request.transition))
        self._states.pop(request.node, None)  # ask its state again before the next decision
        self.rule.result(request, succeeded)

    def _on_restart(self, request: Trigger.Request, response: Trigger.Response) -> Any:
        """Restart the machines through their nodes and release the LOCKOUT."""
        self.rule.restart()
        response.success = True
        response.message = 'nodes taken through inactive; LOCKOUT released'
        return response

    def _on_release(self, request: Trigger.Request, response: Trigger.Response) -> Any:
        """Free the link: the hardware nodes are deactivated and kept inactive."""
        self.rule.release_link()
        response.success = self.rule.mode == 'RELEASED'
        response.message = 'mode ' + self.rule.mode
        return response

    def _on_take(self, request: Trigger.Request, response: Trigger.Response) -> Any:
        """Take the link again: the hardware nodes are activated."""
        self.rule.take_link()
        response.success = self.rule.mode == 'RUN'
        response.message = 'mode ' + self.rule.mode
        return response


def main(arguments: list[str] | None = None) -> None:
    """Run the supervisor until it is asked to end."""
    rclpy.init(args=arguments)
    node = SupervisorNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
