# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Tests of the deployment files: container, launch file and parameters.

What is verified here is written in files that no program of the project
reads back: the settings of the container, the lists the gateway is started
with, the inputs of the fusion. Each test reads the file the robot uses and
compares it with the interface document or with the requirement.
"""

import ast
import pathlib
import re

import pytest

yaml = pytest.importorskip('yaml')

REPO = pathlib.Path(__file__).resolve().parents[3]
COMPOSE = REPO / 'ros2_ws' / 'docker' / 'compose.yaml'
DOCKERFILE = REPO / 'ros2_ws' / 'docker' / 'Dockerfile'
BRINGUP = REPO / 'ros2_ws' / 'src' / 'blackjack_bringup'
LAUNCH = BRINGUP / 'launch' / 'blackjack.launch.py'
PARAMETERS = BRINGUP / 'config' / 'blackjack.yaml'
ICD = REPO / 'docs' / 'engineering' / 'BJ-ICD-001' / 'BJ-ICD-001_Interface_Control_Document.md'
ROUTER_SOCKET = '/var/run/arduino-router.sock'


def service() -> dict:
    """Return the service of the robot from the compose file."""
    return yaml.safe_load(COMPOSE.read_text(encoding='utf-8'))['services']['blackjack']


def runtime_stage() -> str:
    """Return the text of the stage of the Dockerfile the robot runs."""
    text = DOCKERFILE.read_text(encoding='utf-8')
    stages = re.split(r'^FROM .* AS (\w+)$', text, flags=re.M)
    return stages[stages.index('runtime') + 1]


def launch_tuple(name: str) -> set:
    """Return one of the lists of the launch file, read without running it."""
    tree = ast.parse(LAUNCH.read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == name:
            return set(ast.literal_eval(node.value))
    raise AssertionError(name + ' is not in the launch file')


def icd_names(heading: str) -> set:
    """Return the names in the first column of the table under a heading of chapter 3."""
    text = ICD.read_text(encoding='utf-8')
    table = text.split(heading, 1)[1].split('\n## ', 1)[0].split('\n### ', 1)[0]
    names = set()
    for row in re.findall(r'^\| (.+?) \|', table, flags=re.M):
        names.update(re.findall(r'`([^`]+)`', row))
    return names


@pytest.mark.req('BJ-SRS-DEP-003')
def test_the_container_runs_as_a_plain_user_on_a_read_only_root() -> None:
    """Not root, read-only root file system, writable places as in chapter 8 only."""
    stage = runtime_stage()
    users = re.findall(r'^USER (\S+)$', stage, flags=re.M)
    assert users and users[-1] not in ('root', '0')
    assert 'user' not in service()
    assert service()['read_only'] is True
    assert service()['tmpfs'] == ['/tmp']  # noqa: S108
    log_directory = re.search(r'ROS_LOG_DIR=(\S+)', stage)
    assert log_directory and log_directory.group(1).startswith('/tmp/')  # noqa: S108
    for volume in service()['volumes']:
        if isinstance(volume, str) and volume.split(':')[0] != ROUTER_SOCKET:
            assert volume.endswith(':ro'), volume


@pytest.mark.req('BJ-SRS-DEP-007')
def test_the_container_declares_the_health_check_of_the_system() -> None:
    """The health check runs the `health` program of the package in the namespace of the rover."""
    check = service()['healthcheck']
    command = check['test']
    assert command[0] == 'CMD'
    program = command.index('run') + 1
    assert [command[program], command[program + 1]] == ['blackjack_base', 'health']
    assert any(word.startswith('__ns:=/') for word in command)
    assert check['retries'] >= 1 and check['interval'] and check['timeout']


@pytest.mark.req('BJ-SRS-DEP-010')
def test_the_container_shares_network_ipc_and_the_router_socket_with_the_host() -> None:
    """Host network, host IPC, the router socket mounted and its group given to the user."""
    one = service()
    assert one['network_mode'] == 'host'
    assert one['ipc'] == 'host'
    assert ROUTER_SOCKET + ':' + ROUTER_SOCKET in one['volumes']
    assert '${BJ_ROUTER_GID:-127}' in one['group_add']
    environment = one['environment']
    assert environment['ROS_DOMAIN_ID'] == '${ROS_DOMAIN_ID:-21}'
    assert environment['RMW_IMPLEMENTATION'] == '${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp}'


@pytest.mark.req('BJ-SRS-CON-002')
def test_the_gateway_exposes_the_interfaces_of_the_interface_document_and_no_other() -> None:
    """The lists of the launch file are the tables of chapter 3, less the global topics."""
    documented_topics = {name for name in icd_names('### 3.1 Topics') if not name.startswith('/')}
    documented_services = {
        name for name in icd_names('### 3.2 Services') if not name.startswith('<')
    }
    assert launch_tuple('TOPICS') == documented_topics
    assert launch_tuple('SERVICES') == documented_services
    exposed = launch_tuple('TOPICS') | launch_tuple('SERVICES')
    assert not [name for name in exposed if 'change_state' in name or 'parameter' in name]
    text = LAUNCH.read_text(encoding='utf-8')
    assert "'params_glob': ParameterValue('[]', value_type=str)" in text


@pytest.mark.req('BJ-SRS-ODO-017')
def test_the_fusion_takes_no_magnetometer_and_no_orientation_of_the_base() -> None:
    """The filter has two inputs, speeds only; the display filter reads no magnetometer."""
    values = yaml.safe_load(PARAMETERS.read_text(encoding='utf-8'))
    fusion = values['/**/ekf_node']['ros__parameters']
    inputs = {key: value for key, value in fusion.items() if re.fullmatch(r'[a-z]+\d+', key)}
    assert inputs == {'odom0': 'odometry/wheel', 'imu0': 'imu/data_raw'}
    # Columns of the filter: x y z roll pitch yaw vx vy vz vroll vpitch vyaw ax ay az.
    assert [i for i, used in enumerate(fusion['odom0_config']) if used] == [6, 11]
    assert [i for i, used in enumerate(fusion['imu0_config']) if used] == [11]
    assert values['/**/imu_filter_madgwick']['ros__parameters']['use_mag'] is False
