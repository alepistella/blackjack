# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Health check of the container: is the system operational (BJ-SRS-DEP-007).

Run by the container engine at its interval. It listens to `machine_states`,
which is latched, for at most three seconds, and ends with status 0 when the
driver machine and the machine of the microcontroller are in an active state,
or when the link is not wanted or not free on purpose (released by the
supervisor, or owned by the console and waited for); 1 otherwise. The wait is
the spin of ROS with a time limit, as BJ-SRS-QLT-002 allows for a call to an
external library.
"""

import sys

from blackjack_interfaces.msg import MachineStates
import rclpy
from std_msgs.msg import String

from .base_driver_node import latched

NEEDED = ('UGV02', 'MCU')
LIMIT_S = 3.0


def main(arguments: list[str] | None = None) -> None:
    """Exit with 0 when the needed machines are active."""
    rclpy.init(args=arguments)
    node = rclpy.create_node('health_check')
    seen: dict[str, str] = {}
    waiting: list[bool] = []

    def take(message: MachineStates) -> None:
        for machine in message.machines:
            seen[machine.name.rsplit('/', 1)[-1]] = machine.lifecycle
            if machine.name.endswith('/BRIDGE'):
                waiting.append(machine.state_name == 'WAIT_FOR_LINK')

    released: list[bool] = []
    node.create_subscription(MachineStates, 'machine_states', take, latched())
    node.create_subscription(
        String,
        'supervisor/state',
        lambda message: released.append(message.data.startswith('mode RELEASED')),
        latched(),
    )
    end = node.get_clock().now().nanoseconds + int(LIMIT_S * 1e9)
    healthy = False
    while node.get_clock().now().nanoseconds < end and not healthy:
        rclpy.spin_once(node, timeout_sec=0.1)
        healthy = all(seen.get(name) == 'active' for name in NEEDED) or (
            bool(released) and released[-1]
        )
        # Another process owns the link and this system waits for it: in order.
        healthy = healthy or (bool(waiting) and waiting[-1])
    print('healthy' if healthy else 'not operational: %r' % (seen,))
    rclpy.try_shutdown()
    sys.exit(0 if healthy else 1)


if __name__ == '__main__':
    main()
