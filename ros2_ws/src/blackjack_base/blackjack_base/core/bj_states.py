# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
States, transitions and reasons of every Blackjack state machine, in one file.

Not a machine: constants only. This is the single definition, for all
machines and for both processors of the VENTUNO Q, of:

* the state numbers (R17, D-111);
* the transitions that each machine may make (R20, D-118);
* the reasons that a state change may carry (R22, D-118);
* the ROS 2 lifecycle state that each state corresponds to (D-118).

The header of the sketch, apps/blackjack-console/sketch/bj_states.hpp, is
generated from this file by tools/export_states_header.py and never edited
by hand; a unit test fails when the two differ.

Numbering: 0 INIT, 10 SETUP, 20 IDLE for every machine. Standard states are
10 apart so that an intermediate state can be inserted later without
renumbering. The states from 11 to 19 are configuration and precondition
states (WAIT_FOR_...). A state marked NYI is declared and not yet
implemented: it logs NOT YET IMPLEMENTED and returns to IDLE.

Transitions: each machine lists, for every state, the states it may go to.
The following transitions belong to every machine and are not repeated in
the tables: INIT to SETUP; any state to ERROR; ERROR to INIT or FAILURE;
FAILURE to INIT; any state to EMERGENCY; EMERGENCY to INIT; any state to
INIT on a reset asked by the operator; any state to STOPPING when the process
asks for a stop; STOPPING to STOPPED; STOPPED to INIT when it asks for a
start. A change that is in neither list is refused and treated as an error
(REASON_ILLEGAL_TRANSITION).
"""

# ==========================================================================
# States common to every machine
# ==========================================================================
ST_INIT = 0  # shutdown and release: the machine returns to a clean state
ST_SETUP = 10  # resources are initialised
ST_IDLE = 20  # ready for normal operation
ST_STOPPING = 8000  # stop asked by the process: last actions, then the resources are left
ST_STOPPED = 8100  # stopped by the process: nothing is done until a start is asked
ST_EMERGENCY = 9000  # emergency in force: the machine does its emergency action
ST_FAILURE = 10000  # retries exhausted: stopped until reset or the restart time
ST_ERROR = 99999  # shared error state: counts the error, waits, retries INIT

MAX_RETRIES = 3  # default attempts to restart from INIT after an error
RETRY_INTERVAL_S = 2.0  # default wait in ERROR before INIT is tried again

STANDARD_STATE_NAMES = {
    ST_INIT: 'INIT',
    ST_SETUP: 'SETUP',
    ST_IDLE: 'IDLE',
    ST_STOPPING: 'STOPPING',
    ST_STOPPED: 'STOPPED',
    ST_EMERGENCY: 'EMERGENCY',
    ST_FAILURE: 'FAILURE',
    ST_ERROR: 'ERROR',
}

# ==========================================================================
# Reasons of a state change (fourth argument of change_machine_state)
# ==========================================================================
REASON_NONE = 0  # ordinary change, nothing to tell
# Errors, 1 to 19.
REASON_ERROR_UNSPECIFIED = 1
REASON_EXCEPTION = 2  # a state raised an exception
REASON_NO_HANDLER = 3  # the machine has no code for its state
REASON_ILLEGAL_TRANSITION = 4  # a change that the transition table does not allow
REASON_TIMEOUT = 5  # a precondition did not hold in time
REASON_CHANNEL_NOT_READY = 6
REASON_NO_FEEDBACK = 7  # the device never answered
REASON_FEEDBACK_LOST = 8  # the device stopped answering
REASON_IO_ERROR = 9  # the operating system refused an operation
REASON_LINK_NOT_OWNED = 10  # the router refused a method: another process provides it
# Recovery, 20 to 29.
REASON_RETRY = 20  # ERROR to INIT, next attempt
REASON_RETRIES_EXHAUSTED = 21  # ERROR to FAILURE
REASON_RESTART_AFTER_FAILURE = 22  # FAILURE to INIT after the restart time
REASON_OPERATOR_RESET = 23  # reset asked by the operator
REASON_STOP_REQUESTED = 24  # stop asked by the process (deactivation, shutdown)
REASON_START_REQUESTED = 25  # start asked by the process (activation)
# Emergency, 30 to 39.
REASON_EMERGENCY = 30  # the emergency was raised
REASON_EMERGENCY_RELEASED = 31  # the emergency was released

REASON_NAMES = {
    REASON_NONE: 'NONE',
    REASON_ERROR_UNSPECIFIED: 'ERROR_UNSPECIFIED',
    REASON_EXCEPTION: 'EXCEPTION',
    REASON_NO_HANDLER: 'NO_HANDLER',
    REASON_ILLEGAL_TRANSITION: 'ILLEGAL_TRANSITION',
    REASON_TIMEOUT: 'TIMEOUT',
    REASON_CHANNEL_NOT_READY: 'CHANNEL_NOT_READY',
    REASON_NO_FEEDBACK: 'NO_FEEDBACK',
    REASON_FEEDBACK_LOST: 'FEEDBACK_LOST',
    REASON_IO_ERROR: 'IO_ERROR',
    REASON_LINK_NOT_OWNED: 'LINK_NOT_OWNED',
    REASON_RETRY: 'RETRY',
    REASON_RETRIES_EXHAUSTED: 'RETRIES_EXHAUSTED',
    REASON_RESTART_AFTER_FAILURE: 'RESTART_AFTER_FAILURE',
    REASON_OPERATOR_RESET: 'OPERATOR_RESET',
    REASON_STOP_REQUESTED: 'STOP_REQUESTED',
    REASON_START_REQUESTED: 'START_REQUESTED',
    REASON_EMERGENCY: 'EMERGENCY',
    REASON_EMERGENCY_RELEASED: 'EMERGENCY_RELEASED',
}


# ==========================================================================
# Correspondence with the ROS 2 lifecycle (managed nodes)
# ==========================================================================
def ros_lifecycle_state(state: int) -> str:
    """
    Return the ROS 2 lifecycle state that a Blackjack state corresponds to.

    The names are those of the managed-node design of ROS 2: the primary
    states unconfigured, inactive, active, finalized and the transition
    states configuring and errorprocessing. Our machines have more states
    than a managed node; every one of them falls into one lifecycle state.
    """
    if state == ST_INIT:
        return 'unconfigured'
    if state == ST_ERROR:
        return 'errorprocessing'
    if state == ST_FAILURE:
        return 'finalized'
    if state == ST_STOPPING:
        return 'deactivating'
    if state in (ST_EMERGENCY, ST_STOPPED):
        return 'inactive'
    if state < ST_IDLE:
        return 'configuring'
    return 'active'


# ==========================================================================
# Channel manager: one Linux serial port (TtyChannelManager)
# ==========================================================================
class TtyChannelStates:
    """States and transitions of TtyChannelManager."""

    RECEIVE = 30
    TRANSMIT = 40
    FLUSH = 50  # NYI
    RECONFIGURE = 60  # NYI
    SEND_BREAK = 70  # NYI
    LOOPBACK_TEST = 80  # NYI

    TRANSITIONS = {
        ST_SETUP: (ST_IDLE,),
        ST_IDLE: (RECEIVE, TRANSMIT, FLUSH, RECONFIGURE, SEND_BREAK, LOOPBACK_TEST),
        RECEIVE: (ST_IDLE,),
        TRANSMIT: (ST_IDLE,),
        FLUSH: (ST_IDLE,),
        RECONFIGURE: (ST_IDLE,),
        SEND_BREAK: (ST_IDLE,),
        LOOPBACK_TEST: (ST_IDLE,),
    }


# ==========================================================================
# Channel manager: Router Bridge of the VENTUNO Q (BridgeChannelManager)
# ==========================================================================
class BridgeChannelStates:
    """States and transitions of BridgeChannelManager."""

    WAIT_FOR_LINK = 15  # precondition: the router methods are free (another process owns them)
    RECEIVE = 30
    TRANSMIT = 40
    BRIDGE_RESTART = 50  # NYI

    TRANSITIONS = {
        ST_SETUP: (ST_IDLE, WAIT_FOR_LINK),
        WAIT_FOR_LINK: (ST_SETUP,),
        ST_IDLE: (RECEIVE, TRANSMIT, BRIDGE_RESTART),
        RECEIVE: (ST_IDLE,),
        TRANSMIT: (ST_IDLE,),
        BRIDGE_RESTART: (ST_IDLE,),
    }


# ==========================================================================
# Channel manager: WebUI brick, socket.io (WebUiChannelManager)
# ==========================================================================
class WebUiChannelStates:
    """States and transitions of WebUiChannelManager."""

    RECEIVE = 30
    TRANSMIT = 40
    CLIENT_LIST = 50  # NYI

    TRANSITIONS = {
        ST_SETUP: (ST_IDLE,),
        ST_IDLE: (RECEIVE, TRANSMIT, CLIENT_LIST),
        RECEIVE: (ST_IDLE,),
        TRANSMIT: (ST_IDLE,),
        CLIENT_LIST: (ST_IDLE,),
    }


# ==========================================================================
# Channel manager: standard input and output (StdioChannelManager)
# ==========================================================================
class StdioChannelStates:
    """States and transitions of StdioChannelManager."""

    RECEIVE = 30
    TRANSMIT = 40  # NYI

    TRANSITIONS = {
        ST_SETUP: (ST_IDLE,),
        ST_IDLE: (RECEIVE, TRANSMIT),
        RECEIVE: (ST_IDLE,),
        TRANSMIT: (ST_IDLE,),
    }


# ==========================================================================
# Machine: UGV02 driver board (Ugv02DriverBoard)
# ==========================================================================
class Ugv02DriverBoardStates:
    """States and transitions of Ugv02DriverBoard."""

    WAIT_FOR_CHANNEL_READY = 12
    CONFIGURE_LINK = 14
    WAIT_FOR_FIRST_FEEDBACK = 16
    SEND_COMMAND = 30  # entered by a call from IDLE or MOVING, returns there
    WAIT_FOR_REPLY = 40
    MOVING = 50  # the command in force is not zero and is being renewed
    LINK_LOST = 60  # no valid feedback: stop of the base, attempts to configure again
    BATTERY_LOCK = 65  # battery low: zero speed only, until the voltage is back
    IMU_CALIBRATION = 70  # NYI
    MOTOR_PID_CONFIG = 80  # NYI
    HEART_BEAT_CONFIG = 90  # NYI
    OLED_CONTROL = 100  # NYI
    LED_CONTROL = 110  # NYI
    GIMBAL_CONTROL = 120  # NYI
    MISSION_FILES = 130  # NYI
    WIFI_CONFIG = 140  # NYI
    BOARD_INFO = 150  # NYI
    BOARD_REBOOT = 160  # NYI

    TRANSITIONS = {
        ST_SETUP: (WAIT_FOR_CHANNEL_READY,),
        WAIT_FOR_CHANNEL_READY: (CONFIGURE_LINK,),
        CONFIGURE_LINK: (WAIT_FOR_FIRST_FEEDBACK,),
        WAIT_FOR_FIRST_FEEDBACK: (ST_IDLE,),
        ST_IDLE: (
            MOVING,
            SEND_COMMAND,
            LINK_LOST,
            BATTERY_LOCK,
            IMU_CALIBRATION,
            MOTOR_PID_CONFIG,
            HEART_BEAT_CONFIG,
            OLED_CONTROL,
            LED_CONTROL,
            GIMBAL_CONTROL,
            MISSION_FILES,
            WIFI_CONFIG,
            BOARD_INFO,
            BOARD_REBOOT,
        ),
        MOVING: (ST_IDLE, SEND_COMMAND, LINK_LOST, BATTERY_LOCK),
        LINK_LOST: (ST_IDLE,),
        BATTERY_LOCK: (ST_IDLE, LINK_LOST),
        SEND_COMMAND: (ST_IDLE, MOVING, WAIT_FOR_REPLY),
        WAIT_FOR_REPLY: (ST_IDLE, MOVING),
        IMU_CALIBRATION: (ST_IDLE,),
        MOTOR_PID_CONFIG: (ST_IDLE,),
        HEART_BEAT_CONFIG: (ST_IDLE,),
        OLED_CONTROL: (ST_IDLE,),
        LED_CONTROL: (ST_IDLE,),
        GIMBAL_CONTROL: (ST_IDLE,),
        MISSION_FILES: (ST_IDLE,),
        WIFI_CONFIG: (ST_IDLE,),
        BOARD_INFO: (ST_IDLE,),
        BOARD_REBOOT: (ST_IDLE,),
    }


# ==========================================================================
# Machine: microcontroller of the VENTUNO Q, seen from Linux (VentunoQMcu)
# ==========================================================================
class VentunoQMcuStates:
    """States and transitions of VentunoQMcu."""

    WAIT_FOR_CHANNEL_READY = 12
    WAIT_FOR_MCU_STATUS = 14
    SEND_COMMAND = 30
    USER_BUTTON_EVENTS = 40  # NYI
    RGB_LED_CONTROL = 50  # NYI
    SKETCH_VERSION_CHECK = 60  # NYI

    TRANSITIONS = {
        ST_SETUP: (WAIT_FOR_CHANNEL_READY,),
        WAIT_FOR_CHANNEL_READY: (WAIT_FOR_MCU_STATUS,),
        WAIT_FOR_MCU_STATUS: (ST_IDLE,),
        ST_IDLE: (SEND_COMMAND, USER_BUTTON_EVENTS, RGB_LED_CONTROL, SKETCH_VERSION_CHECK),
        SEND_COMMAND: (ST_IDLE,),
        USER_BUTTON_EVENTS: (ST_IDLE,),
        RGB_LED_CONTROL: (ST_IDLE,),
        SKETCH_VERSION_CHECK: (ST_IDLE,),
    }


# ==========================================================================
# Machine: operator's web console (WebConsole)
# ==========================================================================
class WebConsoleStates:
    """States and transitions of WebConsole."""

    WAIT_FOR_CHANNEL_READY = 12
    HANDLE_MESSAGE = 30
    PUSH_TELEMETRY = 40
    PUSH_STATE = 50
    PUSH_LOGS = 60
    ROS_MODE = 70  # leaving the link, on the way to mode ROS
    SESSION_RECORD = 80  # NYI

    TRANSITIONS = {
        ST_SETUP: (WAIT_FOR_CHANNEL_READY,),
        WAIT_FOR_CHANNEL_READY: (ST_IDLE,),
        ST_IDLE: (HANDLE_MESSAGE, PUSH_TELEMETRY, PUSH_STATE, PUSH_LOGS, ROS_MODE, SESSION_RECORD),
        HANDLE_MESSAGE: (ST_IDLE, ROS_MODE),
        PUSH_TELEMETRY: (ST_IDLE,),
        PUSH_STATE: (ST_IDLE,),
        PUSH_LOGS: (ST_IDLE,),
        ROS_MODE: (ST_IDLE,),
        SESSION_RECORD: (ST_IDLE,),
    }


# ==========================================================================
# Machine: operator's bench terminal (OperatorConsole)
# ==========================================================================
class OperatorConsoleStates:
    """States and transitions of OperatorConsole."""

    PRINT_TELEMETRY = 30
    LEAVE = 40
    SCRIPT_PLAYBACK = 50  # NYI
    SESSION_RECORD = 60  # NYI

    TRANSITIONS = {
        ST_SETUP: (ST_IDLE,),
        ST_IDLE: (PRINT_TELEMETRY, LEAVE, SCRIPT_PLAYBACK, SESSION_RECORD),
        PRINT_TELEMETRY: (ST_IDLE,),
        LEAVE: (),
        SCRIPT_PLAYBACK: (ST_IDLE,),
        SESSION_RECORD: (ST_IDLE,),
    }


# ==========================================================================
# Gamepad: a USB game controller that commands the rover (BJ-SRS-PAD)
# ==========================================================================
class GamepadStates:
    """States and transitions of Gamepad. IDLE is the disarmed state."""

    WAIT_FOR_DEVICE = 15  # precondition: the joystick device exists; looked for every 2 s
    ARMED = 50  # the left stick commands the rover

    TRANSITIONS = {
        ST_SETUP: (WAIT_FOR_DEVICE,),
        WAIT_FOR_DEVICE: (ST_IDLE,),
        ST_IDLE: (ARMED, WAIT_FOR_DEVICE),
        ARMED: (ST_IDLE, WAIT_FOR_DEVICE),
    }


# ==========================================================================
# Machine: a lamp of the board that flashes on request (BoardLamp)
# ==========================================================================
class BoardLampStates:
    """States and transitions of BoardLamp. IDLE is the lamp off, waiting."""

    LAMP_ON = 30  # half a period lit
    LAMP_OFF = 40  # half a period dark, then the next flash or IDLE

    TRANSITIONS = {
        ST_SETUP: (ST_IDLE,),
        ST_IDLE: (LAMP_ON,),
        LAMP_ON: (LAMP_OFF, ST_IDLE),
        LAMP_OFF: (LAMP_ON, ST_IDLE),
    }


# ==========================================================================
# Sketch machine: UART to the rover base (bj::UartRelay)
# ==========================================================================
class UartRelayStates:
    """States and transitions of the sketch machine UartRelay."""

    SKETCH = True  # exported to bj_states.hpp
    RECEIVE = 30
    TRANSMIT = 40
    BAUD_CHANGE = 50  # NYI
    LOOPBACK_TEST = 60  # NYI

    TRANSITIONS = {
        ST_SETUP: (ST_IDLE,),
        ST_IDLE: (RECEIVE, TRANSMIT, BAUD_CHANGE, LOOPBACK_TEST),
        RECEIVE: (ST_IDLE,),
        TRANSMIT: (ST_IDLE,),
        BAUD_CHANGE: (ST_IDLE,),
        LOOPBACK_TEST: (ST_IDLE,),
    }


# ==========================================================================
# Sketch machine: LED matrix animations (bj::MatrixShow)
# ==========================================================================
class MatrixShowStates:
    """States and transitions of the sketch machine MatrixShow."""

    SKETCH = True  # exported to bj_states.hpp
    WAIT_FOR_LINUX = 15
    RENDER = 30
    TEXT_SCROLL = 40  # NYI
    BOOT_LOGO_REPLAY = 50  # NYI
    FRAME_FROM_LINUX = 60  # NYI

    TRANSITIONS = {
        ST_SETUP: (WAIT_FOR_LINUX,),
        WAIT_FOR_LINUX: (ST_IDLE,),
        ST_IDLE: (RENDER, TEXT_SCROLL, BOOT_LOGO_REPLAY, FRAME_FROM_LINUX),
        RENDER: (ST_IDLE,),
        TEXT_SCROLL: (ST_IDLE,),
        BOOT_LOGO_REPLAY: (ST_IDLE,),
        FRAME_FROM_LINUX: (ST_IDLE,),
    }


# ==========================================================================
# Sketch machine: Router Bridge to Linux (bj::BridgeLink)
# ==========================================================================
class BridgeLinkStates:
    """States and transitions of the sketch machine BridgeLink."""

    SKETCH = True  # exported to bj_states.hpp
    WAIT_FOR_LINUX = 15
    GUARD_BASE = 25
    FORWARD_TO_LINUX = 30
    FILTER_LINE = 35
    RUN_COMMAND = 40
    SEND_STATUS = 50
    SEND_LOG = 55
    BRIDGE_RECOVERY = 60  # NYI

    TRANSITIONS = {
        ST_SETUP: (WAIT_FOR_LINUX,),
        WAIT_FOR_LINUX: (ST_IDLE,),
        ST_IDLE: (
            GUARD_BASE,
            FORWARD_TO_LINUX,
            FILTER_LINE,
            RUN_COMMAND,
            SEND_STATUS,
            SEND_LOG,
            BRIDGE_RECOVERY,
        ),
        GUARD_BASE: (ST_IDLE,),
        FORWARD_TO_LINUX: (ST_IDLE,),
        FILTER_LINE: (ST_IDLE,),
        RUN_COMMAND: (ST_IDLE,),
        SEND_STATUS: (ST_IDLE,),
        SEND_LOG: (ST_IDLE,),
        BRIDGE_RECOVERY: (ST_IDLE,),
    }


# ==========================================================================
# Simulated link: router, sketch and base on a host with no rover (SimLink)
# ==========================================================================
class SimLinkStates:
    """States and transitions of SimLink."""

    TRANSITIONS: dict[int, tuple[int, ...]] = {
        ST_SETUP: (ST_IDLE,),
    }


ALL_MACHINES = (
    TtyChannelStates,
    BridgeChannelStates,
    WebUiChannelStates,
    StdioChannelStates,
    Ugv02DriverBoardStates,
    VentunoQMcuStates,
    WebConsoleStates,
    OperatorConsoleStates,
    UartRelayStates,
    MatrixShowStates,
    BridgeLinkStates,
    SimLinkStates,
)
