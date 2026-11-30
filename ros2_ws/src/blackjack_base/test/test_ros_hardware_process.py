# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Tests of the hardware process on ROS 2, with the simulated link.

They need ROS 2 and the package blackjack_interfaces: they run in the
container of the project and are skipped on a host with no ROS. The two
managed nodes and an observer node share one executor, run by the test.
"""

import math
import sys
import time
from typing import Any
from typing import Callable

import pytest

rclpy = pytest.importorskip('rclpy')

from blackjack_interfaces.msg import LinkLine  # noqa: E402, I100
from blackjack_interfaces.msg import LinkStatus  # noqa: E402
from blackjack_interfaces.msg import LogLine  # noqa: E402
from blackjack_interfaces.msg import MachineStates  # noqa: E402
from blackjack_interfaces.msg import McuStatus  # noqa: E402
from blackjack_interfaces.msg import WheelOdometry  # noqa: E402
from blackjack_interfaces.srv import SetMatrixAnimation  # noqa: E402
from blackjack_interfaces.srv import SetMatrixBrightness  # noqa: E402
from diagnostic_msgs.msg import DiagnosticArray  # noqa: E402
from geometry_msgs.msg import Twist  # noqa: E402
from geometry_msgs.msg import TwistStamped  # noqa: E402
from nav_msgs.msg import Odometry  # noqa: E402
from rcl_interfaces.msg import Log  # noqa: E402
from rclpy.executors import SingleThreadedExecutor  # noqa: E402
from rclpy.lifecycle import TransitionCallbackReturn  # noqa: E402
from rclpy.parameter import Parameter  # noqa: E402
from rclpy.qos import qos_profile_sensor_data  # noqa: E402
from sensor_msgs.msg import BatteryState  # noqa: E402
from sensor_msgs.msg import Imu  # noqa: E402
from sensor_msgs.msg import JointState  # noqa: E402
from sensor_msgs.msg import MagneticField  # noqa: E402
from std_msgs.msg import Bool  # noqa: E402
from std_srvs.srv import Trigger  # noqa: E402

from blackjack_base.ros.base_driver_node import latched  # noqa: E402
from blackjack_base.ros.hardware_process import HardwareProcess  # noqa: E402

NAMESPACE = 'bjtest'
# On Windows the client library of ROS 2 Jazzy (RoboStack build) ends at times
# with an access violation while a new node starts its type description
# service (seen in the continuous integration on 2026-11-29, in
# rclpy/type_description_service.py). The tests do not use that service: on
# Windows only, every node of the tests is started without it.
ROS_ARGUMENTS = (
    ['--ros-args', '-p', 'start_type_description_service:=false']
    if sys.platform == 'win32'
    else None
)
OK = TransitionCallbackReturn.SUCCESS


class System:
    """The hardware process with the simulated link, and a node that observes it."""

    def __init__(self, namespace: str = NAMESPACE, **overrides: Any) -> None:
        parameters = [Parameter('router_address', value='sim')]
        parameters += [Parameter(name, value=value) for name, value in overrides.items()]
        self.process = HardwareProcess(namespace=namespace, parameter_overrides=parameters)
        self.observer = rclpy.create_node('observer', namespace=namespace)
        self.executor = SingleThreadedExecutor()
        for node in (self.process.mcu, self.process.driver, self.observer):
            self.executor.add_node(node)
        self.seen: dict[str, list] = {}
        sensor = qos_profile_sensor_data
        for topic, kind, qos in (
            ('emergency', Bool, latched()),
            ('wheel_odometry', WheelOdometry, sensor),
            ('odometry/wheel', Odometry, sensor),
            ('joint_states', JointState, 10),
            ('imu/data_raw', Imu, sensor),
            ('imu/mag', MagneticField, sensor),
            ('imu/base_orientation', Imu, sensor),
            ('battery_state', BatteryState, 10),
            ('link/raw', LinkLine, 200),
            ('link/status', LinkStatus, 10),
            ('mcu/status', McuStatus, 10),
            ('machine_states', MachineStates, latched()),
            ('log', LogLine, latched(1000)),
            ('/diagnostics', DiagnosticArray, 10),
            # Deep: at the start every machine logs at once. As ROS publishes it, kept
            # for a late reader: the lines sent before the discovery are not lost.
            ('/rosout', Log, latched(1000)),
        ):
            self.seen[topic] = []
            self.observer.create_subscription(kind, topic, self.seen[topic].append, qos)
        # One type per topic: the publisher follows the parameter of the driver.
        kind = Twist if overrides.get('use_stamped_cmd_vel') is False else TwistStamped
        self.stamped = self.observer.create_publisher(kind, 'cmd_vel', 1)

    @property
    def sim(self) -> Any:
        """Return the simulated link."""
        return self.process.context.sim

    def spin(self, seconds: float, until: Callable[[], bool] = lambda: False) -> bool:
        """Run the executor for some seconds, or until a condition holds."""
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            self.executor.spin_once(timeout_sec=0.002)
        return until()

    def activate(self) -> None:
        """Bring the two nodes to active, mcu first, and wait for the driver in operation."""
        for node in (self.process.mcu, self.process.driver):
            assert node.trigger_configure() == OK
            assert node.trigger_activate() == OK
        machine = self.process.driver.machine
        assert self.spin(8.0, lambda: machine.is_operational())
        self.spin(0.3)

    def drive(self, linear: float, angular: float, seconds: float, age: float = 0.0) -> None:
        """Publish a stamped velocity command at 10 Hz for some seconds."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            message = TwistStamped()
            stamp = self.observer.get_clock().now().nanoseconds - int(age * 1e9)
            message.header.stamp.sec = stamp // 1_000_000_000
            message.header.stamp.nanosec = stamp % 1_000_000_000
            message.twist.linear.x = linear
            message.twist.angular.z = angular
            self.stamped.publish(message)
            self.spin(0.1)

    def drive_until(self, linear: float, angular: float, until: Callable[[], bool]) -> bool:
        """Renew a command until its observed effect, within the discovery/queue budget."""
        # A Windows CI run entered MOVING before its queued line reached the
        # simulated base. These integration checks await delivery, not a fixed
        # one-second pause. The 3 s budget includes DDS discovery and queued
        # channel work; it is not a hardware command-latency acceptance limit.
        end = time.monotonic() + 3.0
        while time.monotonic() < end and not until():
            self.drive(linear, angular, 0.1)
        return until()

    def call(self, kind: Any, name: str, request: Any) -> Any:
        """Call a service of the process and return its response."""
        client = self.observer.create_client(kind, name)
        assert self.spin(3.0, client.service_is_ready), name
        future = client.call_async(request)
        assert self.spin(3.0, future.done), name
        return future.result()

    def last(self, topic: str) -> Any:
        """Return the last message seen on a topic."""
        assert self.seen[topic], 'nothing seen on ' + topic
        return self.seen[topic][-1]

    def close(self) -> None:
        """End the process and destroy the nodes."""
        self.process.close()
        for node in (self.process.mcu, self.process.driver, self.observer):
            self.executor.remove_node(node)
            node.destroy_node()


