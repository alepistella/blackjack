// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in of the microsecond clock.

#ifndef BLACKJACK_BASE_FW__TEST__HOST__STUBS__ESP_TIMER_H_
#define BLACKJACK_BASE_FW__TEST__HOST__STUBS__ESP_TIMER_H_

#include "Arduino.h"

inline int64_t esp_timer_get_time()
{
  return stubBoard().now_us;
}

#endif  // BLACKJACK_BASE_FW__TEST__HOST__STUBS__ESP_TIMER_H_
