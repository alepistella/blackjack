// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief States, transitions and reasons of the Blackjack machines of the base firmware.
/**
 * The common part (standard states, reasons, struct Transition) is a copy of
 * the header of the sketch of the Arduino VENTUNO Q, generated there from
 * core/bj_states.py (rule R17). The machines of the base firmware are written
 * here by hand: they are not in that file yet. To be moved there if the lead
 * of the project agrees (deviation from R17, recorded).
 */

#ifndef BLACKJACK_BASE_FW__BJ_STATES_HPP_
#define BLACKJACK_BASE_FW__BJ_STATES_HPP_

#include <stdint.h>

namespace bj
{

/// Shutdown and release: the machine returns to a clean state.
constexpr uint32_t ST_INIT = 0;
/// Resources are initialised.
constexpr uint32_t ST_SETUP = 10;
/// Ready for normal operation.
constexpr uint32_t ST_IDLE = 20;
/// Emergency in force: the machine does its emergency action.
constexpr uint32_t ST_EMERGENCY = 9000;
/// Retries exhausted: stopped until the restart time, if the machine has one.
constexpr uint32_t ST_FAILURE = 10000;
/// Shared error state: count the error, wait, retry from INIT.
constexpr uint32_t ST_ERROR = 99999;
/// Default attempts to restart from INIT after an error.
constexpr uint8_t MAX_RETRIES = 3;
/// Default wait in ERROR before INIT is tried again, in milliseconds.
constexpr uint32_t RETRY_INTERVAL_MS = 2000;

// Reasons of a state change.
constexpr uint16_t REASON_NONE = 0;
constexpr uint16_t REASON_ERROR_UNSPECIFIED = 1;
constexpr uint16_t REASON_EXCEPTION = 2;
constexpr uint16_t REASON_NO_HANDLER = 3;
constexpr uint16_t REASON_ILLEGAL_TRANSITION = 4;
constexpr uint16_t REASON_TIMEOUT = 5;
constexpr uint16_t REASON_CHANNEL_NOT_READY = 6;
constexpr uint16_t REASON_NO_FEEDBACK = 7;
constexpr uint16_t REASON_FEEDBACK_LOST = 8;
constexpr uint16_t REASON_IO_ERROR = 9;
constexpr uint16_t REASON_RETRY = 20;
constexpr uint16_t REASON_RETRIES_EXHAUSTED = 21;
constexpr uint16_t REASON_RESTART_AFTER_FAILURE = 22;
constexpr uint16_t REASON_OPERATOR_RESET = 23;
constexpr uint16_t REASON_EMERGENCY = 30;
constexpr uint16_t REASON_EMERGENCY_RELEASED = 31;

/// One transition that a machine may make.
struct Transition
{
  uint32_t from;
  uint32_t to;
};

/// States and transitions of the machine PowerMonitor (supply monitor of the driver board).
struct PowerMonitorStates
{
  enum : uint32_t
  {
    READ_SHUNT = 30,
    READ_BUS = 40,
  };
};

// clang-format off
constexpr Transition POWER_MONITOR_TRANSITIONS[] = {
  {10, 20}, {20, 30}, {30, 40}, {40, 20},
};
// clang-format on
constexpr uint8_t POWER_MONITOR_TRANSITION_COUNT = 4;

/// States and transitions of the machine Battery (state of charge of the battery).
/**
 * IDLE: at rest, the charge is looked for. Every motion leads to DISCHARGE
 * (BJ-FAD-001, 3.5).
 */
struct BatteryStates
{
  enum : uint32_t
  {
    DISCHARGE = 30,
    COOLDOWN = 40,
    CHARGE = 50,
  };
};

// clang-format off
constexpr Transition BATTERY_TRANSITIONS[] = {
  {10, 40}, {40, 20}, {40, 30}, {20, 30}, {20, 50}, {50, 20}, {50, 30}, {30, 40},
};
// clang-format on
constexpr uint8_t BATTERY_TRANSITION_COUNT = 8;

/// States and transitions of the machine Heading (heading hold with the rate gyro).
/**
 * IDLE: at rest, the zero of the gyro is measured. HOLD: straight command,
 * the heading is kept. FREE: moving with no hold. SAVE: the table is written
 * to the flash, at rest (BJ-FAD-001, 3.4.5).
 */
struct HeadingStates
{
  enum : uint32_t
  {
    HOLD = 30,
    FREE = 40,
    SAVE = 50,
  };
};

// clang-format off
constexpr Transition HEADING_TRANSITIONS[] = {
  {10, 20}, {20, 30}, {20, 40}, {20, 50}, {30, 20}, {30, 40}, {40, 30}, {40, 20}, {50, 20},
};
// clang-format on
constexpr uint8_t HEADING_TRANSITION_COUNT = 9;

/// States and transitions of the machine DisplayTurn (display of the driver board).
struct DisplayTurnStates
{
  enum : uint32_t
  {
    COMPOSE = 30,
    SEND_ADDRESS = 40,
    SEND_DATA = 50,
  };
};

// clang-format off
constexpr Transition DISPLAY_TURN_TRANSITIONS[] = {
  {10, 20}, {20, 30}, {30, 40}, {40, 50}, {50, 40}, {50, 20},
};
// clang-format on
constexpr uint8_t DISPLAY_TURN_TRANSITION_COUNT = 6;

/// States and transitions of the machine EdgeCapture (capture unit of the processor).
// clang-format off
constexpr Transition EDGE_CAPTURE_TRANSITIONS[] = {
  {10, 20},
};
// clang-format on
constexpr uint8_t EDGE_CAPTURE_TRANSITION_COUNT = 1;

/// States and transitions of the machine MotionSampler (speeds and regulator of the two sides).
/**
 * The machine has one state per input of the regulator (R21): IDLE is the
 * reference input, WINDOWED, PERIOD and MAPPED the new ones. The input itself
 * is a setting chosen by command 151 and kept through an emergency or an
 * error: the machine that starts again enters the state of its input (SPD-004).
 */
struct MotionSamplerStates
{
  enum : uint32_t
  {
    WINDOWED = 30,
    PERIOD = 40,
    MAPPED = 50,
  };
};

// clang-format off
constexpr Transition MOTION_SAMPLER_TRANSITIONS[] = {
  {10, 20}, {20, 30}, {20, 40}, {30, 20}, {30, 40}, {40, 20}, {40, 30},
  {20, 50}, {50, 20}, {30, 50}, {50, 30}, {40, 50}, {50, 40},
  // After an emergency or an error the machine starts again in the state of its input.
  {10, 30}, {10, 40}, {10, 50},
};
// clang-format on
constexpr uint8_t MOTION_SAMPLER_TRANSITION_COUNT = 16;

/// States and transitions of the machine Diagnostics (recording of the events of the capture).
/**
 * IDLE is normal operation. Every other state goes back to IDLE by command
 * or when the keepalive of the host is lost (BJ-FAD-001, 3.3).
 */
struct DiagnosticsStates
{
  enum : uint32_t
  {
    RECORDING = 30,
    HOLDING = 40,
    DUMPING = 50,
    TIMING = 60,
  };
};

// clang-format off
constexpr Transition DIAGNOSTICS_TRANSITIONS[] = {
  {10, 20}, {20, 30}, {30, 40}, {30, 20}, {40, 30}, {40, 50}, {40, 20}, {50, 40}, {50, 20},
  {20, 60}, {60, 20},
};
// clang-format on
constexpr uint8_t DIAGNOSTICS_TRANSITION_COUNT = 11;

/// States and transitions of the machine Calibrator (calibration cycle out and back).
/**
 * IDLE is normal operation. A cycle goes through PREPARE, OUT, REST_OUT,
 * BACK and REST_BACK and is back in IDLE; every state of a cycle can go to
 * ABORT, which stops the wheels and goes to IDLE (BJ-FAD-001, 3.4.7).
 */
struct CalibratorStates
{
  enum : uint32_t
  {
    PREPARE = 30,
    OUT = 40,
    REST_OUT = 50,
    BACK = 60,
    REST_BACK = 70,
    ABORT = 80,
  };
};

// clang-format off
constexpr Transition CALIBRATOR_TRANSITIONS[] = {
  {10, 20}, {20, 30}, {30, 40}, {40, 50}, {50, 60}, {60, 70}, {70, 20},
  {30, 80}, {40, 80}, {50, 80}, {60, 80}, {70, 80}, {80, 20},
};
// clang-format on
constexpr uint8_t CALIBRATOR_TRANSITION_COUNT = 13;

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_STATES_HPP_
