// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

#include "safety_gate.hpp"

namespace bj
{

namespace
{

/// Reader of one JSON object, as strict as the grammar: what it does not
/// understand makes the line invalid, it is never guessed.
class Reader
{
public:
  explicit Reader(const char * text)
  : at_(text)
  {
  }

  /// Read the whole line. \return false when it is not one JSON object.
  bool object(ParsedLine & line)
  {
    space();
    if (!take('{')) {
      return false;
    }
    space();
    if (*at_ == '}') {
      return false;  // an empty object has no type
    }
    do {
      space();
      if (!member()) {
        return false;
      }
      space();
    } while (take(','));
    if (!take('}')) {
      return false;
    }
    space();
    if (*at_ != '\0' || !has_type_) {
      return false;
    }
    line.type = type_;
    line.linear = linear_;
    line.angular = angular_;
    return true;
  }

  /// \return true when both speeds of a velocity line were read.
  bool hasSpeeds() const
  {
    return has_linear_ && has_angular_;
  }

private:
  void space()
  {
    while (*at_ == ' ' || *at_ == '\t' || *at_ == '\r' || *at_ == '\n') {
      at_++;
    }
  }

  bool take(char wanted)
  {
    if (*at_ != wanted) {
      return false;
    }
    at_++;
    return true;
  }

  static bool isDigit(char c)
  {
    return c >= '0' && c <= '9';
  }

  /// One member: a name, a colon, a value. The three names of interest are
  /// kept when their value is a number, and refused when they come twice.
  bool member()
  {
    const char * name = at_ + 1;
    if (!text()) {
      return false;
    }
    const bool one_char = (at_ - name) == 2;  // the name and its closing quote
    const char key = one_char ? *name : '\0';
    space();
    if (!take(':')) {
      return false;
    }
    space();
    if (key == 'T') {
      if (has_type_ || !whole(type_)) {
        return false;
      }
      has_type_ = true;
      return true;
    }
    if (key == 'X' && (*at_ == '-' || isDigit(*at_))) {
      if (has_linear_) {
        return false;
      }
      has_linear_ = true;
      return number(linear_);
    }
    if (key == 'Z' && (*at_ == '-' || isDigit(*at_))) {
      if (has_angular_) {
        return false;
      }
      has_angular_ = true;
      return number(angular_);
    }
    return value(0);
  }

  /// A text between quotes; a backslash takes the character after it.
  bool text()
  {
    if (!take('"')) {
      return false;
    }
    while (*at_ != '"') {
      if (*at_ == '\\') {
        at_++;
      }
      if (*at_ == '\0') {
        return false;
      }
      at_++;
    }
    at_++;
    return true;
  }

  /// Any value, skipped. Lists and objects are followed to their end.
  bool value(uint8_t depth)
  {
    if (depth > MAX_DEPTH) {
      return false;
    }
    if (*at_ == '"') {
      return text();
    }
    if (*at_ == '-' || isDigit(*at_)) {
      double unused = 0.0;
      return number(unused);
    }
    if (*at_ == '[' || *at_ == '{') {
      return group(depth);
    }
    return word("true") || word("false") || word("null");
  }

  /// A list or an object inside the line: its content is skipped.
  bool group(uint8_t depth)
  {
    const bool is_object = *at_ == '{';
    const char close = is_object ? '}' : ']';
    at_++;
    space();
    if (take(close)) {
      return true;
    }
    do {
      space();
      if (is_object) {
        if (!text()) {
          return false;
        }
        space();
        if (!take(':')) {
          return false;
        }
        space();
      }
      if (!value(static_cast<uint8_t>(depth + 1))) {
        return false;
      }
      space();
    } while (take(','));
    return take(close);
  }

  bool word(const char * wanted)
  {
    const char * at = at_;
    while (*wanted != '\0') {
      if (*at != *wanted) {
        return false;
      }
      at++;
      wanted++;
    }
    at_ = at;
    return true;
  }

  /// A whole number that fits 32 bits, with no fraction and no exponent.
  bool whole(int32_t & result)
  {
    const bool negative = take('-');
    if (!isDigit(*at_) || (*at_ == '0' && isDigit(at_[1]))) {
      return false;
    }
    int64_t total = 0;
    uint8_t digits = 0;
    while (isDigit(*at_)) {
      total = total * 10 + (*at_ - '0');
      at_++;
      digits++;
      if (digits > 9) {
        return false;
      }
    }
    if (*at_ == '.' || *at_ == 'e' || *at_ == 'E') {
      return false;
    }
    result = static_cast<int32_t>(negative ? -total : total);
    return true;
  }

