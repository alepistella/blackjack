# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
System tests of the supervisor on ROS 2: the real supervisor node with the hardware process.

The supervisor is observed where an operator observes it: on its state topic
and through its three services, while the managed nodes run against the
simulated base. They need ROS 2: they run in the container of the project and
are skipped on a host with no ROS.
"""

from typing import Any

import pytest

rclpy = pytest.importorskip('rclpy')

from rclpy.lifecycle import TransitionCallbackReturn  # noqa: E402, I100
from rclpy.parameter import Parameter  # noqa: E402
from std_msgs.msg import String  # noqa: E402
from std_srvs.srv import Trigger  # noqa: E402
from test_ros_hardware_process import ROS_ARGUMENTS  # noqa: E402, I100
from test_ros_hardware_process import System  # noqa: E402

from blackjack_base.ros.base_driver_node import latched  # noqa: E402
from blackjack_base.ros.supervisor_node import SupervisorNode  # noqa: E402

NAMESPACE = 'bjsuptest'
OK = TransitionCallbackReturn.SUCCESS
ALL_ACTIVE = 'mode RUN; mcu active, base_driver active'


class SupervisedSystem(System):
    """The hardware process, not yet configured, with the supervisor node beside it."""

    def __init__(self, **supervisor_values: Any) -> None:
        super().__init__(namespace=NAMESPACE)
        overrides = [Parameter(name, value=value) for name, value in supervisor_values.items()]
        self.supervisor = SupervisorNode(namespace=NAMESPACE, parameter_overrides=overrides)
        self.executor.add_node(self.supervisor)
        self.seen['supervisor/state'] = []
        self.observer.create_subscription(
            String, 'supervisor/state', self.seen['supervisor/state'].append, latched()
        )

    def told(self) -> str:
        """Return the last text of the state topic of the supervisor."""
        return self.seen['supervisor/state'][-1].data if self.seen['supervisor/state'] else ''

    def all_active(self) -> bool:
        """Return True when the supervisor tells mode RUN with both nodes active."""
        return self.told().startswith(ALL_ACTIVE)

    def asked(self) -> list:
        """Return, in order, what the supervisor said it asked of the nodes."""
        lines = [line.msg for line in self.seen['/rosout'] if line.name.endswith('supervisor')]
        return [line for line in lines if line.startswith('asking ')]

    def trigger(self, service: str) -> Any:
        """Call one of the Trigger services of the supervisor."""
        return self.call(Trigger, 'supervisor/' + service, Trigger.Request())

    def close(self) -> None:
        """End the supervisor, then the process and the nodes."""
        self.executor.remove_node(self.supervisor)
        self.supervisor.destroy_node()
        super().close()


@pytest.fixture(scope='module', autouse=True)
def ros():  # noqa: ANN201
    """Start and stop ROS once for the tests of this file."""
    rclpy.init(args=ROS_ARGUMENTS)
    yield
    rclpy.try_shutdown()


@pytest.fixture
def system():  # noqa: ANN201
    """Give a test the supervised system and end it afterwards."""
    one = SupervisedSystem()
    yield one
    one.close()


@pytest.mark.req('BJ-SRS-LCM-003')
def test_the_supervisor_brings_the_nodes_to_active_in_their_order(
    system: SupervisedSystem,
) -> None:
    """No operator action: mcu is configured and activated before base_driver; the rover drives."""
    assert system.spin(20.0, system.all_active), system.told()
    asked = system.asked()
    assert asked.index('asking mcu to activate') < asked.index('asking base_driver to configure')
    assert system.spin(8.0, lambda: system.process.driver.machine.is_operational())
    system.spin(0.3)
    assert system.drive_until(
        0.3, 0.0, lambda: {'T': 13, 'X': 0.3, 'Z': 0.0} in system.sim.to_base
    )


@pytest.mark.req('BJ-SRS-LCM-004', 'BJ-SRS-LCM-007')
def test_a_node_that_leaves_active_is_brought_back_three_times_then_lockout(
    system: SupervisedSystem,
) -> None:
    """Three recoveries in the window; the fourth leaves LOCKOUT, which an operator releases."""
    assert system.spin(20.0, system.all_active), system.told()
    for recovery in range(3):
        assert system.process.driver.trigger_deactivate() == OK
        assert system.spin(5.0, lambda: 'base_driver inactive' in system.told()), recovery
        assert system.spin(10.0, system.all_active), (recovery, system.told())
    assert system.process.driver.trigger_deactivate() == OK
    assert system.spin(10.0, lambda: system.told().startswith('mode LOCKOUT')), system.told()
    system.spin(3.0)
    assert system.told().startswith('mode LOCKOUT') and 'base_driver inactive' in system.told()
    assert system.trigger('restart_failed').success
    assert system.spin(20.0, system.all_active), system.told()


@pytest.mark.req('BJ-SRS-LCM-012', 'BJ-SRS-LNK-003')
def test_the_link_is_released_kept_free_and_taken_again(system: SupervisedSystem) -> None:
    """release_link: both nodes inactive and left so; take_link: active, and the rover drives."""
    assert system.spin(20.0, system.all_active), system.told()
    assert system.trigger('release_link').success
    released = 'mode RELEASED; mcu inactive, base_driver inactive'
    assert system.spin(15.0, lambda: system.told().startswith(released)), system.told()
    system.sim.to_base.clear()  # diagnostic history is bounded; begin this phase at zero
    before = 0
    system.spin(3.0)
    assert system.told().startswith(released)
    system.drive(0.3, 0.0, 0.6)
    assert not [line for line in system.sim.to_base[before:] if line.get('X')]
    assert system.trigger('take_link').success
    assert system.spin(20.0, system.all_active), system.told()
    assert system.spin(8.0, lambda: system.process.driver.machine.is_operational())
    system.spin(0.3)
    assert system.drive_until(
        0.3, 0.0, lambda: {'T': 13, 'X': 0.3, 'Z': 0.0} in system.sim.to_base[before:]
    )


@pytest.mark.req('BJ-SRS-LCM-012')
def test_started_released_the_supervisor_leaves_the_link_alone() -> None:
    """With start_released the nodes are configured and stay inactive until the link is taken."""
    system = SupervisedSystem(start_released=True)
    try:
        system.spin(6.0)
        assert system.told().startswith('mode RELEASED'), system.told()
        assert 'active' not in system.told().replace('inactive', '')
        assert system.trigger('take_link').success
        assert system.spin(20.0, system.all_active), system.told()
    finally:
        system.close()
