# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
What the managed nodes of the hardware process share: log, stop latch, ticker, link.

Not a machine and not a node: the composition of the process. It imports
nothing from ROS, so that the way the nodes take and leave the link is tested
on any host.

The link is one channel for two nodes (`mcu` and `base_driver`): the channel
manager takes the methods of the router when the first node becomes active
and gives them back when the last one leaves (BJ-SRS-LCM-009, LCM-010).
"""

import functools
import time
import traceback
from typing import Any
from typing import Callable
from typing import TypeVar

from ..channels.bridge_channel_manager import BridgeChannelManager
from ..core.bj_emergency import BjEmergency
from ..core.bj_log import BjLog
from ..core.bj_state_machine import BjStateMachine
from ..core.bj_states import ST_STOPPED
from ..core.bj_ticker import BjTicker
from ..sim.sim_link import SimLink

SIMULATED = 'sim'

Transition = TypeVar('Transition', bound=Callable[..., Any])


def logged(transition: Transition) -> Transition:
    """
    Make a lifecycle callback of a node tell why it failed.

    ROS turns an exception raised in a transition into the result ERROR and
    says nothing more: the exception is written to the log of the node first,
    then raised again so that the lifecycle goes on as ROS defines it.
    """

    @functools.wraps(transition)
    def wrapper(node: Any, *arguments: Any) -> Any:
        try:
            return transition(node, *arguments)
        except Exception:
            node.get_logger().error(
                '%s failed:\n%s' % (transition.__name__, traceback.format_exc())
            )
            raise

    return wrapper  # type: ignore[return-value]


class LinkContext:
    """Log, stop latch, ticker and channel manager of one hardware process."""

    SETTLE_PASSES = 2000  # upper bound of the passes run to let a machine stop

    def __init__(self, router_address: str, namespace: str, bridge: Any = None) -> None:
        self.namespace = namespace
        self.log = BjLog(to_stdout=False)
        main = namespace + '/MAIN'
        # The sketch holds the stop latch: this object is the copy of it on Linux.
        self.emergency = BjEmergency(self.log, namespace + '/EMERGENCY', follows_sketch=True)
        self.ticker = BjTicker(emergency=self.emergency)
        self.sim: SimLink | None = None
        if bridge is None and router_address == SIMULATED:
            self.log.write(main, 'BUILD', 'simulated link: no router, no sketch, no base')
            self.sim = SimLink(self.log, name=namespace + '/SIM')
            self.ticker.add(self.sim)
            bridge = self.sim
        elif bridge is None:
            self.log.write(main, 'BUILD', 'client of the router at ' + router_address)
            # Only on a host that has the router: the library is not needed elsewhere.
            from arduino.router_bridge import Bridge  # type: ignore[import-not-found]

            bridge = Bridge(router_address)
        self.manager = BridgeChannelManager(self.log, bridge, name=namespace + '/BRIDGE')
        self.uart = self.manager.topic(namespace + '/UART', 'bj_uart_rx', 'bj_uart_tx')
        self.mcu = self.manager.topic(namespace + '/MCU-LINK', 'bj_mcu_status', 'bj_mcu_cmd')
        self.manager.request_stop()  # the link is taken when a node becomes active
        self.ticker.add(self.manager)
        self._holders = 0

    def add(self, machine: BjStateMachine) -> None:
        """Register a machine created by a node; it stays stopped until start()."""
        machine.request_stop()
        self.ticker.add(machine)

    def remove(self, machine: BjStateMachine) -> None:
        """Forget a machine destroyed by a node."""
        if machine in self.ticker.machines:
            self.ticker.machines.remove(machine)

    def start(self, machine: BjStateMachine) -> None:
        """Take the link for one more node and start its machine."""
        self._holders += 1
        if self._holders == 1:
            self.manager.request_start()
        machine.request_start()

    def stop(self, machine: BjStateMachine) -> None:
        """Stop the machine of a node, then leave the link when no node holds it."""
        machine.request_stop()
        self.settle(machine)
        self._holders = max(0, self._holders - 1)
        if self._holders == 0:
            self.manager.request_stop()
            self.settle(self.manager)

    def settle(self, machine: BjStateMachine) -> bool:
        """
        Run the machines until one of them is stopped; return False when it is not.

        Called from a transition of a managed node, which must end with the
        machine stopped. Nothing waits here: the machines are run pass after
        pass, with the real time, for at most SETTLE_PASSES passes; a machine
        that stops does it in a few of them.
        """
        for _ in range(self.SETTLE_PASSES):
            # The last line of the machine may still be in the hands of the manager.
            flying = machine is not self.manager and self.manager.frame_in_flight()
            if machine.state == ST_STOPPED and not flying:
                return True
            now = time.monotonic()
            for one in self.ticker.machines:
                one.loop_manager(now)
        return machine.state == ST_STOPPED

    def tick(self) -> None:
        """Run every machine that is due. Called by the timer of the process."""
        self.ticker.tick(time.monotonic())

    def close(self) -> None:
        """End of the process: every machine stopped, the link given back, the router left."""
        for machine in list(self.ticker.machines):
            if machine is not self.manager and machine is not self.sim:
                machine.request_stop()
                self.settle(machine)
        self._holders = 0
        self.manager.request_stop()
        self.settle(self.manager)
        self.manager.close()
