# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Managed node `mcu`: the microcontroller of the VENTUNO Q on ROS 2.

The node is the ROS face of one machine, VentunoQMcu: status of the sketch,
stop latch, LED matrix. Interfaces: BJ-ICD-001 chapter 3.

The topic `emergency` and the two services of the stop latch are plain, not
managed: they exist from the creation of the node, because the latch must be
told, and may be asked, in every lifecycle state. While the node is not
active the status of the sketch is not read, so the copy of the latch is set
(BJ-SRS-SAF-015) and `emergency` is true.

Lifecycle: as node `base_driver`.
"""

from typing import Any

from blackjack_interfaces.msg import MachineState
from blackjack_interfaces.msg import McuStatus
from blackjack_interfaces.srv import SetMatrixAnimation
from blackjack_interfaces.srv import SetMatrixBrightness
from rclpy.lifecycle import LifecycleNode
from rclpy.lifecycle import LifecycleState
from rclpy.lifecycle import TransitionCallbackReturn
from std_msgs.msg import Bool
from std_srvs.srv import Trigger

from .base_driver_node import latched
from .link_context import LinkContext
from .link_context import logged
from ..machines.ventuno_q_mcu import ANIMATIONS
from ..machines.ventuno_q_mcu import VentunoQMcu

SKETCH_MACHINES = (
    ('uart', 'SKETCH-UART'),
    ('matrix', 'SKETCH-MATRIX'),
    ('bridge', 'SKETCH-BRIDGE'),
)


class McuNode(LifecycleNode):
    """Managed node of the machine of the microcontroller."""

    def __init__(self, context: LinkContext, **arguments: Any) -> None:
        super().__init__('mcu', **arguments)
        self.link = context
        self.machine: VentunoQMcu | None = None
        self._entities: list[tuple[str, Any]] = []
        self._status_publisher: Any = None
        self._latch_told: bool | None = None
        self.declare_parameter('start_animation', 'scan')
        self._latch_publisher = self.create_publisher(Bool, 'emergency', latched())
        self.create_service(Trigger, 'emergency/request', self._on_latch_request)
        self.create_service(Trigger, 'emergency/release', self._on_latch_release)
        self.create_timer(0.05, self._tell_latch)

    # ---- lifecycle ---------------------------------------------------------------
    @logged
    def on_configure(self, state: LifecycleState) -> TransitionCallbackReturn:
        """Create the machine and the entities; the link is not taken."""
        self.machine = VentunoQMcu(
            self.link.log,
            self.link.mcu,
            name=self.link.namespace + '/MCU',
            start_animation=str(self.get_parameter('start_animation').value),
        )
        self.link.add(self.machine)
        self._status_publisher = self.create_lifecycle_publisher(McuStatus, 'mcu/status', 10)
        self._entities = [
            ('publisher', self._status_publisher),
            ('timer', self.create_timer(1.0, self._publish_status)),
            (
                'service',
                self.create_service(SetMatrixAnimation, '~/set_animation', self._on_animation),
            ),
            (
                'service',
                self.create_service(SetMatrixBrightness, '~/set_brightness', self._on_brightness),
            ),
        ]
        return TransitionCallbackReturn.SUCCESS

    @logged
    def on_activate(self, state: LifecycleState) -> TransitionCallbackReturn:
        """Take the link and start the machine from INIT."""
        if self.machine is None:
            return TransitionCallbackReturn.FAILURE
        self.link.start(self.machine)
        return super().on_activate(state)

    @logged
    def on_deactivate(self, state: LifecycleState) -> TransitionCallbackReturn:
        """Stop the machine and leave the link; the latch is unknown from now on."""
        self._stop_machine()
        return super().on_deactivate(state)

    @logged
    def on_cleanup(self, state: LifecycleState) -> TransitionCallbackReturn:
        """Destroy the machine and the entities."""
        self._destroy()
        return TransitionCallbackReturn.SUCCESS

    @logged
    def on_shutdown(self, state: LifecycleState) -> TransitionCallbackReturn:
        """Stop and destroy, from whatever state the node is in."""
        self._stop_machine()
        self._destroy()
        return TransitionCallbackReturn.SUCCESS

    @logged
    def on_error(self, state: LifecycleState) -> TransitionCallbackReturn:
        """Stop and destroy after a failed transition; the node becomes unconfigured."""
        self._stop_machine()
        self._destroy()
        return TransitionCallbackReturn.SUCCESS

    def _stop_machine(self) -> None:
        """Stop the machine when it runs; the copy of the latch becomes unknown, so set."""
        if self.machine is not None and self.machine in self.link.ticker.machines:
            if not self.machine.stopped():
                self.link.stop(self.machine)
        self.link.emergency.sketch_reports(None)

    def _destroy(self) -> None:
        """Destroy the machine and every entity created at configuration."""
        if self.machine is not None:
            self.link.remove(self.machine)
            self.machine = None
        for kind, entity in self._entities:
            getattr(self, 'destroy_' + kind)(entity)
        self._entities = []
        self._status_publisher = None

    # ---- stop latch ----------------------------------------------------------------
    def _tell_latch(self) -> None:
        """Publish the copy of the stop latch when it changes (BJ-SRS-SAF-002)."""
        active = self.link.emergency.active
        if active != self._latch_told:
            self._latch_told = active
            self._latch_publisher.publish(Bool(data=active))

    def _on_latch_request(self, request: Trigger.Request, response: Trigger.Response) -> Any:
        """Set the stop latch: held here at once, ordered to the sketch."""
        self.link.emergency.request(self.get_fully_qualified_name(), 'service emergency/request')
        response.success = True
        response.message = 'stop latch set' + self._order_note()
        return response

    def _on_latch_release(self, request: Trigger.Request, response: Trigger.Response) -> Any:
        """Ask the sketch to release the stop latch; the copy follows its status."""
        self.link.emergency.release(self.get_fully_qualified_name())
        response.success = True
        response.message = 'release asked to the sketch' + self._order_note()
        return response

    def _order_note(self) -> str:
        """Return a note for the caller when the order cannot reach the sketch now."""
        running = self.machine is not None and self.machine.is_operational()
        return '' if running else '; the node is not active: the order waits for the sketch'

    # ---- LED matrix ------------------------------------------------------------------
    def _on_animation(
        self, request: SetMatrixAnimation.Request, response: SetMatrixAnimation.Response
    ) -> Any:
        """Select the animation of the LED matrix."""
        accepted = self.machine is not None and self.machine.request_animation(request.name)
        response.success = bool(accepted)
        response.message = (
            'animation ' + request.name if accepted else 'refused: one of ' + ', '.join(ANIMATIONS)
        )
        return response

    def _on_brightness(
        self, request: SetMatrixBrightness.Request, response: SetMatrixBrightness.Response
    ) -> Any:
        """Set the brightness of the LED matrix."""
        accepted = self.machine is not None and self.machine.request_brightness(request.level)
        response.success = bool(accepted)
        response.message = 'brightness %d' % request.level if accepted else 'refused: 0 to 7'
        return response

    # ---- status ----------------------------------------------------------------------
    def _publish_status(self) -> None:
        """Publish, once a second, the last status of the sketch (BJ-SRS-DIA-005)."""
        if self.machine is None or not self.machine.status or self._status_publisher is None:
            return
        status = self.machine.status
        message = McuStatus()
        message.stamp = self.get_clock().now().to_msg()
        message.firmware_version = str(status.get('fw', ''))
        message.uptime_s = int(status.get('up', 0))
        message.animation = str(status.get('anim', ''))
        message.brightness = int(status.get('bright', 0))
        message.emergency = bool(status.get('em', 1))
        message.watchdog_tripped = bool(status.get('wd', 1))
        message.watchdog_trips = int(status.get('wdtrips', 0))
        message.lines_not_relayed = int(status.get('notrel', 0))
        message.uart_rx_lines = int(status.get('rx', 0))
        message.uart_rx_bytes = int(status.get('rxb', 0))
        message.uart_rx_dropped = int(status.get('rxdrop', 0))
        message.uart_tx_lines = int(status.get('tx', 0))
        message.uart_tx_dropped = int(status.get('txdrop', 0))
        for key, name in SKETCH_MACHINES:
            if key in status:
                machine = MachineState()
                machine.name = self.link.namespace + '/' + name
                machine.state = int(status[key])
                message.machines.append(machine)
        self._status_publisher.publish(message)
