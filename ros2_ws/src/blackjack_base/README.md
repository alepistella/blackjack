# blackjack_base

Driver of the Blackjack Rover base and of the microcontroller of the VENTUNO Q: the state machines, and the ROS 2 nodes that carry them.

| | |
|---|---|
| Build type | ament_python |
| Executables | `hardware` (managed nodes `base_driver` and `mcu`, node `gamepad`, one process), `supervisor`, `health` |
| ROS distribution | Jazzy |
| Licence | Apache-2.0 |

## Layout

| Folder | Content | Imports ROS |
|---|---|---|
| `blackjack_base/core/` | state machine framework, the states of every machine (`bj_states.py`), stop latch, log, ticker | no |
| `blackjack_base/channels/` | managers of the shared links (Router Bridge, serial port, WebUI) | no |
| `blackjack_base/machines/` | one class for each physical machine: UGV02 driver board, microcontroller, gamepad, board lamp, consoles | no |
| `blackjack_base/models/` | pure calculations: conversion, command limits, differential odometry, gyroscope offset, level reference | no |
| `blackjack_base/sim/` | simulated base for the tests | no |
| `blackjack_base/ros/` | nodes, supervisor, health check | yes, the only one |
| `test/` | tests; every test names the requirements it verifies | - |

Everything outside `ros/` runs and is tested on a computer with no ROS installed.

## Interfaces

Nodes, topics with type and quality of service, services, parameters and frames are listed in the software reference manual, BJ-SRM-001, generated from the running robot; their meaning and units are in the interface control document, BJ-ICD-001. They are not copied here, so that they cannot differ.

## Hardware protocol

The [VENTUNO Q article](https://alepistella.github.io/blackjack/blog/11-ventuno-q-blackjack-console/) illustrates the ROS 2 channels, link ownership and feedback path in the recorded integration. The [UGV02 firmware now published alongside it](../../../firmware/ugv02/) has its own version and interface requirements: see [version compatibility](../../../firmware/ugv02/#version-compatibility) before pairing that component with this released host stack.

JSON lines at 115200 baud with the Waveshare UGV02 driver board (firmware 0.96 on the bench, published source `ugv_base_ros`). Factors of conversion and their sources: BJ-ICD-001, chapter 4.

## Test

    cd ros2_ws && bash tools/quality_gate.sh

Tracks off the ground before any command that moves the rover.

## Quality declaration

This package claims Quality Level 4 of REP 2004 at version 0.9.0, and states requirement by requirement what separates it from the higher levels: [QUALITY_DECLARATION.md](QUALITY_DECLARATION.md).
