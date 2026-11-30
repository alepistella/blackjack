# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
System tests of the whole launch on ROS 2: the launch file of the robot, the simulated base.

The launch file of `blackjack_bringup` is started as the robot starts it, as a
process of its own, and the system is observed from outside through ROS and
through the port of the gateway: nothing of the test runs inside the robot.
They need ROS 2 and the installed packages: they run in the container of the
project and are skipped on a host with no ROS.
"""

import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any
from typing import Callable

import pytest

rclpy = pytest.importorskip('rclpy')

from geometry_msgs.msg import TwistStamped  # noqa: E402, I100
from nav_msgs.msg import Odometry  # noqa: E402
from rclpy.executors import SingleThreadedExecutor  # noqa: E402
from rclpy.qos import DurabilityPolicy  # noqa: E402
from rclpy.qos import qos_profile_sensor_data  # noqa: E402
from rclpy.qos import QoSProfile  # noqa: E402
from rclpy.qos import ReliabilityPolicy  # noqa: E402
from std_msgs.msg import String  # noqa: E402
from tf2_msgs.msg import TFMessage  # noqa: E402

# Not run on Windows: the launch is stopped by a signal to its process group.
pytestmark = pytest.mark.skipif(sys.platform == 'win32', reason='needs a Linux device')

GATEWAY_PORT = 9090
ALL_ACTIVE = 'mode RUN; mcu active, base_driver active'


def latched(depth: int = 1) -> QoSProfile:
    """Return the profile of a topic that keeps its last messages for a late reader."""
    return QoSProfile(
        depth=depth,
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
    )


def gateway_answers() -> bool:
    """Return True when something accepts a connection on the port of the gateway."""
    try:
        with socket.create_connection(('127.0.0.1', GATEWAY_PORT), timeout=0.5):
            return True
    except OSError:
        return False


def health_check(namespace: str) -> int:
    """Run the health check of the container in a namespace; return its exit status."""
    command = [
        'ros2',
        'run',
        'blackjack_base',
        'health',
        '--ros-args',
        '-r',
        '__ns:=/' + namespace,
    ]
    done = subprocess.run(command, capture_output=True, timeout=30, check=False)  # noqa: S603
    return done.returncode


class LaunchedRobot:
    """The robot started by its launch file with the simulated base, and an observer node."""

    def __init__(self, namespace: str, *arguments: str) -> None:
        command = ['ros2', 'launch', 'blackjack_bringup', 'blackjack.launch.py']
        command += ['sim:=true', 'namespace:=' + namespace, *arguments]
        # Keep child diagnostics without a pipe that could fill and block it.
        # Pytest prints this captured output when a launch test fails.
        self.launch_log = tempfile.TemporaryFile(mode='w+t', encoding='utf-8')
        self.process = subprocess.Popen(  # noqa: S603
            command, stdout=self.launch_log, stderr=subprocess.STDOUT, start_new_session=True
        )
        self.observer = rclpy.create_node('observer', namespace=namespace)
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.observer)
        self.seen: dict[str, list] = {
            'supervisor/state': [], 'odometry/wheel': [], 'odometry/filtered': [], '/tf': [],
            '/tf_static': [],
        }  # fmt: skip
        sensor = qos_profile_sensor_data
        for topic, kind, qos in (
            ('supervisor/state', String, latched()),
            ('odometry/wheel', Odometry, sensor),
            ('odometry/filtered', Odometry, 10),
            ('/tf', TFMessage, 100),
            ('/tf_static', TFMessage, latched(10)),
        ):
            self.observer.create_subscription(kind, topic, self.seen[topic].append, qos)
        self.command = self.observer.create_publisher(TwistStamped, 'cmd_vel', 1)

    def spin(self, seconds: float, until: Callable[[], bool] = lambda: False) -> bool:
        """Run the observer for some seconds, or until a condition holds."""
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            self.executor.spin_once(timeout_sec=0.01)
        return until()

    def told(self) -> str:
        """Return the last text of the state topic of the supervisor."""
        return self.seen['supervisor/state'][-1].data if self.seen['supervisor/state'] else ''

    def drive(self, linear: float, seconds: float) -> None:
        """Publish a stamped velocity command at 10 Hz for some seconds."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            message = TwistStamped()
            message.header.stamp = self.observer.get_clock().now().to_msg()
            message.twist.linear.x = linear
            self.command.publish(message)
            self.spin(0.1)

    def last(self, topic: str) -> Any:
        """Return the last message seen on a topic."""
        assert self.seen[topic], 'nothing seen on ' + topic
        return self.seen[topic][-1]

    def frames(self, topic: str = '/tf') -> set:
        """Return the (parent, child) pairs seen on /tf, or on /tf_static."""
        return {
            (one.header.frame_id, one.child_frame_id)
            for message in self.seen[topic]
            for one in message.transforms
        }

    def close(self) -> None:
        """Stop the robot as an operator stops it, and wait for its end."""
        try:
            try:
                os.killpg(self.process.pid, signal.SIGINT)
            except ProcessLookupError:
                pass  # an unsuccessful launch may already have exited
            try:
                self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(self.process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                self.process.wait(timeout=10)
        finally:
            # Preserve diagnostics even if startup failed or termination timed out.
            self.launch_log.seek(0)
            print(self.launch_log.read())
            self.launch_log.close()
            self.executor.remove_node(self.observer)
            self.observer.destroy_node()


@pytest.fixture(scope='module', autouse=True)
def ros():  # noqa: ANN201
    """Start and stop ROS once for the tests of this file."""
    rclpy.init()
    yield
    rclpy.try_shutdown()


@pytest.mark.req(
    'BJ-SRS-DEP-005', 'BJ-SRS-DEP-006', 'BJ-SRS-DEP-007', 'BJ-SRS-LCM-003', 'BJ-SRS-ODO-011'
)
def test_one_command_starts_the_whole_system_and_the_fused_odometry_follows() -> None:
    """Launch with the simulated base: nodes active, frames, fusion, gateway; one signal stops."""
    robot = LaunchedRobot('bjlaunch')
    try:
        assert robot.spin(60.0, lambda: robot.told().startswith(ALL_ACTIVE)), robot.told()
        assert robot.spin(20.0, lambda: bool(robot.seen['odometry/filtered']))
        assert robot.spin(10.0, lambda: ('odom', 'base_footprint') in robot.frames())
        # The fixed frames of the model of `blackjack_description` (REP 105).
        fixed = {('base_footprint', 'base_link'), ('base_link', 'imu_link')}
        assert robot.spin(10.0, lambda: fixed <= robot.frames('/tf_static')), robot.frames(
            '/tf_static'
        )
        assert robot.spin(20.0, gateway_answers)
        assert health_check('bjlaunch') == 0
        start = robot.last('odometry/filtered').pose.pose.position.x
        robot.drive(0.3, 3.0)
        fused = robot.last('odometry/filtered')
        assert fused.twist.twist.linear.x == pytest.approx(0.3, abs=0.1)
        assert fused.pose.pose.position.x - start > 0.4
        assert fused.header.frame_id == 'odom' and fused.child_frame_id == 'base_footprint'
    finally:
        robot.close()
    assert robot.process.returncode is not None
    assert not gateway_answers()
    # The same check with no system behind it: the container would be told unhealthy.
    assert health_check('bjlaunch') == 1


@pytest.mark.req('BJ-SRS-DEP-005', 'BJ-SRS-ODO-012')
def test_fusion_and_gateway_are_options_and_the_robot_drives_without_them() -> None:
    """With both off: no fused odometry, no gateway, and the base still follows a command."""
    robot = LaunchedRobot('bjlaunchbare', 'fusion:=false', 'gateway:=false')
    try:
        assert robot.spin(60.0, lambda: robot.told().startswith(ALL_ACTIVE)), robot.told()
        assert robot.spin(10.0, lambda: bool(robot.seen['odometry/wheel']))
        robot.drive(0.3, 2.0)
        assert robot.last('odometry/wheel').twist.twist.linear.x == pytest.approx(0.3, abs=0.1)
        assert not robot.seen['odometry/filtered']
        assert not gateway_answers()
    finally:
        robot.close()
