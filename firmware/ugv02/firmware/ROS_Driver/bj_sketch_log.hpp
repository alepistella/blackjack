// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Log of the Blackjack machines of the base firmware: kept in memory, never printed.
/**
 * The serial port of the base is its protocol channel: a log line on it
 * would be a line the reference does not send (BJ-FRS-001, CMP-001 and
 * CMP-005). The last note of the machines is kept here and can be read by
 * the code; nothing is sent. Deviation from rule R13, recorded.
 */

#ifndef BLACKJACK_BASE_FW__BJ_SKETCH_LOG_HPP_
#define BLACKJACK_BASE_FW__BJ_SKETCH_LOG_HPP_

#include <Arduino.h>

namespace bj
{

/// One note of a machine.
struct LogNote
{
  uint32_t time_ms;
  const char * module;
  uint32_t state;
  const char * message;
};

/// Keep a note. The texts must be string literals: only the pointers are kept.
/// \param[in] module name of the machine that writes.
/// \param[in] state state number of that machine.
/// \param[in] message text.
void logNote(const char * module, uint32_t state, const char * message);

/// \return the last note kept.
const LogNote & lastLogNote();

/// \return number of notes since power-on.
uint32_t logNoteCount();

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_SKETCH_LOG_HPP_
