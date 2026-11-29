# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
The hardware process: managed nodes `mcu` and `base_driver`, node `gamepad`, one executor.

One process owns the link, because the link is one channel: the two nodes
share the client of the router, the channel manager, the copy of the stop
latch and the log (LinkContext). The machines are run by one timer of 5 ms,
which takes the place of the ticker of the standalone applications.

Beside the two nodes the process publishes, for all its machines:
    log               every log line, with its fields apart (LogLine), and the same
                      line on /rosout through the logger of the node it belongs to
    machine_states    state of every machine, at 2 Hz and at every change
    /diagnostics      link, battery, log, stop latch, machines, at 1 Hz
These three are plain publishers of node `mcu`: they tell the state of the
process in every lifecycle state of the nodes.

Parameter of node `mcu`, read once at the start of the process:
    router_address    address of the router, or `sim` for the simulated link
                      (BJ-SRS-DEP-005). Default: the socket of the board.
"""

import time
from typing import Any

from blackjack_interfaces.msg import LogLine
from blackjack_interfaces.msg import MachineState
from blackjack_interfaces.msg import MachineStates
from builtin_interfaces.msg import Time as TimeMessage
from diagnostic_msgs.msg import DiagnosticArray
from diagnostic_msgs.msg import DiagnosticStatus
from diagnostic_msgs.msg import KeyValue
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.executors import SingleThreadedExecutor

from .base_driver_node import BaseDriverNode
from .base_driver_node import latched
from .gamepad_node import GamepadNode
from .link_context import LinkContext
from .log_sink import ERROR
from .log_sink import FATAL
from .log_sink import LogSink
from .log_sink import WARN
from .mcu_node import McuNode
from ..core.bj_state_machine import BjStateMachine

DEFAULT_ROUTER = 'unix:///var/run/arduino-router.sock'
TICK_PERIOD_S = 0.005
OK, WARNING, FAILED = DiagnosticStatus.OK, DiagnosticStatus.WARN, DiagnosticStatus.ERROR


class HardwareProcess:
    """The two managed nodes, what they share, and the publishers of the process."""

    def __init__(self, **node_arguments: Any) -> None:
        # Node mcu is created first with a context that is completed below: it
        # carries the parameter that tells where the router is.
        probe = rclpy.create_node('hardware_parameters', **node_arguments)
        probe.declare_parameter('router_address', DEFAULT_ROUTER)
        address = str(probe.get_parameter('router_address').value)
        namespace = probe.get_namespace().strip('/') or 'blackjack'
        probe.destroy_node()
        self.context = LinkContext(address, namespace)
        self.sink = LogSink()
        self.context.log.sinks.append(self._take_log_line)
        self.mcu = McuNode(self.context, **node_arguments)
        self.driver = BaseDriverNode(self.context, **node_arguments)
        self.gamepad = GamepadNode(self.context, self.driver, self.mcu, **node_arguments)
        self.context.log.write(
            namespace + '/MAIN',
            'START',
            'hardware process, namespace %s, router %s' % (namespace, address),
        )
        self._log = self.mcu.create_publisher(LogLine, 'log', latched(1000))
        self._states = self.mcu.create_publisher(MachineStates, 'machine_states', latched())
        self._diagnostics = self.mcu.create_publisher(DiagnosticArray, '/diagnostics', 10)
        self._states_told: list[tuple[str, int]] = []
        self.mcu.create_timer(TICK_PERIOD_S, self._tick)
        self.mcu.create_timer(0.5, self._publish_states)
        self.mcu.create_timer(1.0, self._publish_diagnostics)

    # ---- machines --------------------------------------------------------------------
    def _tick(self) -> None:
        """Run the machines that are due, then publish what they wrote and what changed."""
        self.context.tick()
        self._publish_log()
        now = [(machine.name, machine.state) for machine in self.context.ticker.machines]
        if now != self._states_told:
            self._publish_states()

    # ---- log -------------------------------------------------------------------------
    def _take_log_line(self, line: str) -> None:
        """Sink of the log of the machines: queue the line with the time of now."""
        self.sink.take(line, self.mcu.get_clock().now().nanoseconds)

    def _publish_log(self) -> None:
        """Publish the queued log lines on `log` and on /rosout (BJ-SRS-LOG-002, LOG-003)."""
        for record in self.sink.records():
            message = LogLine()
            message.stamp = TimeMessage(
                sec=record.time_ns // 1_000_000_000, nanosec=record.time_ns % 1_000_000_000
            )
            message.module = record.module
            message.state = record.state
            message.state_name = record.state_name
            message.message = record.message
            message.level = record.level
            message.reason_id = record.reason_id
            message.source_uptime_ms = record.source_uptime_ms
            self._log.publish(message)
            node = self.driver if record.module.endswith('/UGV02') else self.mcu
            logger = node.get_logger()
            text = '%s | %d %s | %s' % (
                record.module,
                record.state,
                record.state_name,
                record.message,
            )
            if record.level >= FATAL:
                logger.fatal(text)
            elif record.level >= ERROR:
                logger.error(text)
            elif record.level >= WARN:
                logger.warning(text)
            else:
                logger.info(text)

    # ---- states and diagnostics --------------------------------------------------------
    def _machine_state(self, machine: BjStateMachine, now: float) -> MachineState:
        """Return the state of one machine as a message (BJ-SRS-DIA-001, LCM-008)."""
        message = MachineState()
        message.name = machine.name
        message.state = machine.state
        message.state_name = machine.state_names.get(machine.state, 'UNKNOWN')
        message.lifecycle = machine.ros_lifecycle()
        message.time_in_state_s = max(0.0, machine.in_state_for(now))
        message.error_count = min(machine.error_count, 65535)
        message.reason_id = machine.error_reason_id
        message.last_error = machine.last_error
        return message

    def _publish_states(self) -> None:
        """Publish the state of every machine of the process."""
        now = time.monotonic()
        machines = self.context.ticker.machines
        message = MachineStates()
        message.stamp = self.mcu.get_clock().now().to_msg()
        message.machines = [self._machine_state(machine, now) for machine in machines]
        self._states_told = [(machine.name, machine.state) for machine in machines]
        self._states.publish(message)

    def _status(self, name: str, level: bytes, text: str, values: dict[str, Any]) -> Any:
        """Return one diagnostic status."""
        status = DiagnosticStatus()
        status.name = '%s: %s' % (self.context.namespace, name)
        status.hardware_id = self.context.namespace
        status.level = level
        status.message = text
        status.values = [KeyValue(key=key, value=str(value)) for key, value in values.items()]
        return status

    def _publish_diagnostics(self) -> None:
        """Publish /diagnostics (BJ-SRS-DIA-002, DIA-003, DIA-004)."""
        now = time.monotonic()
        array = DiagnosticArray()
        array.header.stamp = self.mcu.get_clock().now().to_msg()
        latch = self.context.emergency
        array.status.append(
            self._status(
                'stop latch',
                WARNING if latch.active else OK,
                ('set: %s' % latch.reason) if latch.active else 'released',
                {
                    'active': latch.active,
                    'latch of the sketch': latch.latch,
                    'requests': latch.count,
                },
            )
        )
        array.status.append(
            self._status(
                'log',
                WARNING if self.sink.dropped else OK,
                '%d lines dropped' % self.sink.dropped if self.sink.dropped else 'no line dropped',
                {'lines': self.sink.taken, 'dropped': self.sink.dropped},
            )
        )
        machine = self.driver.machine
        if machine is not None:
            link = machine.link_status(now)
            rate = link['feedback_rate_hz']
            nominal = 1000.0 / float(self.driver.values['feedback_interval_ms'])
            if link['link_lost'] or not machine.is_operational():
                level, text = FAILED, 'link not in operation: ' + machine.state_text()
            elif abs(rate - nominal) > 0.2 * nominal:
                level, text = WARNING, 'feedback rate %.1f Hz, expected %.0f Hz' % (rate, nominal)
            else:
                level, text = OK, 'feedback at %.1f Hz' % rate
            array.status.append(self._status('link', level, text, link))
            volts = machine.feedback.voltage if machine.feedback is not None else None
            warn = float(self.driver.values['battery_warn_voltage'])
            error = float(self.driver.values['battery_error_voltage'])
            if volts is None:
                level, text = WARNING, 'no voltage read yet'
            elif volts < error:
                level, text = FAILED, '%.2f V, below %.1f V' % (volts, error)
            elif volts < warn:
                level, text = WARNING, '%.2f V, below %.1f V' % (volts, warn)
            else:
                level, text = OK, '%.2f V' % volts
            array.status.append(
                self._status(
                    'battery', level, text, {'voltage': volts, 'lock': link['battery_lock']}
                )
            )
        for one in self.context.ticker.machines:
            failed = one.ros_lifecycle() in ('errorprocessing', 'finalized')
            array.status.append(
                self._status(
                    'machine ' + one.name.rsplit('/', 1)[-1],
                    FAILED if failed else OK,
                    one.state_text(),
                    {
                        'lifecycle': one.ros_lifecycle(),
                        'errors': one.error_count,
                        'last error': one.last_error,
                    },
                )
            )
        self._diagnostics.publish(array)

    # ---- end -------------------------------------------------------------------------
    def close(self) -> None:
        """Stop every machine with zero speed as its last line and give the link back."""
        self.context.log.write(self.context.namespace + '/MAIN', 'END', 'stopping the machines')
        self.context.close()
        if rclpy.ok():
            self._publish_log()
            return
        # ROS is already down (stop signal): the last lines go to the standard
        # output, where the log of the container keeps them.
        for record in self.sink.records(at_most=self.sink.depth):
            print(
                '%s | %d %s | %s'
                % (record.module, record.state, record.state_name, record.message),
                flush=True,
            )


def main(arguments: list[str] | None = None) -> None:
    """Run the hardware process until it is asked to end."""
    rclpy.init(args=arguments)
    process = HardwareProcess()
    executor = SingleThreadedExecutor()
    executor.add_node(process.mcu)
    executor.add_node(process.driver)
    executor.add_node(process.gamepad)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        process.close()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
