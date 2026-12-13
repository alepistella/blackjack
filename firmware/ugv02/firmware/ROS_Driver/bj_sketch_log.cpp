// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

#include "bj_sketch_log.hpp"

namespace bj
{

namespace
{
LogNote last_note = {0, "", 0, ""};
uint32_t note_count = 0;
}  // namespace

void logNote(const char * module, uint32_t state, const char * message)
{
  last_note.time_ms = millis();
  last_note.module = module;
  last_note.state = state;
  last_note.message = message;
  note_count++;
}

const LogNote & lastLogNote()
{
  return last_note;
}

uint32_t logNoteCount()
{
  return note_count;
}

}  // namespace bj