  /// A number as JSON writes it: sign, digits, fraction, exponent.
  bool number(double & result)
  {
    const bool negative = take('-');
    if (!isDigit(*at_) || (*at_ == '0' && isDigit(at_[1]))) {
      return false;
    }
    double total = 0.0;
    int32_t exponent = 0;
    while (isDigit(*at_)) {
      total = total * 10.0 + (*at_ - '0');
      at_++;
    }
    if (take('.')) {
      if (!isDigit(*at_)) {
        return false;
      }
      while (isDigit(*at_)) {
        total = total * 10.0 + (*at_ - '0');
        exponent--;
        at_++;
      }
    }
    if (*at_ == 'e' || *at_ == 'E') {
      at_++;
      const bool down = *at_ == '-';
      if (*at_ == '-' || *at_ == '+') {
        at_++;
      }
      if (!isDigit(*at_)) {
        return false;
      }
      int32_t written = 0;
      while (isDigit(*at_)) {
        written = written < 2 * MAX_EXPONENT ? written * 10 + (*at_ - '0') : written;
        at_++;
      }
      exponent += down ? -written : written;
    }
    // Beyond these powers the result is zero or infinite anyway.
    exponent = exponent > MAX_EXPONENT ? MAX_EXPONENT : exponent;
    exponent = exponent < -MAX_EXPONENT ? -MAX_EXPONENT : exponent;
    for (; exponent > 0; exponent--) {
      total *= 10.0;
    }
    for (; exponent < 0; exponent++) {
      total /= 10.0;
    }
    result = negative ? -total : total;
    return true;
  }

  static constexpr uint8_t MAX_DEPTH = 4;
  static constexpr int32_t MAX_EXPONENT = 400;

