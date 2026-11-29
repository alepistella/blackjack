# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the composition of the hardware process, with the simulated link."""

import pathlib
import re
import time

import pytest

from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.core.bj_states import ST_STOPPED
from blackjack_base.machines.ugv02_driver_board import Ugv02DriverBoard
from blackjack_base.machines.ventuno_q_mcu import VentunoQMcu
from blackjack_base.ros.link_context import LinkContext

PACKAGE = pathlib.Path(__file__).resolve().parents[1] / 'blackjack_base'


class Process:
    """The context with the two machines that the two managed nodes create."""

    def __init__(self) -> None:
        self.context = LinkContext('sim', 'bj')
        self.mcu = VentunoQMcu(self.context.log, self.context.mcu, name='bj/MCU')
        self.driver = Ugv02DriverBoard(
            self.context.log, self.context.uart, name='bj/UGV02', alive_topic=self.context.mcu
        )
        self.context.add(self.mcu)
        self.context.add(self.driver)

    def run(self, seconds: float, until=lambda: False) -> bool:  # noqa: ANN001
        """Run the machines in real time for some seconds, or until a condition holds."""
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            self.context.tick()
        return until()

    def lines(self, kind: int) -> list[dict]:
        """Return the lines of one type that reached the simulated base."""
        assert self.context.sim is not None
        return [line for line in self.context.sim.to_base if line['T'] == kind]


@pytest.mark.req('BJ-SRS-LCM-002', 'BJ-SRS-LCM-009', 'BJ-SRS-DEP-005')
def test_created_machines_do_nothing_until_their_node_is_active() -> None:
    """Nothing is asked to the router before a start; then the whole chain comes up."""
    process = Process()
    sim = process.context.sim
    assert sim is not None
    process.run(0.3)
    assert sim.methods == {} and sim.to_base == []
    assert process.driver.state == ST_STOPPED and process.mcu.state == ST_STOPPED
    process.context.start(process.mcu)
    process.context.start(process.driver)
    assert process.run(
        5.0, lambda: process.driver.state == ST_IDLE and process.mcu.state == ST_IDLE
    )
    assert sorted(sim.methods) == ['bj_mcu_status', 'bj_uart_rx']
    assert not process.context.emergency.active
    assert not sim.tripped  # the alive message of the driver reached the sketch
    process.context.close()


@pytest.mark.req('BJ-SRS-DRV-007', 'BJ-SRS-ODO-003', 'BJ-SRS-SAF-003')
def test_a_command_moves_the_simulated_base_and_the_latch_stops_it() -> None:
    """Velocity command to odometry, through sketch and base; then the stop latch."""
    process = Process()
    sim = process.context.sim
    assert sim is not None
    process.context.start(process.mcu)
    process.context.start(process.driver)
    assert process.run(5.0, lambda: process.driver.state == ST_IDLE)
    process.driver.odometry.reset()
    # 0.3 m at 0.3 m/s: not in less than the time the speed allows, and within
    # a limit that leaves room to a slow computer (the clock of Windows moves
    # in steps of 16 ms, and the run there took twice the time of Linux).
    start = time.monotonic()
    while time.monotonic() - start < 4.0 and process.driver.odometry.distance < 0.3:
        process.driver.offer_command(0.3, 0.0, time.monotonic())
        process.context.tick()
    assert process.driver.odometry.distance >= 0.3
    assert time.monotonic() - start >= 0.95
    assert sim.x == pytest.approx(process.driver.odometry.x, abs=0.03)
    stops = len(process.lines(0))
    process.context.emergency.request('test', 'asked')
    assert process.run(1.0, lambda: sim.latch and len(process.lines(0)) > stops)
    travelled = sim.x
    process.run(0.3)
    assert sim.x == travelled, (process.driver.state, sim.to_base[-6:])
    process.context.close()


@pytest.mark.req('BJ-SRS-LCM-010', 'BJ-SRS-DRV-010', 'BJ-SRS-LNK-003')
def test_a_stop_of_the_nodes_ends_with_zero_speed_and_a_free_link() -> None:
    """The driver first, the link after the last node; nothing is left provided."""
    process = Process()
    sim = process.context.sim
    assert sim is not None
    process.context.start(process.mcu)
    process.context.start(process.driver)
    assert process.run(5.0, lambda: process.driver.state == ST_IDLE)
    process.driver.offer_command(0.3, 0.0, time.monotonic())
    process.run(0.3)
    process.context.stop(process.driver)
    assert process.driver.state == ST_STOPPED
    assert sim.to_base[-1] == {'T': 13, 'X': 0.0, 'Z': 0.0}
    assert sorted(sim.methods) == ['bj_mcu_status', 'bj_uart_rx']  # the other node holds the link
    process.context.stop(process.mcu)
    assert sim.methods == {}
    # And again: activation after a deactivation.
    process.context.start(process.mcu)
    process.context.start(process.driver)
    assert process.run(5.0, lambda: process.driver.state == ST_IDLE)
    process.context.remove(process.driver)
    assert process.driver not in process.context.ticker.machines
    process.context.close()
    assert sim.methods == {}


@pytest.mark.req('BJ-SRS-SAF-009', 'BJ-SRS-SAF-015')
def test_a_frozen_process_trips_the_watchdog_of_the_simulated_sketch() -> None:
    """The simulated sketch behaves as the real one did on the bench of 28 Nov 2026."""
    process = Process()
    sim = process.context.sim
    assert sim is not None
    process.context.start(process.mcu)
    process.context.start(process.driver)
    assert process.run(5.0, lambda: process.driver.state == ST_IDLE)
    # Only the sketch runs: Linux is frozen.
    start = time.monotonic()
    while time.monotonic() - start < 1.3:
        sim.loop_manager(time.monotonic())
    assert sim.tripped and sim.watchdog_trips == 1
    assert process.run(2.0, lambda: not sim.tripped)
    process.context.close()


@pytest.mark.req('BJ-SRS-QLT-001')
def test_only_the_ros_folder_imports_ros() -> None:
    """core, channels, machines, models and sim run and are tested with no ROS."""
    ros = re.compile(
        r'^\s*(from|import)\s+(rclpy|launch|\w+_msgs|\w+_srvs|tf2_ros|blackjack_interfaces)\b'
    )
    found = []
    for folder in ('core', 'channels', 'machines', 'models', 'sim', 'apps'):
        for path in sorted((PACKAGE / folder).glob('*.py')):
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if ros.match(line):
                    found.append('%s:%d %s' % (path.name, number, line.strip()))
    assert found == []
    assert not ros.match('from ..core.bj_log import BjLog')
    assert ros.match('import rclpy') and ros.match('from sensor_msgs.msg import Imu')
