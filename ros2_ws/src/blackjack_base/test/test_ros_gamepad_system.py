# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
System tests of the gamepad on ROS 2: the whole hardware process, the simulated base.

The joystick device is a FIFO written by the test with the events of the
joystick interface of Linux; the lamp of the refusals is a plain file. Every
feature of the gamepad listed in the reference manual is driven from its
device and observed where a user of the robot observes it: on the topics, in
the log, and in what reaches the base. They need ROS 2: they run in the
container of the project and are skipped on a host with no ROS.
"""

import os
import struct
import sys
from typing import Any

import pytest

rclpy = pytest.importorskip('rclpy')

from blackjack_interfaces.msg import GamepadState  # noqa: E402, I100
from std_srvs.srv import Trigger  # noqa: E402

from test_ros_hardware_process import System  # noqa: E402, I100

from blackjack_base.ros.base_driver_node import latched  # noqa: E402

BUTTON, AXIS, INITIAL = 0x01, 0x02, 0x80
START, SELECT = 11, 10
# Not run on Windows: the node gets the gamepad as a named pipe, a Linux device.
pytestmark = pytest.mark.skipif(sys.platform == 'win32', reason='needs a Linux device')

NAMESPACE = 'bjpadtest'


class PadSystem(System):
    """The system with the node of the gamepad, a FIFO as its device and a file as its lamp."""

    def __init__(self, folder: str, plugged: bool = True, **overrides: Any) -> None:
        self.device = os.path.join(folder, 'js0')
        self.lamp = os.path.join(folder, 'brightness')
        with open(self.lamp, 'w') as handle:
            handle.write('0')
        self.writer: int | None = None
        if plugged:
            self.plug()
        values = {'device': self.device, 'refusal_lamp': self.lamp}
        values.update(overrides)
        super().__init__(namespace=NAMESPACE, **values)
        self.executor.add_node(self.process.gamepad)
        self.seen['gamepad/state'] = []
        self.observer.create_subscription(
            GamepadState, 'gamepad/state', self.seen['gamepad/state'].append, latched()
        )

    def plug(self) -> None:
        """Make the device appear, with the initial state a real device reports."""
        os.mkfifo(self.device)
        self.writer = os.open(self.device, os.O_RDWR | os.O_NONBLOCK)
        for axis in range(2):
            self.event(AXIS | INITIAL, axis, 0)
        self.event(BUTTON | INITIAL, START, 0)

    def pull(self) -> None:
        """Make the device disappear: the reader sees its end."""
        assert self.writer is not None
        os.close(self.writer)
        self.writer = None
        os.unlink(self.device)

    def event(self, kind: int, number: int, value: int) -> None:
        """Write one event of the joystick interface of Linux."""
        assert self.writer is not None
        os.write(self.writer, struct.pack('<IhBB', 0, value, kind, number))

    def press(self, button: int) -> None:
        """Press and release a button."""
        self.event(BUTTON, button, 1)
        self.event(BUTTON, button, 0)

    def stick(self, forward: float, left: float) -> None:
        """Put the left stick: raw values are negative forward and negative to the left."""
        self.event(AXIS, 1, round(-forward * 32767))
        self.event(AXIS, 0, round(-left * 32767))

    def pad(self) -> Any:
        """Return the last state of the gamepad seen on its topic."""
        return self.last('gamepad/state')

    def armed(self) -> bool:
        """Return True when the topic says the gamepad is armed."""
        return bool(self.seen['gamepad/state']) and self.pad().armed

    def said(self, text: str) -> bool:
        """Return True when a line of the log topic holds the text."""
        return any(text in line.message for line in self.seen['log'])

    def velocity_lines(self) -> list:
        """Return the velocity lines that reached the base and are not zero."""
        return [
            line for line in self.sim.to_base if line.get('T') == 13 and (line['X'] or line['Z'])
        ]

    def lamp_lit(self) -> bool:
        """Return True when the file of the lamp says on."""
        with open(self.lamp) as handle:
            return handle.read().strip() == '255'

    def close(self) -> None:
        """End the process, the nodes and the device."""
        self.executor.remove_node(self.process.gamepad)
        super().close()
        self.process.gamepad.destroy_node()
        if self.writer is not None:
            self.pull()


@pytest.fixture(scope='module', autouse=True)
def ros():  # noqa: ANN201
    """Start and stop ROS once for the tests of this file."""
    rclpy.init()
    yield
    rclpy.try_shutdown()


@pytest.fixture
def system(tmp_path):  # noqa: ANN001, ANN201
    """Give a test the active system with the gamepad plugged, and end it afterwards."""
    one = PadSystem(str(tmp_path))
    one.activate()
    assert one.spin(3.0, lambda: bool(one.seen['gamepad/state']) and one.pad().present)
    yield one
    one.close()


@pytest.mark.req('BJ-SRS-PAD-015', 'BJ-SRS-PAD-003', 'BJ-SRS-PAD-012', 'BJ-SRS-PAD-013')
def test_the_state_is_published_and_the_machines_are_shown(system: PadSystem) -> None:
    """Present and disarmed at the start, told at least once a second, machines listed."""
    assert system.pad().present and not system.pad().armed
    before = len(system.seen['gamepad/state'])
    system.spin(2.5)
    assert len(system.seen['gamepad/state']) - before >= 2
    names = {one.name for one in system.last('machine_states').machines}
    assert NAMESPACE + '/GAMEPAD' in names and NAMESPACE + '/LAMP' in names
    system.stick(1.0, 0.0)
    system.spin(0.5)
    assert not system.velocity_lines()  # disarmed: the stick does nothing


@pytest.mark.req('BJ-SRS-PAD-004', 'BJ-SRS-PAD-005', 'BJ-SRS-PAD-006', 'BJ-SRS-DRV-001')
def test_start_arms_and_the_stick_moves_the_base(system: PadSystem) -> None:
    """Armed from the device: the command reaches the base and the odometry follows."""
    system.press(START)
    assert system.spin(2.0, system.armed)
    start = system.sim.x
    system.stick(1.0, 0.0)
    system.spin(1.5)
    assert {'T': 13, 'X': 0.5, 'Z': 0.0} in system.sim.to_base
    assert system.sim.x > start + 0.3
    assert system.last('odometry/wheel').twist.twist.linear.x == pytest.approx(0.5, abs=0.1)
    system.stick(0.2, 0.2)  # inside the dead zone
    system.spin(0.6)
    assert system.sim.to_base[-1] in ({'T': 13, 'X': 0.0, 'Z': 0.0}, {'T': 126})
    system.press(START)
    assert system.spin(2.0, lambda: not system.armed())
    assert system.said('disarmed: arm button')


@pytest.mark.req('BJ-SRS-DRV-014', 'BJ-SRS-PAD-007')
def test_while_armed_the_topic_is_refused_and_after_disarming_it_is_taken(
    system: PadSystem,
) -> None:
    """One commander at a time: cmd_vel is refused while the gamepad holds the driver."""
    system.press(START)
    assert system.spin(2.0, system.armed)
    system.drive(0.3, 0.0, 1.0)
    assert not system.velocity_lines()
    assert system.said('another commander holds the authority')
    system.press(START)
    assert system.spin(2.0, lambda: not system.armed())
    system.drive(0.3, 0.0, 1.0)
    assert {'T': 13, 'X': 0.3, 'Z': 0.0} in system.sim.to_base


@pytest.mark.req('BJ-SRS-PAD-009', 'BJ-SRS-PAD-017', 'BJ-SRS-SAF-002')
def test_select_sets_the_stop_latch_and_start_releases_it_and_arms(system: PadSystem) -> None:
    """The stop button stops the base through the sketch; the arm button brings it back."""
    system.press(START)
    assert system.spin(2.0, system.armed)
    system.stick(1.0, 0.0)
    system.spin(0.5)
    system.press(SELECT)
    assert system.spin(2.0, lambda: system.last('emergency').data is True and system.sim.latch)
    assert system.spin(2.0, lambda: not system.armed())
    held_at = system.sim.x
    system.spin(0.6)
    assert system.sim.x == pytest.approx(held_at, abs=0.001)
    system.stick(0.0, 0.0)
    system.spin(0.2)
    system.press(START)
    assert system.spin(3.0, lambda: system.last('emergency').data is False)
    assert system.spin(4.0, system.armed)
    assert system.spin(8.0, lambda: system.process.driver.machine.is_operational())
    system.stick(1.0, 0.0)
    system.spin(1.0)
    assert system.sim.x > held_at + 0.1


@pytest.mark.req('BJ-SRS-PAD-016', 'BJ-SRS-PAD-017', 'BJ-SRS-PAD-004')
def test_a_refused_arming_is_logged_and_flashes_the_lamp(system: PadSystem) -> None:
    """Stick pushed at the press, also during the stop latch: refused, lamp seen lit."""
    system.stick(0.9, 0.0)
    system.press(START)
    assert system.spin(1.0, system.lamp_lit)
    assert system.said('arming refused: left stick not at rest') and not system.armed()
    response = system.call(Trigger, 'emergency/request', Trigger.Request())
    assert response.success and system.spin(2.0, lambda: system.last('emergency').data is True)
    system.spin(5.5)  # the flashes of the first refusal are over
    assert not system.lamp_lit()
    system.press(START)
    assert system.spin(1.0, system.lamp_lit)
    system.spin(1.0)
    assert system.last('emergency').data is True and not system.armed()


@pytest.mark.req('BJ-SRS-PAD-010', 'BJ-SRS-PAD-002', 'BJ-SRS-PAD-008')
def test_a_device_that_disappears_disarms_and_is_found_again(system: PadSystem) -> None:
    """Pulled while driving: zero speed, not present; plugged again: present, disarmed."""
    system.press(START)
    assert system.spin(2.0, system.armed)
    system.stick(1.0, 0.0)
    system.spin(0.5)
    system.pull()
    assert system.spin(2.0, lambda: not system.pad().present and not system.pad().armed)
    system.spin(0.5)
    assert system.sim.to_base[-1] in ({'T': 13, 'X': 0.0, 'Z': 0.0}, {'T': 126})
    system.plug()
    assert system.spin(4.0, lambda: system.pad().present)
    assert not system.pad().armed


@pytest.mark.req('BJ-SRS-PAD-018')
def test_an_armed_gamepad_left_alone_is_disarmed(tmp_path) -> None:  # noqa: ANN001
    """With the time set to 1.5 s by its parameter: disarmed, and the cause is in the log."""
    system = PadSystem(str(tmp_path), idle_timeout=1.5)
    try:
        system.activate()
        system.spin(1.0)
        system.press(START)
        assert system.spin(2.0, system.armed)
        assert system.spin(3.0, lambda: not system.armed())
        assert system.said('disarmed: no command from the stick for')
    finally:
        system.close()


@pytest.mark.req('BJ-SRS-PAD-002', 'BJ-SRS-PAD-015')
def test_the_system_starts_without_the_gamepad_and_takes_it_later(  # noqa: ANN001
    tmp_path,
) -> None:
    """No device at the start is no error: not present is told; plugged later, it is found."""
    system = PadSystem(str(tmp_path), plugged=False)
    try:
        system.activate()
        assert system.spin(3.0, lambda: bool(system.seen['gamepad/state']))
        assert not system.pad().present and not system.pad().armed
        system.drive(0.3, 0.0, 0.8)  # the robot works without it
        assert {'T': 13, 'X': 0.3, 'Z': 0.0} in system.sim.to_base
        system.plug()
        assert system.spin(4.0, lambda: system.pad().present)
    finally:
        system.close()


@pytest.mark.req('BJ-SRS-PAD-014', 'BJ-SRS-DRV-003')
def test_the_largest_speeds_are_parameters_inside_the_hard_limits(  # noqa: ANN001
    tmp_path,
) -> None:
    """A spin at full stick asks what the parameter says; above the hard limit: no gamepad."""
    system = PadSystem(str(tmp_path), max_angular=5.8, max_angular_speed=5.8)
    try:
        system.activate()
        system.spin(1.0)
        system.press(START)
        assert system.spin(2.0, system.armed)
        system.stick(0.0, 1.0)
        system.spin(1.0)
        spins = [line['Z'] for line in system.velocity_lines()]
        assert spins and max(spins) == pytest.approx(5.8, abs=0.01)
    finally:
        system.close()
    os.mkdir(os.path.join(str(tmp_path), 'second'))
    refused = PadSystem(os.path.join(str(tmp_path), 'second'), max_angular=9.0)
    try:
        assert refused.process.gamepad.machine is None
        refused.activate()
        refused.drive(0.3, 0.0, 0.8)
        assert {'T': 13, 'X': 0.3, 'Z': 0.0} in refused.sim.to_base
    finally:
        refused.close()
