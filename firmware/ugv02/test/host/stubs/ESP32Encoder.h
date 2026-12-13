// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in of the encoder library: a count the test sets.

#ifndef BLACKJACK_BASE_FW__TEST__HOST__STUBS__ESP32ENCODER_H_
#define BLACKJACK_BASE_FW__TEST__HOST__STUBS__ESP32ENCODER_H_

#include <cstdint>

class ESP32Encoder
{
public:
  int64_t count = 0;
  int64_t getCount() const
  {
    return count;
  }
};

#endif  // BLACKJACK_BASE_FW__TEST__HOST__STUBS__ESP32ENCODER_H_