@pytest.fixture(scope='module', autouse=True)
def ros():  # noqa: ANN201
    """Start and stop ROS once for the tests of this file."""
    rclpy.init(args=ROS_ARGUMENTS)
    yield
    rclpy.try_shutdown()


@pytest.fixture
def system():  # noqa: ANN201
    """Give a test the system, not yet configured, and end it afterwards."""
    one = System()
    yield one
    one.close()


@pytest.mark.req('BJ-SRS-LCM-001', 'BJ-SRS-LCM-002', 'BJ-SRS-SAF-002', 'BJ-SRS-SAF-015')
def test_configured_nodes_do_not_take_the_link_and_the_latch_is_told_as_set(
    system: System,
) -> None:
    """Before activation nothing is asked to the router and `emergency` is true."""
    assert system.process.mcu.trigger_configure() == OK
    assert system.process.driver.trigger_configure() == OK
    system.spin(0.5)
    assert system.sim.methods == {} and system.sim.to_base == []
    assert system.last('emergency').data is True
    assert system.seen['odometry/wheel'] == []
    names = {machine.name: machine for machine in system.last('machine_states').machines}
    assert names[NAMESPACE + '/UGV02'].state_name == 'STOPPED'
    assert names[NAMESPACE + '/UGV02'].lifecycle == 'inactive'


