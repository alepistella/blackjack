// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

#include "bj_sketch_log.hpp"

namespace bj
{

LineQueue<SKETCH_LOG_SLOTS> & sketchLog()
{
  static LineQueue<SKETCH_LOG_SLOTS> queue;
  return queue;
}

void logNote(const char * module, uint32_t state, const char * message)
{
  String line = "{\"log\":\"";
  line += message;
  line += "\",\"mod\":\"";
  line += module;
  line += "\",\"st\":";
  line += String(state);
  line += ",\"ms\":";
  line += String(millis());
  line += "}";
  sketchLog().push(line);
}

}  // namespace bj
