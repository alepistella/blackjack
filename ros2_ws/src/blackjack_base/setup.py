# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Installation of the package blackjack_base (ament_python)."""

from setuptools import find_packages
from setuptools import setup

PACKAGE = 'blackjack_base'

setup(
    name=PACKAGE,
    version='0.9.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + PACKAGE]),
        ('share/' + PACKAGE, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Alessandro Pistella',
    maintainer_email='alepistella@users.noreply.github.com',
    description='Driver of the Blackjack Rover base and its ROS 2 managed nodes.',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'hardware = blackjack_base.ros.hardware_process:main',
            'supervisor = blackjack_base.ros.supervisor_node:main',
            'health = blackjack_base.ros.health_check:main',
        ],
    },
)
