# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Wire protocol of the Waveshare UGV02 driver board, as far as this driver uses it.

Not a machine: constants and pure functions. Source of every number: the
board firmware in sources/waveshare-ugv02/UGV02_BASE_firmware.zip, folder
ROS_Driver0.93, file json_cmd.h (SRC-08). Frames are JSON objects on one
line, 115200 baud, 8N1. The key "T" selects the command or the feedback type.
"""

import json
from typing import Any

# Commands (host to board)
T_EMERGENCY_STOP = 0  # {"T":0}
T_SPEED_CTRL = 1  # {"T":1,"L":0.5,"R":0.5}   wheel speeds
T_SET_MOTOR_PID = 2  # {"T":2,"P":20,"I":2500,"D":0,"L":255}
T_PWM_INPUT = 11  # {"T":11,"L":164,"R":164}  PWM, +-255
T_ROS_CTRL = 13  # {"T":13,"X":0.1,"Z":0.3}  m/s, rad/s
T_GET_IMU_DATA = 126  # {"T":126}
T_BASE_FEEDBACK = 130  # {"T":130}                 one feedback frame on request
T_BASE_FEEDBACK_FLOW = 131  # {"T":131,"cmd":1}         continuous feedback on or off
T_FEEDBACK_FLOW_INTERVAL = 142  # {"T":142,"cmd":0}       extra delay between frames, ms
T_UART_ECHO_MODE = 143  # {"T":143,"cmd":0}         echo of received commands
T_HEART_BEAT_SET = 136  # {"T":136,"cmd":3000}      motors stop after this silence, ms
T_RESET_EMERGENCY = 999  # {"T":999}

# Further commands, as documented by Waveshare in the wiki page
# "08 Sub-controller JSON Command Set" (read 2026-11-27) and present in json_cmd.h.
# Parameter notes are from that page.
T_OLED_CTRL = 3  # {"T":3,"lineNum":0,"Text":"..."}  lineNum 0..3
T_OLED_DEFAULT = -3  # {"T":-3}                  back to the start-up screen
T_MODULE_TYPE = 4  # {"T":4,"cmd":0}           0 none, 1 arm, 2 pan-tilt
T_CALI_IMU_STEP = 127  # {"T":127}                 reserved by Waveshare
T_GET_IMU_OFFSET = 128  # {"T":128}                 reserved by Waveshare
T_SET_IMU_OFFSET = 129  # {"T":129,"x":-12,"y":0,"z":0}  reserved by Waveshare
T_LED_CTRL = 132  # {"T":132,"IO4":255,"IO5":255}  12 V outputs, 0..255
T_SET_SPD_RATE = 138  # {"T":138,"L":1,"R":1}     wheel speed ratios, keep at or below 1
T_GET_SPD_RATE = 139  # {"T":139}
T_SAVE_SPD_RATE = 140  # in json_cmd.h, not in the wiki page
T_WIFI_ON_BOOT = 401  # {"T":401,"cmd":3}         0 off, 1 AP, 2 STA, 3 AP+STA
T_WIFI_INFO = 405  # {"T":405}
T_WIFI_STOP = 408  # {"T":408}
T_REBOOT = 600  # {"T":600}
T_FREE_FLASH_SPACE = 601  # {"T":601}
T_NVS_CLEAR = 604  # {"T":604}
T_INFO_PRINT = 605  # {"T":605,"cmd":1}         0 off, 1 debug print, 2 continuous feedback
T_MM_TYPE_SET = 900  # {"T":900,"main":2,"module":0}  main 1 RaspRover, 2 UGV Rover, 3 UGV Beast

# The emergency stop (0) and its release (999) are in json_cmd.h and in the
# board web page; the firmware handler stops the motors (uart_ctrl.h). The wiki
# page does not list them.

# Feedback (board to host)
T_FEEDBACK_BASE_INFO = 1001
T_FEEDBACK_IMU_DATA = 1002

FIRMWARE_HEART_BEAT_MS = 3000  # default of the firmware (ugv_config.h)

# Telemetry keys of a base-info frame, grouped by domain.
DOMAINS = {
    'motion': ('L', 'R'),
    'attitude': ('r', 'p', 'y', 'q0', 'q1', 'q2', 'q3'),
    'imu': ('ax', 'ay', 'az', 'gx', 'gy', 'gz', 'mx', 'my', 'mz'),
    'odometry': ('odl', 'odr'),
    'power': ('v',),
}


def encode(command: dict[str, Any]) -> bytes:
    """Return a command as one frame: compact JSON, terminated by a line feed."""
    return (json.dumps(command, separators=(',', ':')) + '\n').encode('ascii')


def decode(frame: bytes) -> dict[str, Any] | None:
    """Return the JSON object of a frame, or None when the line is not one."""
    try:
        value = json.loads(frame.decode('utf-8', errors='replace'))
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def split_by_domain(feedback: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return a feedback frame grouped by domain; unknown keys go to 'other'."""
    known: set[str] = set()
    result: dict[str, dict[str, Any]] = {}
    for domain, keys in DOMAINS.items():
        part = {k: feedback[k] for k in keys if k in feedback}
        if part:
            result[domain] = part
        known.update(keys)
    other = {k: v for k, v in feedback.items() if k not in known and k != 'T'}
    if other:
        result['other'] = other
    return result
