// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in of the Arduino core for the tests of the machines on the host.

#ifndef BLACKJACK_BASE_FW__TEST__HOST__STUBS__ARDUINO_H_
#define BLACKJACK_BASE_FW__TEST__HOST__STUBS__ARDUINO_H_

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#define PROGMEM
#define IRAM_ATTR
#define portMUX_INITIALIZER_UNLOCKED 0
#define portENTER_CRITICAL(lock) (void)(lock)
#define portEXIT_CRITICAL(lock) (void)(lock)
#define portENTER_CRITICAL_ISR(lock) (void)(lock)
#define portEXIT_CRITICAL_ISR(lock) (void)(lock)

typedef int portMUX_TYPE;
typedef uint8_t byte;
typedef std::string String;

/// What the test sets and reads of the stand-in board.
struct StubBoard
{
  uint32_t now_ms = 0;
  int64_t now_us = 0;
  /// Time that one print on the serial port takes, added to the time of the board.
  int64_t print_us = 0;
  std::vector<std::string> serial_lines;
};

inline StubBoard & stubBoard()
{
  static StubBoard board;
  return board;
}

/// Wait of the Arduino core: the time of the stand-in board goes on by as much.
inline void delay(uint32_t milliseconds)
{
  stubBoard().now_ms += milliseconds;
  stubBoard().now_us += static_cast<int64_t>(milliseconds) * 1000;
}

inline uint32_t millis()
{
  return stubBoard().now_ms;
}

/// Serial port that keeps the lines printed.
struct StubSerial
{
  void println(const char * text)
  {
    stubBoard().serial_lines.push_back(text);
    stubBoard().now_us += stubBoard().print_us;
  }
};

inline StubSerial Serial;

#endif  // BLACKJACK_BASE_FW__TEST__HOST__STUBS__ARDUINO_H_
