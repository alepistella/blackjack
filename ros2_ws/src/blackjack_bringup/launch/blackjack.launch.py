# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Start the Blackjack system: one command for everything (BJ-SRS-DEP-006).

Arguments
    namespace   namespace of every node, topic and service (default blackjack)
    sim         true: simulated link in place of the router, sketch and base
    gateway     true: WebSocket gateway for the console, port 9090
    fusion      true: fused odometry and roll/pitch filter

Processes (BJ-ICD-001 chapter 3.6): the hardware process with the managed
nodes mcu and base_driver, started again when it dies (BJ-SRS-LCM-005); the
supervisor, which brings them to active; the model; the fusion; the gateway.
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import Command
from launch.substitutions import LaunchConfiguration
from launch.substitutions import PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

ROUTER = 'unix:///var/run/arduino-router.sock'

# What the gateway exposes: the interfaces of BJ-ICD-001 chapter 3 and no other
# (BJ-SRS-CON-002). Lifecycle and parameter services are not in the lists.
TOPICS = (
    'cmd_vel', 'wheel_odometry', 'odometry/wheel', 'odometry/filtered', 'joint_states',
    'imu/data_raw', 'imu/mag', 'imu/base_orientation', 'imu/data', 'battery_state', 'link/raw',
    'link/status', 'mcu/status', 'emergency', 'machine_states', 'log', 'supervisor/state',
    'gamepad/state',
)  # fmt: skip
SERVICES = (
    'emergency/request', 'emergency/release', 'base_driver/reset_odometry',
    'base_driver/set_level', 'mcu/set_animation', 'mcu/set_brightness',
    'supervisor/restart_failed', 'supervisor/release_link', 'supervisor/take_link',
)  # fmt: skip


def generate_launch_description() -> LaunchDescription:
    """Return the description of the whole system."""
    namespace = LaunchConfiguration('namespace')
    parameters = os.path.join(
        get_package_share_directory('blackjack_bringup'), 'config', 'blackjack.yaml'
    )
    model = os.path.join(
        get_package_share_directory('blackjack_description'), 'urdf', 'blackjack.urdf.xacro'
    )
    router = PythonExpression(
        ["'sim' if '", LaunchConfiguration('sim'), "' == 'true' else '", ROUTER, "'"]
    )
    topics = PythonExpression(
        ["str(['/", namespace, "/' + name for name in ", str(TOPICS), "] + ['/diagnostics'])"]
    )
    services = PythonExpression(
        ["str(['/", namespace, "/' + name for name in ", str(SERVICES), '])']
    )
    fusion = IfCondition(LaunchConfiguration('fusion'))
    return LaunchDescription(
        [
            DeclareLaunchArgument('namespace', default_value='blackjack'),
            DeclareLaunchArgument('sim', default_value='false'),
            DeclareLaunchArgument('gateway', default_value='true'),
            DeclareLaunchArgument('fusion', default_value='true'),
            Node(
                package='blackjack_base',
                executable='hardware',
                namespace=namespace,
                parameters=[parameters, {'router_address': router}],
                respawn=True,
                respawn_delay=2.0,
                output='screen',
            ),
            Node(
                package='blackjack_base',
                executable='supervisor',
                namespace=namespace,
                parameters=[parameters],
                respawn=True,
                respawn_delay=2.0,
                output='screen',
            ),
            Node(
                package='robot_state_publisher',
                executable='robot_state_publisher',
                namespace=namespace,
                parameters=[
                    {
                        'robot_description': ParameterValue(
                            Command(['xacro ', model]), value_type=str
                        )
                    }
                ],
                remappings=[('/tf', '/tf'), ('/tf_static', '/tf_static')],
                output='screen',
            ),
            Node(
                package='imu_filter_madgwick',
                executable='imu_filter_madgwick_node',
                name='imu_filter_madgwick',
                namespace=namespace,
                parameters=[parameters],
                condition=fusion,
                output='screen',
            ),
            Node(
                package='robot_localization',
                executable='ekf_node',
                name='ekf_node',
                namespace=namespace,
                parameters=[parameters],
                remappings=[('/tf', '/tf'), ('/tf_static', '/tf_static')],
                condition=fusion,
                output='screen',
            ),
            Node(
                package='rosbridge_server',
                executable='rosbridge_websocket',
                namespace=namespace,
                parameters=[
                    {
                        'port': 9090,
                        # Text on purpose: the gateway reads these lists itself.
                        'topics_glob': ParameterValue(topics, value_type=str),
                        'services_glob': ParameterValue(services, value_type=str),
                        'params_glob': ParameterValue('[]', value_type=str),
                    }
                ],
                condition=IfCondition(LaunchConfiguration('gateway')),
                output='screen',
            ),
        ]
    )
