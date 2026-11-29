// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in for the LED matrix library: it records the frames drawn.

#ifndef BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_LED_MATRIX_H_
#define BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_LED_MATRIX_H_

#include <stdint.h>

#include <vector>

#include "Arduino.h"

namespace host
{

/// One frame drawn on the matrix: when, and the levels of its LEDs in short.
struct DrawnFrame
{
  uint32_t at_ms;    ///< time of the clock of the microcontroller
  uint32_t sum;      ///< sum of the levels of all the LEDs
  uint8_t lowest;    ///< lowest level in the frame
  uint8_t highest;   ///< highest level in the frame
};

/// Every frame drawn since the test cleared the record.
inline std::vector<DrawnFrame> drawn;

}  // namespace host

class Arduino_LED_Matrix
{
public:
  void begin() {}
  void setGrayscaleBits(int) {}
  template<typename Frame>
  void draw(const Frame & frame)
  {
    host::DrawnFrame one = {host::now_ms, 0U, 255U, 0U};
    for (const uint8_t level : frame) {
      one.sum += level;
      one.lowest = level < one.lowest ? level : one.lowest;
      one.highest = level > one.highest ? level : one.highest;
    }
    host::drawn.push_back(one);
    frames++;
  }

  uint32_t frames = 0;
};

#endif  // BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_LED_MATRIX_H_