@pytest.mark.req(
    'BJ-SRS-LCM-009', 'BJ-SRS-ODO-001', 'BJ-SRS-ODO-002', 'BJ-SRS-ODO-007', 'BJ-SRS-ODO-008',
    'BJ-SRS-ODO-009', 'BJ-SRS-ODO-010', 'BJ-SRS-ODO-013', 'BJ-SRS-ODO-015', 'BJ-SRS-LNK-008',
    'BJ-SRS-DIA-005', 'BJ-SRS-SAF-013',
)  # fmt: skip
def test_active_nodes_publish_everything_the_base_sends(system: System) -> None:
    """Every topic of the driver and of the microcontroller, with units, frames and stamps."""
    system.activate()
    system.spin(1.5)
    assert system.last('emergency').data is False
    now = system.observer.get_clock().now().nanoseconds * 1e-9
    wheels = system.last('wheel_odometry')
    assert wheels.left_counts == math.floor(wheels.left_travel_m * 100 + 0.5)
    assert wheels.left_travel_m == pytest.approx(28.53, abs=0.02)
    pose = system.last('odometry/wheel')
    assert (pose.header.frame_id, pose.child_frame_id) == ('odom', 'base_footprint')
    assert abs(now - (pose.header.stamp.sec + pose.header.stamp.nanosec * 1e-9)) < 0.5
    assert pose.twist.covariance[0] == pytest.approx(0.0025)
    assert pose.twist.covariance[35] == pytest.approx(0.09)
    joints = system.last('joint_states')
    assert list(joints.name) == ['left_track_joint', 'right_track_joint']
    assert len(joints.position) == 2 and len(joints.velocity) == 2
    imu = system.last('imu/data_raw')
    assert imu.header.frame_id == 'imu_link'
    assert imu.orientation_covariance[0] == -1.0
    assert imu.linear_acceleration.z == pytest.approx(8464 * 9.80665 / 8192)
    assert imu.angular_velocity_covariance[8] == pytest.approx(0.0004)
    assert system.last('imu/mag').magnetic_field.y == pytest.approx(-317 * 0.15e-6)
    orientation = system.last('imu/base_orientation')
    assert orientation.orientation.w == pytest.approx(1.0, abs=0.01)
    battery = system.last('battery_state')
    assert battery.voltage == pytest.approx(12.2, abs=0.01) and math.isnan(battery.current)
    assert battery.present is True
    raw = system.seen['link/raw']
    assert {line.direction for line in raw} == {LinkLine.FROM_BASE, LinkLine.TO_BASE}
    assert any('"T":1001' in line.text for line in raw)
    status = system.last('mcu/status')
    assert status.firmware_version == '0.6.0-sim'
    assert status.emergency is False and status.watchdog_tripped is False
    assert [machine.name for machine in status.machines] == [
        NAMESPACE + '/SKETCH-UART', NAMESPACE + '/SKETCH-MATRIX', NAMESPACE + '/SKETCH-BRIDGE',
    ]  # fmt: skip
    link = system.last('link/status')
    # The rate is measured on the test host: a loaded one (the board while the robot
    # runs beside the tests, a shared CI runner) gave 16 Hz for the 20 Hz of the base.
    assert link.feedback_rate_hz == pytest.approx(20.0, abs=5.0)
    assert link.link_lost is False and link.rx_invalid == 0
    # Every name lives in the namespace given at the start.
    names = [name for name, _ in system.observer.get_topic_names_and_types()]
    ours = [name for name in names if 'odometry' in name or 'cmd_vel' in name or 'imu' in name]
    assert ours and all(name.startswith('/%s/' % NAMESPACE) for name in ours)


