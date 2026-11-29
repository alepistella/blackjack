# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Node `gamepad`: the ROS side of the gamepad machine (BJ-SRS-PAD-001 to 015).

A plain node of the hardware process, not a managed one: a missing gamepad is
not a fault and nothing has to be brought up for it. It declares the
parameters, creates the machine on the ticker of the process, and publishes
its state.

Topic (BJ-ICD-001 chapter 3.2):
    gamepad/state   blackjack_interfaces/msg/GamepadState, at every change and once a second

The machine speaks to the driver and to the LED matrix through the two nodes
of the process, which may not have their machines yet: what is asked then is
dropped, and the gamepad cannot be armed with effect before the driver exists.
"""

from typing import Any

from blackjack_interfaces.msg import GamepadState
from rclpy.node import Node

from .base_driver_node import BaseDriverNode
from .base_driver_node import latched
from .link_context import LinkContext
from .mcu_node import McuNode
from ..machines.board_lamp import BoardLamp
from ..machines.gamepad import Gamepad

PARAMETERS: dict[str, Any] = {
    'device': '/dev/input/js0',
    'arm_button': 11,
    'stop_button': 10,
    'linear_axis': 1,
    'angular_axis': 0,
    'linear_sign': -1.0,
    'angular_sign': -1.0,
    'dead_zone': 0.30,
    'max_linear': 0.50,
    'max_angular': 2.0,
    'silence_timeout': 0.0,
    'idle_timeout': 60.0,
    'refusal_lamp': '',
}
STATE_PERIOD_S = 1.0
CHECK_PERIOD_S = 0.1


class DriverOfTheProcess:
    """The driver machine as the gamepad sees it; nothing happens while it does not exist."""

    def __init__(self, node: BaseDriverNode) -> None:
        self.node = node

    def offer_command(self, linear: float, angular: float, now: float, source: str = '') -> None:
        """Offer a command to the driver machine."""
        if self.node.machine is not None:
            self.node.machine.offer_command(linear, angular, now, source=source)

    def hold_authority(self, holder: str, now: float) -> None:
        """Give the authority over the commands to a holder."""
        if self.node.machine is not None:
            self.node.machine.hold_authority(holder, now)

    def release_authority(self, holder: str) -> None:
        """Take the authority back from a holder."""
        if self.node.machine is not None:
            self.node.machine.release_authority(holder)


class MatrixOfTheProcess:
    """The LED matrix as the gamepad sees it; nothing happens while its machine does not exist."""

    def __init__(self, node: McuNode) -> None:
        self.node = node

    def request_animation(self, name: str) -> bool:
        """Ask for an animation of the matrix."""
        return self.node.machine is not None and self.node.machine.request_animation(name)

    def request_brightness(self, level: int) -> bool:
        """Ask for a brightness of the matrix."""
        return self.node.machine is not None and self.node.machine.request_brightness(level)


class GamepadNode(Node):
    """Node of the gamepad machine."""

    def __init__(
        self, context: LinkContext, driver: BaseDriverNode, mcu: McuNode, **arguments: Any
    ) -> None:
        super().__init__('gamepad', **arguments)
        for name, default in PARAMETERS.items():
            self.declare_parameter(name, default)
        v = {name: self.get_parameter(name).value for name in PARAMETERS}
        self.machine: Gamepad | None = None
        # The lamp of the refusals is a machine of its own, run by the same ticker.
        self.lamp = BoardLamp(context.log, context.namespace + '/LAMP', str(v['refusal_lamp']))
        try:
            self.machine = Gamepad(
                context.log,
                context.namespace + '/GAMEPAD',
                DriverOfTheProcess(driver),
                MatrixOfTheProcess(mcu),
                device=str(v['device']),
                arm_button=int(v['arm_button']),
                stop_button=int(v['stop_button']),
                linear_axis=int(v['linear_axis']),
                angular_axis=int(v['angular_axis']),
                linear_sign=float(v['linear_sign']),
                angular_sign=float(v['angular_sign']),
                dead_zone=float(v['dead_zone']),
                max_linear=float(v['max_linear']),
                max_angular=float(v['max_angular']),
                silence_timeout_s=float(v['silence_timeout']),
                idle_timeout_s=float(v['idle_timeout']),
                lamp=self.lamp,
            )
        except ValueError as exc:
            self.get_logger().error('gamepad not started, configuration refused: %s' % (exc,))
            return
        context.ticker.add(self.lamp)
        context.ticker.add(self.machine)
        self._publisher = self.create_publisher(GamepadState, 'gamepad/state', latched())
        self._told: tuple[bool, bool] | None = None
        self._told_at = 0.0
        self.create_timer(CHECK_PERIOD_S, self._publish_state)

    def _publish_state(self) -> None:
        """Publish the state at every change and at least once a second."""
        if self.machine is None:
            return
        state = (self.machine.present, self.machine.armed)
        now = self.get_clock().now()
        seconds = now.nanoseconds * 1.0e-9
        if state == self._told and seconds - self._told_at < STATE_PERIOD_S:
            return
        self._told = state
        self._told_at = seconds
        message = GamepadState()
        message.stamp = now.to_msg()
        message.present, message.armed = state
        self._publisher.publish(message)
