// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Safety logic of the sketch: stop latch, watchdog, allow-list, limits.

#ifndef BLACKJACK_CONSOLE__SAFETY_GATE_HPP_
#define BLACKJACK_CONSOLE__SAFETY_GATE_HPP_

#include <stddef.h>
#include <stdint.h>

namespace bj
{

/// What a line for the rover base is, for the safety logic.
enum class LineKind : uint8_t
{
  INVALID,     ///< not a JSON object with one whole number as "T": never relayed
  VELOCITY,    ///< {"T":13,"X":..,"Z":..}: relayed after the limits
  STOP,        ///< {"T":0}: relayed in every state
  STOP_RESET,  ///< {"T":999}: relayed in every state
  SETUP,       ///< 126, 131, 142, 143: relayed in every state
  FORBIDDEN,   ///< 1 and 11, the other motion commands of the base: never relayed
  OTHER        ///< any other command: relayed only while nothing blocks the motion
};

/// A line for the rover base, as the safety logic reads it.
struct ParsedLine
{
  LineKind kind = LineKind::INVALID;
  int32_t type = -1;      ///< value of "T"
  double linear = 0.0;    ///< value of "X", m/s, for a velocity line
  double angular = 0.0;   ///< value of "Z", rad/s, for a velocity line
};

/// Read one line for the rover base.
/**
 * The line must be one JSON object. Its members "T", "X" and "Z" are read
 * when they are numbers; a member that appears twice makes the line invalid,
 * because the base and this code could then read two different values.
 *
 * \param[in] line text of the line, ended by a zero.
 * \return the kind of the line and, for a velocity line, its two speeds.
 */
ParsedLine parseLine(const char * line);

/// Write a velocity line with three decimals.
/**
 * \param[in] linear speed in m/s.
 * \param[in] angular speed in rad/s.
 * \param[out] out receives the line, ended by a zero.
 * \param[in] out_size size of out; SafetyGate::LINE_CHARS is enough.
 * \return false when out is too small; out is then an empty text.
 */
bool writeVelocityLine(double linear, double angular, char * out, size_t out_size);

/// The safety logic of the sketch, with no dependency on the hardware.
/**
 * Not a machine: a calculation with memory, called by BridgeLink from the
 * main loop only. It decides, for every line that Linux asks to send to the
 * rover base, whether the line is relayed, and when the sketch itself has to
 * send zero speed. It never waits and never touches a port.
 *
 * Requirements of BJ-SRS-001 met here: SAF-005 (allow-list while the stop
 * latch is set or the watchdog is tripped), SAF-009 (watchdog on the alive
 * message, zero speed every 0.5 s while tripped), SAF-010 (stop and reset in
 * every state), SAF-016 (tripped at start, zero speed first), SAF-018 (hard
 * limits on a velocity line), SAF-019 (zero speed when a motion line is not
 * renewed), SAF-021 (counter of the trips).
 *
 * Time is the value of millis(): 32 bits, differences taken unsigned, so the
 * roll-over after 49 days changes nothing.
 */
class SafetyGate
{
public:
  /// No alive message for this long trips the watchdog.
  static constexpr uint32_t ALIVE_TIMEOUT_MS = 1000;
  /// Period of the zero speed sent while the watchdog is tripped.
  static constexpr uint32_t ZERO_PERIOD_MS = 500;
  /// A motion line that is not zero must be renewed within this time.
  static constexpr uint32_t MOTION_TIMEOUT_MS = 1000;
  /// Hard limit of the linear speed, m/s (BJ-SRS-DRV-012).
  static constexpr double MAX_LINEAR = 0.50;
  /// Hard limit of the angular speed, rad/s (BJ-SRS-DRV-012): a spin on the spot
  /// with both tracks at 0.50 m/s, track width 0.172 m.
  static constexpr double MAX_ANGULAR = 5.8;
  /// Size of the buffer that receives a rewritten line.
  static constexpr size_t LINE_CHARS = 40;

  /// What to do with a line for the rover base.
  enum class Verdict : uint8_t
  {
    RELAY,      ///< send the line as it is
    REWRITTEN,  ///< send the text written in out instead
    DISCARD     ///< do not send; the line was counted
  };

  /// An alive message arrived from Linux.
  /// \param[in] now value of millis().
  void alive(uint32_t now);

  /// Set or release the stop latch.
  /// \param[in] active true to set it.
  void setEmergency(bool active);

  /// Update the watchdog. Call at every pass of the loop, before filter().
  /// \param[in] now value of millis().
  void poll(uint32_t now);

  /// \return true when the sketch has to send zero speed to the base now.
  /// \param[in] now value of millis().
  bool zeroSpeedDue(uint32_t now) const;

  /// The zero speed asked by zeroSpeedDue() was queued for the base.
  /// \param[in] now value of millis().
  void zeroSpeedQueued(uint32_t now);

  /// Decide about one line that Linux asks to send to the base.
  /**
   * \param[in] line text of the line, ended by a zero.
   * \param[in] now value of millis().
   * \param[out] out receives the line to send when the verdict is REWRITTEN.
   * \param[in] out_size size of out, at least LINE_CHARS.
   * \return the verdict.
   */
  Verdict filter(const char * line, uint32_t now, char * out, size_t out_size);

  /// \return true while the stop latch is set.
  bool emergency() const;
  /// \return true while the watchdog is tripped.
  bool watchdogTripped() const;
  /// \return trips of the watchdog since the start; the start itself is not one.
  uint32_t watchdogTrips() const;
  /// \return lines asked by Linux and not relayed.
  uint32_t linesNotRelayed() const;
  /// \return velocity lines whose speeds were above a hard limit.
  uint32_t linesLimited() const;
  /// \return times a motion line was not renewed and zero speed was sent.
  uint32_t motionTimeouts() const;

  /// The zero speed line.
  static const char ZERO_SPEED_LINE[];

private:
  /// \return true while only the allow-list reaches the base.
  bool blocked() const;

  bool emergency_ = false;
  bool tripped_ = true;             ///< tripped until the first alive after the first zero
  bool first_zero_queued_ = false;  ///< nothing but stop and reset before this
  bool alive_seen_ = false;
  bool moving_ = false;             ///< the last motion line relayed was not zero
  bool trip_zero_due_ = false;      ///< a trip asks for zero speed at once
  uint32_t last_alive_ms_ = 0;
  uint32_t last_zero_ms_ = 0;
  uint32_t last_motion_ms_ = 0;
  uint32_t watchdog_trips_ = 0;
  uint32_t lines_not_relayed_ = 0;
  uint32_t lines_limited_ = 0;
  uint32_t motion_timeouts_ = 0;
};

}  // namespace bj

#endif  // BLACKJACK_CONSOLE__SAFETY_GATE_HPP_
