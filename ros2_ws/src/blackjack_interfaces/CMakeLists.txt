# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.8)
project(blackjack_interfaces)

find_package(ament_cmake REQUIRED)
find_package(builtin_interfaces REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(std_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/GamepadState.msg"
  "msg/LinkLine.msg"
  "msg/LinkStatus.msg"
  "msg/LogLine.msg"
  "msg/MachineState.msg"
  "msg/MachineStates.msg"
  "msg/McuStatus.msg"
  "msg/WheelOdometry.msg"
  "srv/SetMatrixAnimation.srv"
  "srv/SetMatrixBrightness.srv"
  DEPENDENCIES builtin_interfaces std_msgs
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