@pytest.mark.req('BJ-SRS-DRV-001', 'BJ-SRS-ODO-002', 'BJ-SRS-ODO-004', 'BJ-SRS-DRV-006')
def test_a_velocity_command_moves_the_rover_and_the_odometry_follows(system: System) -> None:
    """Stamped commands at 10 Hz: pose and twist follow; silence brings zero speed."""
    system.activate()
    # Start the measurement after command delivery, not publisher startup.
    # Keep the same two-second displacement and tolerance on every platform.
    assert system.drive_until(
        0.3, 0.0, lambda: abs(system.last('odometry/wheel').twist.twist.linear.x - 0.3) < 0.06
    )
    start = system.last('odometry/wheel').pose.pose.position.x
    system.drive(0.3, 0.0, 2.0)
    pose = system.last('odometry/wheel')
    assert pose.pose.pose.position.x - start == pytest.approx(0.6, abs=0.12)
    assert pose.twist.twist.linear.x == pytest.approx(0.3, abs=0.06)
    assert {'T': 13, 'X': 0.3, 'Z': 0.0} in system.sim.to_base
    system.spin(1.0)
    assert system.sim.to_base[-1] in ({'T': 13, 'X': 0.0, 'Z': 0.0}, {'T': 126})
    assert system.last('odometry/wheel').twist.twist.linear.x == pytest.approx(0.0, abs=0.01)
    assert system.drive_until(
        0.0, 1.0, lambda: abs(system.last('odometry/wheel').twist.twist.angular.z - 1.0) < 0.1
    )
    initial = system.last('odometry/wheel').pose.pose.orientation
    initial_yaw = 2.0 * math.atan2(initial.z, initial.w)
    system.drive(0.0, 1.0, 1.0)
    turned = system.last('odometry/wheel').pose.pose.orientation
    assert 2.0 * math.atan2(turned.z, turned.w) - initial_yaw == pytest.approx(1.0, abs=0.25)


@pytest.mark.req('BJ-SRS-DRV-004', 'BJ-SRS-DRV-005', 'BJ-SRS-DRV-013')
def test_commands_that_are_old_or_not_valid_are_refused_and_counted(system: System) -> None:
    """A stamp 2 s old and a sideways speed do not move the rover."""
    system.activate()
    before = len([line for line in system.sim.to_base if line.get('X')])
    system.drive(0.3, 0.0, 0.5, age=2.0)
    message = TwistStamped()
    message.header.stamp = system.observer.get_clock().now().to_msg()
    message.twist.linear.y = 0.2
    system.stamped.publish(message)
    system.spin(1.3)
    assert len([line for line in system.sim.to_base if line.get('X')]) == before
    assert system.last('link/status').commands_refused >= 5
    refusals = [line for line in system.seen['log'] if 'command refused' in line.message]
    assert {line.message.split(':')[1].split('(')[0].strip() for line in refusals} == {
        'stamp out of range', 'value not valid',
    }  # fmt: skip
    assert all(line.level == 30 for line in refusals)


