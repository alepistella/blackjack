// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

#include "Arduino.h"
#include "Arduino_RouterBridge.h"

HostSerial Serial1;
HostBridge Bridge;

namespace host
{
uint32_t now_ms = 0;
}  // namespace host

long random(long low, long high)  // NOLINT(runtime/int)
{
  static uint32_t seed = 12345U;
  seed = seed * 1103515245U + 12345U;
  const long span = high - low;  // NOLINT(runtime/int)
  return span > 0 ? low + static_cast<long>((seed >> 8) % static_cast<uint32_t>(span)) : low;  // NOLINT
}
