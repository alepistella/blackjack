// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Log of the sketch, delivered to the application log on Linux.

#ifndef BLACKJACK_CONSOLE__BJ_SKETCH_LOG_HPP_
#define BLACKJACK_CONSOLE__BJ_SKETCH_LOG_HPP_

#include <Arduino.h>

#include "bj_line_queue.hpp"

namespace bj
{

/// Number of slots of the log queue.
constexpr uint8_t SKETCH_LOG_SLOTS = 12;

/// Queue of the log lines that wait for the Bridge.
/**
 * Written from setup() and loop() only, read by BridgeLink.
 * \return the one queue of the sketch.
 */
LineQueue<SKETCH_LOG_SLOTS> & sketchLog();

/// Write one log line.
/**
 * Rule D-109: a line is written before every library call that waits. The
 * line is stamped at once with the clock of the microcontroller and kept
 * until the Bridge is up. On Linux it enters the application log as module
 * `<namespace>/SKETCH-<module>`.
 *
 * \param[in] module name of the machine that writes.
 * \param[in] state state number of that machine.
 * \param[in] message text; it must not contain a double quote.
 */
void logNote(const char * module, uint32_t state, const char * message);

}  // namespace bj

#endif  // BLACKJACK_CONSOLE__BJ_SKETCH_LOG_HPP_