@pytest.mark.req('BJ-SRS-SAF-022', 'BJ-SRS-SAF-002', 'BJ-SRS-SAF-003', 'BJ-SRS-SAF-004')
def test_the_stop_latch_is_set_and_released_by_two_services(system: System) -> None:
    """Set: the base is stopped and motion is refused. Released: the rover drives again."""
    system.activate()
    system.drive(0.3, 0.0, 0.5)
    stops = system.sim.to_base.count({'T': 0})  # the start of the link sends one too
    response = system.call(Trigger, 'emergency/request', Trigger.Request())
    assert response.success
    assert system.spin(2.0, lambda: system.last('emergency').data is True and system.sim.latch)
    assert system.spin(1.0, lambda: system.sim.to_base.count({'T': 0}) > stops)
    held_at = system.sim.x
    system.drive(0.3, 0.0, 0.8)
    assert system.sim.x == pytest.approx(held_at, abs=0.001)
    assert system.last('mcu/status').emergency is True or system.spin(
        1.5, lambda: system.last('mcu/status').emergency
    )
    response = system.call(Trigger, 'emergency/release', Trigger.Request())
    assert response.success
    assert system.spin(3.0, lambda: system.last('emergency').data is False)
    assert system.spin(8.0, lambda: system.process.driver.machine.is_operational())
    system.drive(0.3, 0.0, 1.0)
    assert system.sim.x > held_at + 0.1


@pytest.mark.req('BJ-SRS-ODO-014', 'BJ-SRS-MCU-001', 'BJ-SRS-MCU-002')
def test_the_services_of_odometry_and_of_the_matrix(system: System) -> None:
    """Pose back to the origin; animation and brightness accepted or refused."""
    system.activate()
    system.drive(0.3, 0.0, 1.0)
    system.spin(0.8)
    assert system.last('odometry/wheel').pose.pose.position.x > 0.15
    assert system.call(Trigger, 'base_driver/reset_odometry', Trigger.Request()).success
    system.spin(0.3)
    assert system.last('odometry/wheel').pose.pose.position.x == pytest.approx(0.0, abs=0.02)
    good = system.call(
        SetMatrixAnimation, 'mcu/set_animation', SetMatrixAnimation.Request(name='rain')
    )
    bad = system.call(
        SetMatrixAnimation, 'mcu/set_animation', SetMatrixAnimation.Request(name='disco')
    )
    assert good.success and not bad.success
    level = system.call(
        SetMatrixBrightness, 'mcu/set_brightness', SetMatrixBrightness.Request(level=7)
    )
    high = system.call(
        SetMatrixBrightness, 'mcu/set_brightness', SetMatrixBrightness.Request(level=9)
    )
    assert level.success and not high.success
    # The two commands reach the sketch one after the other: wait for a status with both.
    told = system.spin(
        2.5,
        lambda: (
            (system.last('mcu/status').animation, system.last('mcu/status').brightness)
            == ('rain', 7)
        ),
    )
    assert told, system.last('mcu/status')


