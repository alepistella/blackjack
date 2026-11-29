# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Managed node `base_driver`: the driver machine of the rover base on ROS 2.

The node is the ROS face of one machine, Ugv02DriverBoard. It owns no logic of
the base: it turns a velocity message into an offer to the machine, and the
events of the machine into messages. Interfaces: BJ-ICD-001 chapter 3.

Lifecycle (BJ-SRS-LCM-002, LCM-009, LCM-010, LCM-011)
    configure   parameters read, machine created and left stopped, entities created
    activate    link taken, machine started from INIT
    deactivate  zero speed sent, machine stopped, link left
    cleanup     machine and entities destroyed
    shutdown    as deactivate and cleanup, from any state
    error       as deactivate; the node is left unconfigured

Every message of a feedback line carries the time at which the line was
received (BJ-SRS-ODO-013).
"""

import math
import time
from typing import Any

from blackjack_interfaces.msg import LinkLine
from blackjack_interfaces.msg import LinkStatus
from blackjack_interfaces.msg import WheelOdometry
from geometry_msgs.msg import TransformStamped
from geometry_msgs.msg import Twist
from geometry_msgs.msg import TwistStamped
from nav_msgs.msg import Odometry
from rclpy.lifecycle import LifecycleNode
from rclpy.lifecycle import LifecycleState
from rclpy.lifecycle import TransitionCallbackReturn
from rclpy.qos import DurabilityPolicy
from rclpy.qos import HistoryPolicy
from rclpy.qos import qos_profile_sensor_data
from rclpy.qos import QoSProfile
from rclpy.qos import ReliabilityPolicy
from rclpy.time import Time
from sensor_msgs.msg import BatteryState
from sensor_msgs.msg import Imu
from sensor_msgs.msg import JointState
from sensor_msgs.msg import MagneticField
from std_srvs.srv import Trigger
from tf2_ros import TransformBroadcaster

from .link_context import LinkContext
from .link_context import logged
from ..machines.ugv02_driver_board import Ugv02DriverBoard
from ..models.accel_level import AccelLevel
from ..models.command_limits import SpeedLimits
from ..models.conversion import Feedback
from ..models.conversion import FeedbackScales
from ..models.differential_odometry import DifferentialOdometry
from ..models.gyro_offset import GyroOffset

UNKNOWN_VARIANCE = 1.0e6  # for the quantities this robot does not measure
KNOWN_ZERO_VARIANCE = 1.0e-9  # sideways speed of a tracked base

# Parameters and their defaults (BJ-ICD-001 chapter 3.5).
PARAMETERS: dict[str, Any] = {
    'metres_per_count': 0.01,
    'track_width': 0.172,
    'drive_wheel_diameter': 0.080,
    'max_linear_speed': 0.50,
    'max_angular_speed': 2.0,
    'max_track_speed': 0.50,
    'command_timeout': 0.5,
    'command_max_age': 0.5,
    'command_rate': 10.0,
    'feedback_interval_ms': 50,
    'link_lost_after': 1.0,
    'twist_window': 0.2,
    'use_stamped_cmd_vel': True,
    'publish_tf': False,
    'accel_scale': 9.80665 / 8192.0,
    'gyro_scale': math.pi / (16.4 * 180.0),
    'mag_scale': 0.15e-6,
    'volts_per_count': 0.01,
    'battery_warn_voltage': 10.5,
    'battery_error_voltage': 9.9,
    'twist_covariance_linear': 0.0025,
    'twist_covariance_angular': 0.09,
    'pose_covariance_per_metre_xy': 0.001,
    'pose_covariance_per_metre_yaw': 0.01,
    'gyro_covariance': 0.0004,
    'gyro_offset_estimation': True,
    'gyro_offset_window': 2.0,
    'gyro_offset_settle': 0.5,
    'gyro_offset_spread': 0.20,
    'gyro_offset_limit': 0.05,
    'accel_level_at_start': True,
    'accel_level_spread': 0.5,
    'accel_covariance': 0.01,
    'odom_frame': 'odom',
    'base_frame': 'base_footprint',
    'imu_frame': 'imu_link',
}


def latched(depth: int = 1) -> QoSProfile:
    """Return the quality of service of a topic that a late subscriber still receives."""
    return QoSProfile(
        history=HistoryPolicy.KEEP_LAST,
        depth=depth,
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
    )


class BaseDriverNode(LifecycleNode):
    """Managed node of the driver machine of the rover base."""

    def __init__(self, context: LinkContext, **arguments: Any) -> None:
        super().__init__('base_driver', **arguments)
        self.link = context
        self.machine: Ugv02DriverBoard | None = None
        self.values: dict[str, Any] = {}
        self._entities: list[tuple[str, Any]] = []
        self._topics: dict[str, Any] = {}
        self._tf: TransformBroadcaster | None = None
        self._gyro = GyroOffset()
        self._level = AccelLevel()
        self._still = False
        self._last_counts: tuple[int, int] | None = None
        for name, default in PARAMETERS.items():
            self.declare_parameter(name, default)

    # ---- lifecycle ---------------------------------------------------------------
    @logged
    def on_configure(self, state: LifecycleState) -> TransitionCallbackReturn:
        """Read the parameters, create the machine and the entities; the link is not taken."""
        self.values = {name: self.get_parameter(name).value for name in PARAMETERS}
        v = self.values
        limits = SpeedLimits(
            v['max_linear_speed'], v['max_angular_speed'], v['max_track_speed'], v['track_width']
        )
        scales = FeedbackScales(
            v['metres_per_count'],
            v['accel_scale'],
            v['gyro_scale'],
            v['mag_scale'],
            v['volts_per_count'],
        )
        odometry = DifferentialOdometry(
            track_width_m=v['track_width'],
            metres_per_count=v['metres_per_count'],
            twist_window_s=v['twist_window'],
            max_track_speed=v['max_track_speed'],
            pose_covariance_per_metre_xy=v['pose_covariance_per_metre_xy'],
            pose_covariance_per_metre_yaw=v['pose_covariance_per_metre_yaw'],
            drive_wheel_diameter_m=v['drive_wheel_diameter'],
        )
        try:
            self._gyro = GyroOffset(
                v['gyro_offset_window'],
                v['gyro_offset_settle'],
                v['gyro_offset_spread'],
                v['gyro_offset_limit'],
                bool(v['gyro_offset_estimation']),
            )
            self._level = AccelLevel(
                v['gyro_offset_window'],
                v['gyro_offset_settle'],
                v['accel_level_spread'],
                bool(v['accel_level_at_start']),
            )
            self.machine = Ugv02DriverBoard(
                self.link.log,
                self.link.uart,
                name=self.link.namespace + '/UGV02',
                feedback_interval_ms=int(v['feedback_interval_ms']),
                limits=limits,
                scales=scales,
                odometry=odometry,
                alive_topic=self.link.mcu,
                command_timeout_s=v['command_timeout'],
                command_max_age_s=v['command_max_age'],
                command_rate_hz=v['command_rate'],
                link_lost_after_s=v['link_lost_after'],
                battery_warn_voltage=v['battery_warn_voltage'],
                battery_error_voltage=v['battery_error_voltage'],
            )
        except (ValueError, ZeroDivisionError) as exc:
            self.get_logger().error('configuration refused: %s' % (exc,))
            return TransitionCallbackReturn.FAILURE
        self.machine.listeners.append(self._on_machine_event)
        self.link.add(self.machine)
        self._create_entities()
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
        """Send zero speed, stop the machine, leave the link."""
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
        """Stop the machine when it runs: zero speed is its last line."""
        if self.machine is not None and self.machine in self.link.ticker.machines:
            if not self.machine.stopped():
                self.link.stop(self.machine)

    def _destroy(self) -> None:
        """Destroy the machine and every entity created at configuration."""
        if self.machine is not None:
            self.link.remove(self.machine)
            self.machine = None
        for kind, entity in self._entities:
            getattr(self, 'destroy_' + kind)(entity)
        self._entities = []
        self._topics = {}
        self._tf = None

    def _create_entities(self) -> None:
        """Create publishers, the subscription, the service and the timer."""
        sensor = qos_profile_sensor_data
        topics: tuple[tuple[str, Any, Any], ...] = (
            ('wheel_odometry', WheelOdometry, sensor),
            ('odometry/wheel', Odometry, sensor),
            ('joint_states', JointState, 10),
            ('imu/data_raw', Imu, sensor),
            ('imu/mag', MagneticField, sensor),
            ('imu/base_orientation', Imu, sensor),
            ('battery_state', BatteryState, 10),
            ('link/raw', LinkLine, 200),
            ('link/status', LinkStatus, 10),
        )
        for topic, kind, qos in topics:
            publisher = self.create_lifecycle_publisher(kind, topic, qos)
            self._topics[topic] = publisher
            self._entities.append(('publisher', publisher))
        command_qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST, depth=1, reliability=ReliabilityPolicy.RELIABLE
        )
        if self.values['use_stamped_cmd_vel']:
            subscription = self.create_subscription(
                TwistStamped, 'cmd_vel', self._on_stamped_command, command_qos
            )
        else:
            subscription = self.create_subscription(
                Twist, 'cmd_vel', self._on_command, command_qos
            )
        self._entities.append(('subscription', subscription))
        service = self.create_service(Trigger, '~/reset_odometry', self._on_reset_odometry)
        self._entities.append(('service', service))
        service = self.create_service(Trigger, '~/set_level', self._on_set_level)
        self._entities.append(('service', service))
        self._entities.append(('timer', self.create_timer(1.0, self._on_second)))
        if self.values['publish_tf']:
            self._tf = TransformBroadcaster(self)

    # ---- commands ----------------------------------------------------------------
    def _offer(self, twist: Twist, stamp_age: float | None) -> None:
        """Offer a velocity message to the machine; refusals are counted and logged there."""
        if self.machine is None:
            return
        self.machine.offer_command(
            twist.linear.x,
            twist.angular.z,
            time.monotonic(),
            others=(twist.linear.y, twist.linear.z, twist.angular.x, twist.angular.y),
            stamp_age=stamp_age,
        )

    def _on_stamped_command(self, message: TwistStamped) -> None:
        """Take a stamped velocity command; its age is checked by the machine."""
        age = (self.get_clock().now() - Time.from_msg(message.header.stamp)).nanoseconds * 1.0e-9
        self._offer(message.twist, age)

    def _on_command(self, message: Twist) -> None:
        """Take a velocity command with no stamp."""
        self._offer(message, None)

    def _on_reset_odometry(self, request: Trigger.Request, response: Trigger.Response) -> Any:
        """Set the pose of the wheel odometry back to the origin."""
        if self.machine is None:
            response.success = False
            response.message = 'the node is not configured'
            return response
        self.machine.odometry.reset()
        self.machine.say('pose of the wheel odometry set to the origin on request')
        response.success = True
        response.message = 'pose at the origin'
        return response

    # ---- events of the machine -----------------------------------------------------
    def _on_machine_event(self, kind: str, payload: Any) -> None:
        """Turn one event of the machine into messages. Must return at once."""
        if not self.context.ok():
            return  # ROS is going down: the machine still has its last lines to send
        if kind == 'line':
            direction, _, text = payload
            message = LinkLine()
            message.stamp = self.get_clock().now().to_msg()
            message.direction = LinkLine.FROM_BASE if direction == 'RX' else LinkLine.TO_BASE
            message.text = text
            self._topics['link/raw'].publish(message)
        elif kind == 'feedback':
            self._publish_feedback(payload[1])
        elif kind == 'orientation':
            self._publish_orientation(payload[1])

    def _publish_feedback(self, feedback: Feedback) -> None:
        """Publish everything that one feedback line carries, with the time of its reception."""
        if self.machine is None:
            return
        v = self.values
        stamp = self.get_clock().now().to_msg()
        odometry = self.machine.odometry

        wheels = WheelOdometry()
        wheels.header.stamp = stamp
        wheels.header.frame_id = v['base_frame']
        wheels.left_travel_m = feedback.left_travel_m
        wheels.right_travel_m = feedback.right_travel_m
        wheels.left_counts = feedback.left_counts
        wheels.right_counts = feedback.right_counts
        wheels.left_speed_mps = feedback.left_speed_mps
        wheels.right_speed_mps = feedback.right_speed_mps
        self._topics['wheel_odometry'].publish(wheels)

        half = odometry.heading / 2.0
        pose = Odometry()
        pose.header.stamp = stamp
        pose.header.frame_id = v['odom_frame']
        pose.child_frame_id = v['base_frame']
        pose.pose.pose.position.x = odometry.x
        pose.pose.pose.position.y = odometry.y
        pose.pose.pose.orientation.z = math.sin(half)
        pose.pose.pose.orientation.w = math.cos(half)
        pose.pose.covariance[0] = odometry.pose_covariance_xy
        pose.pose.covariance[7] = odometry.pose_covariance_xy
        pose.pose.covariance[14] = UNKNOWN_VARIANCE
        pose.pose.covariance[21] = UNKNOWN_VARIANCE
        pose.pose.covariance[28] = UNKNOWN_VARIANCE
        pose.pose.covariance[35] = odometry.pose_covariance_yaw
        pose.twist.twist.linear.x = odometry.linear_speed
        pose.twist.twist.angular.z = odometry.angular_speed
        pose.twist.covariance[0] = v['twist_covariance_linear']
        pose.twist.covariance[7] = KNOWN_ZERO_VARIANCE
        pose.twist.covariance[14] = UNKNOWN_VARIANCE
        pose.twist.covariance[21] = UNKNOWN_VARIANCE
        pose.twist.covariance[28] = UNKNOWN_VARIANCE
        pose.twist.covariance[35] = v['twist_covariance_angular']
        self._topics['odometry/wheel'].publish(pose)

        if self._tf is not None:
            transform = TransformStamped()
            transform.header = pose.header
            transform.child_frame_id = v['base_frame']
            transform.transform.translation.x = odometry.x
            transform.transform.translation.y = odometry.y
            transform.transform.rotation = pose.pose.pose.orientation
            self._tf.sendTransform(transform)

        joints = JointState()
        joints.header.stamp = stamp
        joints.name = ['left_track_joint', 'right_track_joint']
        joints.position = list(odometry.joint_positions())
        joints.velocity = list(odometry.joint_velocities())
        self._topics['joint_states'].publish(joints)

        imu = Imu()
        imu.header.stamp = stamp
        imu.header.frame_id = v['imu_frame']
        imu.orientation_covariance[0] = -1.0  # orientation not provided (REP 145)
        imu.angular_velocity.x, imu.angular_velocity.y, imu.angular_velocity.z = (
            self._rate_without_offset(feedback)
        )
        imu.linear_acceleration.x, imu.linear_acceleration.y, imu.linear_acceleration.z = (
            self._acceleration_referred_to_level(feedback)
        )
        for index in (0, 4, 8):
            imu.angular_velocity_covariance[index] = v['gyro_covariance']
            imu.linear_acceleration_covariance[index] = v['accel_covariance']
        self._topics['imu/data_raw'].publish(imu)

        field = MagneticField()
        field.header = imu.header
        field.magnetic_field.x, field.magnetic_field.y, field.magnetic_field.z = (
            feedback.magnetic_field
        )
        self._topics['imu/mag'].publish(field)

    def _rate_without_offset(self, feedback: Feedback) -> tuple[float, float, float]:
        """Return the angular rate without the offset estimated at rest (BJ-SRS-ODO-018)."""
        if self.machine is None:
            return feedback.angular_rate
        counts = (feedback.left_counts, feedback.right_counts)
        still = self.machine.command_in_force() == (0.0, 0.0) and counts == self._last_counts
        self._last_counts = counts
        self._still = still
        rate = self._gyro.update(time.monotonic(), feedback.angular_rate, still)
        change = self._gyro.take_change()
        if change is not None:
            self.link.log.write(
                self.machine.name,
                self.machine.state_text(),
                'gyroscope offset at rest: x %.4f, y %.4f, z %.4f rad/s (window %d)'
                % (change[0], change[1], change[2], self._gyro.accepted),
            )
        return rate

    def _acceleration_referred_to_level(self, feedback: Feedback) -> tuple[float, float, float]:
        """Return the acceleration referred to the level reference (BJ-SRS-ODO-021)."""
        referred = self._level.update(time.monotonic(), feedback.acceleration, self._still)
        news = self._level.take_news()
        if news is not None and self.machine is not None:
            self.link.log.write(self.machine.name, self.machine.state_text(), news)
        return referred

    def _on_set_level(self, request: Trigger.Request, response: Trigger.Response) -> Any:
        """Ask for a new level reference of the accelerometer at the next window at rest."""
        self._level.request()
        response.success = True
        response.message = 'level reference asked: keep the rover still and level for 3 s'
        return response

    def _publish_orientation(self, quaternion: tuple[float, float, float, float]) -> None:
        """Publish the quaternion computed by the base; for diagnosis only."""
        message = Imu()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = self.values['imu_frame']
        message.orientation.w, message.orientation.x = quaternion[0], quaternion[1]
        message.orientation.y, message.orientation.z = quaternion[2], quaternion[3]
        message.angular_velocity_covariance[0] = -1.0  # not provided in this message
        message.linear_acceleration_covariance[0] = -1.0
        self._topics['imu/base_orientation'].publish(message)

    def _on_second(self) -> None:
        """Publish, once a second, the battery and the status of the link."""
        if self.machine is None:
            return
        stamp = self.get_clock().now().to_msg()
        feedback = self.machine.feedback
        if feedback is not None:
            battery = BatteryState()
            battery.header.stamp = stamp
            battery.voltage = feedback.voltage
            battery.temperature = math.nan
            battery.current = math.nan
            battery.charge = math.nan
            battery.capacity = math.nan
            battery.design_capacity = math.nan
            battery.percentage = math.nan
            battery.power_supply_status = BatteryState.POWER_SUPPLY_STATUS_UNKNOWN
            battery.power_supply_health = BatteryState.POWER_SUPPLY_HEALTH_UNKNOWN
            battery.power_supply_technology = BatteryState.POWER_SUPPLY_TECHNOLOGY_UNKNOWN
            battery.present = True
            self._topics['battery_state'].publish(battery)
        values = self.machine.link_status(time.monotonic())
        status = LinkStatus()
        status.stamp = stamp
        for name, value in values.items():
            setattr(status, name, value)
        self._topics['link/status'].publish(status)
