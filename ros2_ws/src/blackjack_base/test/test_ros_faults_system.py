# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
System tests of the faults on ROS 2: what the robot does when a part of it goes silent.

The simulated base and the simulated sketch are made silent, or the battery
low, while the whole hardware process runs; the effects are read on the
topics, in the log and in what reaches the base. They need ROS 2: they run in
the container of the project and are skipped on a host with no ROS.
"""

import pytest

rclpy = pytest.importorskip('rclpy')

from std_srvs.srv import Trigger  # noqa: E402, I100
from test_ros_hardware_process import ROS_ARGUMENTS  # noqa: E402, I100
from test_ros_hardware_process import System  # noqa: E402

STANDARD_GRAVITY = 9.80665


def moving_lines(system: System, since: int) -> list:
    """Return the velocity lines sent to the base after an index that are not zero."""
    lines = [line for line in system.sim.to_base[since:] if line.get('T') == 13]
    return [line for line in lines if line['X'] or line['Z']]


def link(system: System, field: str) -> bool:
    """Return a flag of the last link status, False while none has been seen."""
    return bool(system.seen['link/status']) and bool(getattr(system.last('link/status'), field))


def said(system: System, text: str) -> bool:
    """Return True when a line of the log topic holds the text."""
    return any(text in line.message for line in system.seen['log'])


@pytest.fixture(scope='module', autouse=True)
def ros():  # noqa: ANN201
    """Start and stop ROS once for the tests of this file."""
    rclpy.init(args=ROS_ARGUMENTS)
    yield
    rclpy.try_shutdown()


@pytest.fixture
def system():  # noqa: ANN201
    """Give a test the active system and end it afterwards."""
    one = System(namespace='bjfaulttest')
    one.activate()
    yield one
    one.close()


@pytest.mark.req('BJ-SRS-LNK-006', 'BJ-SRS-DRV-009', 'BJ-SRS-LNK-007')
def test_a_silent_base_is_a_lost_link_and_its_return_is_taken(system: System) -> None:
    """No feedback for 1 s: link lost, no motion sent; feedback back: operation again."""
    assert system.drive_until(0.3, 0.0, lambda: bool(moving_lines(system, 0)))
    system.sim.feedback_on = False
    assert system.spin(3.0, lambda: link(system, 'link_lost'))
    system.sim.to_base.clear()  # start a fresh observation window, not a bounded-ring index
    since = 0
    refused = system.process.driver.machine.commands_refused
    system.drive(0.3, 0.0, 1.0)
    assert system.spin(1.0, lambda: system.process.driver.machine.commands_refused > refused)
    assert not moving_lines(system, since)
    system.sim.feedback_on = True
    assert system.spin(10.0, lambda: not link(system, 'link_lost'))
    assert system.spin(8.0, lambda: system.process.driver.machine.is_operational())
    system.spin(0.3)
    system.sim.to_base.clear()  # start a fresh observation window, not a bounded-ring index
    since = 0
    assert system.drive_until(0.3, 0.0, lambda: bool(moving_lines(system, since)))


@pytest.mark.req('BJ-SRS-LNK-007')
def test_a_base_that_stays_silent_ends_in_failure_and_the_machine_starts_again(
    system: System,
) -> None:
    """Three attempts 2 s apart, FAILURE, restart from INIT by itself; then the base answers."""
    system.sim.feedback_on = False
    assert system.spin(25.0, lambda: said(system, 'FAILURE'))
    assert system.spin(15.0, lambda: said(system, 'RESTART_AFTER_FAILURE'))
    system.sim.feedback_on = True
    assert system.spin(20.0, lambda: system.process.driver.machine.is_operational())
    system.spin(0.3)
    system.sim.to_base.clear()  # start a fresh observation window, not a bounded-ring index
    since = 0
    assert system.drive_until(0.3, 0.0, lambda: bool(moving_lines(system, since)))


@pytest.mark.req('BJ-SRS-SAF-015', 'BJ-SRS-DRV-009')
def test_a_silent_sketch_is_taken_as_a_set_stop_latch(system: System) -> None:
    """Status of the sketch older than 1 s: the latch is told as set and nothing moves."""
    assert system.spin(3.0, lambda: system.last('emergency').data is False)
    system.sim.sketch_on = False
    assert system.spin(4.0, lambda: system.last('emergency').data is True)
    system.sim.to_base.clear()  # start a fresh observation window, not a bounded-ring index
    since = 0
    refused = system.process.driver.machine.commands_refused
    system.drive(0.3, 0.0, 1.0)
    assert system.spin(1.0, lambda: system.process.driver.machine.commands_refused > refused)
    assert not moving_lines(system, since)
    system.sim.sketch_on = True
    assert system.spin(6.0, lambda: system.last('emergency').data is False)
    assert system.spin(10.0, lambda: system.process.driver.machine.is_operational())
    system.spin(0.3)
    system.sim.to_base.clear()  # start a fresh observation window, not a bounded-ring index
    since = 0
    assert system.drive_until(0.3, 0.0, lambda: bool(moving_lines(system, since)))


@pytest.mark.req('BJ-SRS-DIA-006', 'BJ-SRS-DRV-009')
def test_a_low_battery_locks_the_motion(system: System) -> None:
    """Below the error threshold for 5 s: lock, no motion; above the warning one for 5 s: free."""
    system.sim.battery_volts = 9.5
    assert system.spin(8.0, lambda: link(system, 'battery_lock'))
    assert system.last('battery_state').voltage == pytest.approx(9.5, abs=0.1)
    system.sim.to_base.clear()  # start a fresh observation window, not a bounded-ring index
    since = 0
    refused = system.process.driver.machine.commands_refused
    system.drive(0.3, 0.0, 1.0)
    assert system.spin(1.0, lambda: system.process.driver.machine.commands_refused > refused)
    assert not moving_lines(system, since)
    system.sim.battery_volts = 12.2
    assert system.spin(10.0, lambda: not link(system, 'battery_lock'))
    assert system.spin(10.0, lambda: system.process.driver.machine.is_operational())
    system.spin(0.3)
    system.sim.to_base.clear()  # start a fresh observation window, not a bounded-ring index
    since = 0
    assert system.drive_until(0.3, 0.0, lambda: bool(moving_lines(system, since)))


@pytest.mark.req('BJ-SRS-ODO-018', 'BJ-SRS-ODO-020', 'BJ-SRS-ODO-021')
def test_at_rest_the_inertial_unit_is_referred_to_level_and_its_rate_is_zero(
    system: System,
) -> None:
    """After the windows at rest: no rate, gravity on z only; the service takes a new reference."""
    system.spin(6.0)
    reading = system.last('imu/data_raw')
    assert reading.angular_velocity.z == 0.0
    assert abs(reading.linear_acceleration.x) < 0.05
    assert abs(reading.linear_acceleration.y) < 0.05
    assert reading.linear_acceleration.z == pytest.approx(STANDARD_GRAVITY, abs=0.05)
    response = system.call(Trigger, 'base_driver/set_level', Trigger.Request())
    assert response.success
    system.spin(4.0)
    again = system.last('imu/data_raw')
    assert again.linear_acceleration.z == pytest.approx(STANDARD_GRAVITY, abs=0.05)
