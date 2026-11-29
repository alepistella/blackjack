// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in for the Arduino core, to build and run the sketch on a host.
/**
 * Only what the sketch uses is here, with the behaviour the sketch relies on.
 * The clock, the serial port, the Bridge and the LED matrix are objects that
 * a test drives and reads: time moves only when the test moves it.
 */

#ifndef BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_H_
#define BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_H_

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include <string>

/// The text class of the Arduino core, on top of std::string.
class String
{
public:
  String() {}
  String(const char * text)  // NOLINT(runtime/explicit) as in the Arduino core
  : text_(text)
  {
  }
  explicit String(char c)
  : text_(1, c)
  {
  }
  explicit String(int value)
  : text_(std::to_string(value))
  {
  }
  explicit String(unsigned int value)
  : text_(std::to_string(value))
  {
  }
  explicit String(long value)  // NOLINT(runtime/int) overloads of the core
  : text_(std::to_string(value))
  {
  }
  explicit String(unsigned long value)  // NOLINT(runtime/int)
  : text_(std::to_string(value))
  {
  }

  String & operator+=(const String & other)
  {
    text_ += other.text_;
    return *this;
  }
  String & operator+=(const char * other)
  {
    text_ += other;
    return *this;
  }
  String & operator+=(char c)
  {
    text_ += c;
    return *this;
  }
  bool operator==(const String & other) const {return text_ == other.text_;}
  bool operator==(const char * other) const {return text_ == other;}
  bool operator!=(const String & other) const {return text_ != other.text_;}
  bool operator!=(const char * other) const {return text_ != other;}
  char operator[](unsigned int index) const {return index < text_.size() ? text_[index] : '\0';}

  unsigned int length() const {return static_cast<unsigned int>(text_.size());}
  const char * c_str() const {return text_.c_str();}
  void reserve(unsigned int size) {text_.reserve(size);}
  bool startsWith(const String & prefix) const {return text_.rfind(prefix.text_, 0) == 0;}
  String substring(unsigned int from) const
  {
    return String(from < text_.size() ? text_.substr(from).c_str() : "");
  }
  long toInt() const {return strtol(text_.c_str(), nullptr, 10);}  // NOLINT(runtime/int)
  void trim()
  {
    const char blanks[] = " \t\r\n";
    const size_t first = text_.find_first_not_of(blanks);
    const size_t last = text_.find_last_not_of(blanks);
    text_ = first == std::string::npos ? "" : text_.substr(first, last - first + 1);
  }

private:
  std::string text_;
};

/// The serial port of the header, as a test sees it.
class HostSerial
{
public:
  void begin(unsigned long) {open = true;}  // NOLINT(runtime/int)
  void end() {open = false;}
  int available() const {return static_cast<int>(from_base.size());}
  int read()
  {
    if (from_base.empty()) {
      return -1;
    }
    const char c = from_base[0];
    from_base.erase(0, 1);
    return static_cast<unsigned char>(c);
  }
  int availableForWrite() const {return room;}
  size_t write(uint8_t byte)
  {
    to_base += static_cast<char>(byte);
    return 1;
  }

  bool open = false;
  int room = 64;          ///< bytes the port takes in one pass
  std::string from_base;  ///< bytes that wait to be read by the sketch
  std::string to_base;    ///< bytes the sketch wrote
};

extern HostSerial Serial1;

namespace host
{
extern uint32_t now_ms;  ///< the clock of the microcontroller
}  // namespace host

inline uint32_t millis()
{
  return host::now_ms;
}

/// Not random on the host: a test must give the same result every time.
long random(long low, long high);  // NOLINT(runtime/int)

#endif  // BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_H_