  const char * at_;
  int32_t type_ = -1;
  double linear_ = 0.0;
  double angular_ = 0.0;
  bool has_type_ = false;
  bool has_linear_ = false;
  bool has_angular_ = false;
};

LineKind kindOf(int32_t type)
{
  switch (type) {
    case 13:
      return LineKind::VELOCITY;
    case 0:
      return LineKind::STOP;
    case 999:
      return LineKind::STOP_RESET;
    case 126:
    case 131:
    case 142:
    case 143:
      return LineKind::SETUP;
    case 1:
    case 11:
      return LineKind::FORBIDDEN;
    default:
      return LineKind::OTHER;
  }
}

/// Thousandths of a value, rounded to the nearest. The value is inside the limits.
int32_t thousandths(double value)
{
  return static_cast<int32_t>(value * 1000.0 + (value < 0.0 ? -0.5 : 0.5));
}

double limited(double value, double limit)
{
  if (value > limit) {
    return limit;
  }
  if (value < -limit) {
    return -limit;
  }
  return value;
}

/// Append text to a buffer. \return the new end, or nullptr when it does not fit.
char * append(char * at, const char * end, const char * text)
{
  while (*text != '\0') {
    if (at == nullptr || at >= end) {
      return nullptr;
    }
    *at++ = *text++;
  }
  return at;
}

/// Append thousandths as a number with three decimals.
char * appendThousandths(char * at, const char * end, int32_t value)
{
  char digits[16];
  uint8_t count = 0;
  uint32_t rest = static_cast<uint32_t>(value < 0 ? -value : value);
  do {
    digits[count++] = static_cast<char>('0' + rest % 10U);
    rest /= 10U;
  } while (rest != 0U || count < 4U);
  char text[20];
  uint8_t length = 0;
  if (value < 0) {
    text[length++] = '-';
  }
  while (count > 0U) {
    if (count == 3U) {
      text[length++] = '.';
    }
    text[length++] = digits[--count];
  }
  text[length] = '\0';
  return append(at, end, text);
}

}  // namespace

const char SafetyGate::ZERO_SPEED_LINE[] = "{\"T\":13,\"X\":0.000,\"Z\":0.000}";

ParsedLine parseLine(const char * line)
{
  ParsedLine parsed;
  Reader reader(line);
  if (!reader.object(parsed)) {
    return ParsedLine();
  }
  parsed.kind = kindOf(parsed.type);
  if (parsed.kind == LineKind::VELOCITY && !reader.hasSpeeds()) {
    return ParsedLine();
  }
  return parsed;
}

bool writeVelocityLine(double linear, double angular, char * out, size_t out_size)
{
  if (out_size == 0U) {
    return false;
  }
  const char * end = out + out_size - 1U;  // one place is kept for the final zero
  char * at = append(out, end, "{\"T\":13,\"X\":");
  at = appendThousandths(at, end, thousandths(linear));
  at = append(at, end, ",\"Z\":");
  at = appendThousandths(at, end, thousandths(angular));
  at = append(at, end, "}");
  if (at == nullptr) {
    out[0] = '\0';
    return false;
  }
  *at = '\0';
  return true;
}

void SafetyGate::alive(uint32_t now)
{
  alive_seen_ = true;
  last_alive_ms_ = now;
}

void SafetyGate::setEmergency(bool active)
{
  emergency_ = active;
}

void SafetyGate::poll(uint32_t now)
{
  const bool alive_fresh =
    alive_seen_ && static_cast<uint32_t>(now - last_alive_ms_) < ALIVE_TIMEOUT_MS;
  if (tripped_) {
    if (alive_fresh && first_zero_queued_) {
      tripped_ = false;
    }
  } else if (!alive_fresh) {
    tripped_ = true;
    trip_zero_due_ = true;
    watchdog_trips_++;
  }
}

bool SafetyGate::zeroSpeedDue(uint32_t now) const
{
  if (tripped_) {
    return !first_zero_queued_ || trip_zero_due_ ||
           static_cast<uint32_t>(now - last_zero_ms_) >= ZERO_PERIOD_MS;
  }
  return moving_ && static_cast<uint32_t>(now - last_motion_ms_) >= MOTION_TIMEOUT_MS;
}

void SafetyGate::zeroSpeedQueued(uint32_t now)
{
  if (!tripped_) {
    motion_timeouts_++;  // asked by a motion line that was not renewed
  }
  first_zero_queued_ = true;
  trip_zero_due_ = false;
  moving_ = false;
  last_zero_ms_ = now;
}

SafetyGate::Verdict SafetyGate::filter(
  const char * line, uint32_t now, char * out, size_t out_size)
{
  const ParsedLine parsed = parseLine(line);
  if (parsed.kind == LineKind::STOP || parsed.kind == LineKind::STOP_RESET) {
    return Verdict::RELAY;
  }
  if (parsed.kind == LineKind::INVALID || parsed.kind == LineKind::FORBIDDEN ||
    !first_zero_queued_)
  {
    lines_not_relayed_++;
    return Verdict::DISCARD;
  }
  if (parsed.kind == LineKind::SETUP) {
    return Verdict::RELAY;
  }
  if (parsed.kind == LineKind::OTHER) {
    if (blocked()) {
      lines_not_relayed_++;
      return Verdict::DISCARD;
    }
    return Verdict::RELAY;
  }
  const double linear = limited(parsed.linear, MAX_LINEAR);
  const double angular = limited(parsed.angular, MAX_ANGULAR);
  const bool zero = thousandths(linear) == 0 && thousandths(angular) == 0;
  if ((blocked() && !zero) || !writeVelocityLine(linear, angular, out, out_size)) {
    lines_not_relayed_++;
    return Verdict::DISCARD;
  }
  if (linear != parsed.linear || angular != parsed.angular) {
    lines_limited_++;
  }
  moving_ = !zero;
  last_motion_ms_ = now;
  return Verdict::REWRITTEN;
}

bool SafetyGate::emergency() const
{
  return emergency_;
}

bool SafetyGate::watchdogTripped() const
{
  return tripped_;
}

uint32_t SafetyGate::watchdogTrips() const
{
  return watchdog_trips_;
}

uint32_t SafetyGate::linesNotRelayed() const
{
  return lines_not_relayed_;
}

uint32_t SafetyGate::linesLimited() const
{
  return lines_limited_;
}

uint32_t SafetyGate::motionTimeouts() const
{
  return motion_timeouts_;
}

bool SafetyGate::blocked() const
{
  return emergency_ || tripped_;
}

}  // namespace bj