@pytest.mark.req(
    'BJ-SRS-LOG-002', 'BJ-SRS-LOG-003', 'BJ-SRS-LOG-004', 'BJ-SRS-LOG-006', 'BJ-SRS-DIA-001',
    'BJ-SRS-DIA-002', 'BJ-SRS-DIA-003', 'BJ-SRS-DIA-004', 'BJ-SRS-LCM-008',
)  # fmt: skip
def test_log_states_and_diagnostics_tell_what_the_process_does(system: System) -> None:
    """State changes on `log` and /rosout, states of the machines, diagnostics with levels."""
    system.activate()
    system.spin(1.5)
    changes = [
        line
        for line in system.seen['log']
        if '16 WAIT_FOR_FIRST_FEEDBACK -> 20 IDLE' in line.message
    ]
    assert changes and changes[0].module == NAMESPACE + '/UGV02' and changes[0].state == 20
    assert changes[0].state_name == 'IDLE'
    assert system.spin(
        5.0,
        lambda: any(
            ' | 20 IDLE | ' in line.msg and line.name.endswith('base_driver')
            for line in system.seen['/rosout']
        ),
    )
    late = []
    system.observer.create_subscription(LogLine, 'log', late.append, latched(1000))
    assert system.spin(2.0, lambda: len(late) > 10)  # a late subscriber gets the lines kept
    machines = {
        machine.name.split('/')[-1]: machine for machine in system.last('machine_states').machines
    }
    assert set(machines) == {'SIM', 'BRIDGE', 'MCU', 'UGV02', 'GAMEPAD', 'LAMP'}
    assert machines['UGV02'].lifecycle == 'active' and machines['UGV02'].state_name == 'IDLE'
    status = {one.name.split(': ')[1]: one for one in system.last('/diagnostics').status}
    assert {'stop latch', 'log', 'link', 'battery', 'machine UGV02'} <= set(status)
    assert all(one.hardware_id == NAMESPACE for one in status.values())
    # The rate of the feedback is a mean over the last lines: wait for it to settle.
    settled = system.spin(
        5.0,
        lambda: [one.level for one in system.last('/diagnostics').status[2:4]] == [b'\x00'] * 2,
    )
    assert settled, [(one.name, one.message) for one in system.last('/diagnostics').status]
    system.sim.battery_volts = 10.2
    assert system.spin(3.0, lambda: system.last('/diagnostics').status[3].level == b'\x01')
    system.sim.battery_volts = 9.5
    assert system.spin(3.0, lambda: system.last('/diagnostics').status[3].level == b'\x02')
    system.sim.feedback_on = False
    assert system.spin(4.0, lambda: system.last('/diagnostics').status[2].level == b'\x02')
    assert system.last('link/status').link_lost or system.spin(
        2.0, lambda: system.last('link/status').link_lost
    )


@pytest.mark.req('BJ-SRS-LCM-010', 'BJ-SRS-LCM-011', 'BJ-SRS-DRV-010', 'BJ-SRS-LNK-003')
def test_deactivation_ends_with_zero_speed_and_a_free_link(system: System) -> None:
    """Driver first: zero speed is its last line. Then mcu: the methods are given back."""
    system.activate()
    system.drive(0.3, 0.0, 0.5)
    assert system.process.driver.trigger_deactivate() == OK
    velocity = [line for line in system.sim.to_base if line['T'] == 13]
    assert velocity[-1] == {'T': 13, 'X': 0.0, 'Z': 0.0}
    assert sorted(system.sim.methods) == ['bj_mcu_status', 'bj_uart_rx']
    assert system.process.mcu.trigger_deactivate() == OK
    assert system.sim.methods == {}
    assert system.spin(1.0, lambda: system.last('emergency').data is True)
    count = len(system.seen['odometry/wheel'])
    system.spin(0.5)
    assert len(system.seen['odometry/wheel']) == count
    assert system.process.driver.trigger_cleanup() == OK
    assert system.process.driver.machine is None
    assert system.process.driver.trigger_configure() == OK
    assert system.process.mcu.trigger_activate() == OK
    assert system.process.driver.trigger_activate() == OK
    assert system.spin(8.0, lambda: system.process.driver.machine.is_operational())


@pytest.mark.req('BJ-SRS-DRV-002', 'BJ-SRS-DRV-012')
def test_parameters_select_the_command_type_and_refuse_limits_too_high() -> None:
    """A plain Twist when asked; a limit above the hard one fails the configuration."""
    # Another namespace: in one process a topic keeps the type it was first given.
    plain = System(namespace='bjplain', use_stamped_cmd_vel=False)
    plain.activate()
    end = time.monotonic() + 1.0
    while time.monotonic() < end:
        command = Twist()
        command.linear.x = 0.2
        plain.stamped.publish(command)
        plain.spin(0.1)
    assert {'T': 13, 'X': 0.2, 'Z': 0.0} in plain.sim.to_base
    plain.close()
    high = System(max_linear_speed=0.9)
    assert high.process.driver.trigger_configure() == TransitionCallbackReturn.FAILURE
    assert high.process.driver.machine is None
    high.close()
