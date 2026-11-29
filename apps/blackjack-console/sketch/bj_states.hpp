// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

// GENERATED FILE - do not edit.
// Source: ros2_ws/src/blackjack_base/blackjack_base/core/bj_states.py
// Tool: ros2_ws/src/blackjack_base/tools/export_states_header.py

/// \file
/// \brief States, transitions and reasons of the sketch machines (D-111, D-118).

#ifndef BLACKJACK_CONSOLE__BJ_STATES_HPP_
#define BLACKJACK_CONSOLE__BJ_STATES_HPP_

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
constexpr uint16_t REASON_LINK_NOT_OWNED = 10;
constexpr uint16_t REASON_RETRY = 20;
constexpr uint16_t REASON_RETRIES_EXHAUSTED = 21;
constexpr uint16_t REASON_RESTART_AFTER_FAILURE = 22;
constexpr uint16_t REASON_OPERATOR_RESET = 23;
constexpr uint16_t REASON_STOP_REQUESTED = 24;
constexpr uint16_t REASON_START_REQUESTED = 25;
constexpr uint16_t REASON_EMERGENCY = 30;
constexpr uint16_t REASON_EMERGENCY_RELEASED = 31;

/// One transition that a machine may make.
struct Transition
{
  uint32_t from;
  uint32_t to;
};

/// States and transitions of the sketch machine UartRelay.
struct UartRelayStates
{
  enum : uint32_t
  {
    RECEIVE = 30,
    TRANSMIT = 40,
    BAUD_CHANGE = 50,
    LOOPBACK_TEST = 60,
  };
};

// clang-format off
constexpr Transition UART_RELAY_TRANSITIONS[] = {
  {10, 20}, {20, 30}, {20, 40}, {20, 50}, {20, 60}, {30, 20},
  {40, 20}, {50, 20}, {60, 20},
};
// clang-format on
constexpr uint8_t UART_RELAY_TRANSITION_COUNT = 9;

/// States and transitions of the sketch machine MatrixShow.
struct MatrixShowStates
{
  enum : uint32_t
  {
    WAIT_FOR_LINUX = 15,
    RENDER = 30,
    TEXT_SCROLL = 40,
    BOOT_LOGO_REPLAY = 50,
    FRAME_FROM_LINUX = 60,
  };
};

// clang-format off
constexpr Transition MATRIX_SHOW_TRANSITIONS[] = {
  {10, 15}, {15, 20}, {20, 30}, {20, 40}, {20, 50}, {20, 60},
  {30, 20}, {40, 20}, {50, 20}, {60, 20},
};
// clang-format on
constexpr uint8_t MATRIX_SHOW_TRANSITION_COUNT = 10;

/// States and transitions of the sketch machine BridgeLink.
struct BridgeLinkStates
{
  enum : uint32_t
  {
    WAIT_FOR_LINUX = 15,
    GUARD_BASE = 25,
    FORWARD_TO_LINUX = 30,
    FILTER_LINE = 35,
    RUN_COMMAND = 40,
    SEND_STATUS = 50,
    SEND_LOG = 55,
    BRIDGE_RECOVERY = 60,
  };
};

// clang-format off
constexpr Transition BRIDGE_LINK_TRANSITIONS[] = {
  {10, 15}, {15, 20}, {20, 25}, {20, 30}, {20, 35}, {20, 40},
  {20, 50}, {20, 55}, {20, 60}, {25, 20}, {30, 20}, {35, 20},
  {40, 20}, {50, 20}, {55, 20}, {60, 20},
};
// clang-format on
constexpr uint8_t BRIDGE_LINK_TRANSITION_COUNT = 16;

}  // namespace bj

#endif  // BLACKJACK_CONSOLE__BJ_STATES_HPP_
