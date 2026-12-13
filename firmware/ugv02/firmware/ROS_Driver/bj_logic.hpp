// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Logic of the Blackjack additions to the base firmware, with no dependency on hardware.
/**
 * Everything here is plain C++: no Arduino header, no clock, no port. The
 * firmware passes in the times and the readings; the host tests do the same
 * (BJ-FRS-001, BLD-004). Requirements are named as in BJ-FRS-001.
 */

#ifndef BLACKJACK_BASE_FW__BJ_LOGIC_HPP_
#define BLACKJACK_BASE_FW__BJ_LOGIC_HPP_

#include <inttypes.h>
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <atomic>

/// Marks a function the interrupt of the capture calls: always inlined, so that it is
/// placed with the interrupt and not in the flash.
#define BJ_ISR_INLINE inline __attribute__((always_inline))

namespace bj
{

/// Name of the version (FW-D-008, DIA-001, DSP-003).
constexpr char FW_NAME[] = "WV 0.96 BJ 0.9.9";
/// Window of the speed, period of the regulator with a new input, period of the supply readings.
constexpr uint32_t WINDOW_MS = 75;
/// Period of the regulator with the reference input, as the library of the reference.
constexpr uint32_t REFERENCE_REGULATOR_MS = 100;
/// Time with no captured edge after which the period-based speed is zero (CAP-006, TBC).
constexpr int64_t NO_EDGE_ZERO_US = 500000;
/// Time each screen stays on the display (DSP-002).
constexpr uint32_t SCREEN_MS = 5000;
/// Bytes of picture sent to the display in one pass (DSP-006, TIM-001).
constexpr uint8_t DISPLAY_SLICE_BYTES = 16;
/// Slices of one whole picture of 128 by 32 pixels.
constexpr uint8_t DISPLAY_SLICES = 32;
/// Input of the regulator (SPD-004).
constexpr uint8_t INPUT_REFERENCE = 0;
constexpr uint8_t INPUT_WINDOWED = 1;
constexpr uint8_t INPUT_PERIOD = 2;
/// Windowed speed, with the feed-forward of the map and no dead zone (SPD-009).
constexpr uint8_t INPUT_MAPPED = 3;

/// Motion time-out of the base (SAF-001, SAF-002).
/**
 * Same behaviour as the heart beat of the reference: when no motion command
 * has renewed it for longer than the delay, poll() says so once.
 */
class HeartBeat
{
public:
  /// \param[in] t number of a command.
  /// \return true for the commands that renew the time-out: 1, 11 and 13.
  static bool renews(int32_t t)
  {
    return t == 1 || t == 11 || t == 13;
  }

  /// A motion command arrived.
  /// \param[in] now_ms time of the board in milliseconds.
  void renew(uint32_t now_ms)
  {
    tripped_ = false;
    last_ms_ = now_ms;
  }

  /// \param[in] delay_ms new delay, as command 136 sets it.
  void setDelay(uint32_t delay_ms)
  {
    delay_ms_ = delay_ms;
  }

  /// \return delay in milliseconds.
  uint32_t delay() const
  {
    return delay_ms_;
  }

  /// \param[in] now_ms time of the board in milliseconds.
  /// \return true once, when the set-points must go to zero.
  bool poll(uint32_t now_ms)
  {
    if (!tripped_ && static_cast<uint32_t>(now_ms - last_ms_) > delay_ms_) {
      tripped_ = true;
      return true;
    }
    return false;
  }

private:
  uint32_t delay_ms_ = 3000;
  uint32_t last_ms_ = 0;
  bool tripped_ = false;
};

/// Clock of a fixed period that never skips the time it measures.
class PeriodClock
{
public:
  /// \param[in] period_ms period in milliseconds.
  explicit PeriodClock(uint32_t period_ms) : period_ms_(period_ms)
  {
  }

  /// \param[in] now_ms time of the board in milliseconds.
  /// \return true when a period has passed since the last true.
  bool due(uint32_t now_ms)
  {
    if (!started_) {
      started_ = true;
      last_ms_ = now_ms;
      return false;
    }
    if (static_cast<uint32_t>(now_ms - last_ms_) >= period_ms_) {
      last_ms_ = now_ms;
      return true;
    }
    return false;
  }

private:
  uint32_t period_ms_;
  uint32_t last_ms_ = 0;
  bool started_ = false;
};

/// Windowed speed of one side (SPD-001, SPD-002).
class SpeedWindow
{
public:
  /// Close a window: the next one starts at the same count and time.
  /// \param[in] count count of the side, positive as the travel grows.
  /// \param[in] now_us time of the board at the reading, in microseconds.
  /// \param[in] metres_per_count travel of one count.
  void close(int64_t count, int64_t now_us, double metres_per_count)
  {
    if (primed_ && now_us > prev_us_) {
      speed_ = static_cast<double>(count - prev_count_) * metres_per_count /
               (static_cast<double>(now_us - prev_us_) * 1e-6);
    }
    prev_count_ = count;
    prev_us_ = now_us;
    primed_ = true;
  }

  /// \return speed of the last closed window in m/s; zero before the second close.
  double speed() const
  {
    return speed_;
  }

private:
  int64_t prev_count_ = 0;
  int64_t prev_us_ = 0;
  double speed_ = 0.0;
  bool primed_ = false;
};

/// Counts between two marks of the capture: a mark is a rising edge of the captured phase.
constexpr int64_t MARK_COUNTS = 2;

/// Period-based speed of one side, from the marks of the capture (CAP-004, CAP-005, CAP-006).
class PeriodSpeed
{
public:
  /// Compute the speed at the close of a window.
  /**
   * \param[in] mark_count captured count at the last mark, signed.
   * \param[in] mark_ticks capture clock at the last mark, 32 bit, wraps.
   * \param[in] mark_us time of the board at the last mark, microseconds.
   * \param[in] now_us time of the board now, microseconds.
   * \param[in] metres_per_count travel of one count.
   * \param[in] tick_hz rate of the capture clock.
   */
  void close(
    int64_t mark_count, uint32_t mark_ticks, int64_t mark_us, int64_t now_us,
    double metres_per_count, uint32_t tick_hz)
  {
    if (!primed_) {
      primed_ = true;
      prev_count_ = mark_count;
      prev_ticks_ = mark_ticks;
      prev_mark_us_ = mark_us;
      speed_ = 0.0;
      return;
    }
    if (mark_count != prev_count_) {
      const int64_t span_us = mark_us - prev_mark_us_;
      double span_s = 0.0;
      // The 32 bit capture clock is exact while it cannot have wrapped twice;
      // beyond that the coarser time of the board is used.
      if (span_us > 0 && span_us < MAX_TICK_SPAN_US && tick_hz > 0) {
        span_s = static_cast<double>(static_cast<uint32_t>(mark_ticks - prev_ticks_)) /
                 static_cast<double>(tick_hz);
      } else if (span_us > 0) {
        span_s = static_cast<double>(span_us) * 1e-6;
      }
      if (span_s > 0.0) {
        speed_ = static_cast<double>(mark_count - prev_count_) * metres_per_count / span_s;
      }
      prev_count_ = mark_count;
      prev_ticks_ = mark_ticks;
      prev_mark_us_ = mark_us;
      return;
    }
    if (mark_ticks != prev_ticks_ || mark_us != prev_mark_us_) {
      // Marks came and went back: no net travel in this window.
      prev_ticks_ = mark_ticks;
      prev_mark_us_ = mark_us;
      speed_ = 0.0;
      return;
    }
    const int64_t idle_us = now_us - prev_mark_us_;
    if (idle_us >= NO_EDGE_ZERO_US) {
      speed_ = 0.0;
    } else if (idle_us > 0) {
      const double bound =
        static_cast<double>(MARK_COUNTS) * metres_per_count / (static_cast<double>(idle_us) * 1e-6);
      if (fabs(speed_) > bound) {
        speed_ = copysign(bound, speed_);
      }
    }
  }

  /// \return period-based speed in m/s.
  double speed() const
  {
    return speed_;
  }

private:
  static constexpr int64_t MAX_TICK_SPAN_US = 30000000;
  int64_t prev_count_ = 0;
  int64_t prev_mark_us_ = 0;
  uint32_t prev_ticks_ = 0;
  double speed_ = 0.0;
  bool primed_ = false;
};

/// Check of the captured count against the count of the pulse counter (CAP-008).
/**
 * The two are in the same unit and count the same edges, so their difference
 * is constant while nothing is lost. They are not read at the same instant,
 * so a difference of one count is not an error; a difference of two counts
 * or more that is still there at the next comparison is counted and taken as
 * the new reference.
 */
class CaptureCheck
{
public:
  /// \param[in] captured captured count, signed.
  /// \param[in] counts count of the pulse counter, same sign convention.
  void compare(int64_t captured, int64_t counts)
  {
    const int64_t difference = counts - captured;
    if (!primed_) {
      primed_ = true;
      reference_ = difference;
      return;
    }
    if (llabs(difference - reference_) < 2) {
      pending_ = false;
      return;
    }
    // Away from the reference at two comparisons in a row: counted, whatever its size the
    // second time. A capture that stops while the counts go on is so counted at every
    // second comparison.
    if (pending_) {
      differences_++;
      reference_ = difference;
      pending_ = false;
      return;
    }
    pending_ = true;
  }

  /// \return number of differences counted since power-on.
  uint32_t differences() const
  {
    return differences_;
  }

private:
  int64_t reference_ = 0;
  uint32_t differences_ = 0;
  bool primed_ = false;
  bool pending_ = false;
};

/// Decoder of the captured phase of one side (CAP-002, CAP-003; BJ-FAD-001, 3.2).
/**
 * Called by the interrupt of the capture on every edge of the captured
 * phase, with the levels of the two phases read there. It follows the rule
 * of the pulse counter of the reference, so that a spike on the phase is one
 * count up and one count down, and an event that changed no level is nothing.
 */
struct EdgeDecoder
{
  /// Captured count: one per accepted edge, signed.
  int64_t count = 0;
  /// Captured count at the last mark.
  int64_t mark_count = 0;
  /// Time of the board at the last mark, microseconds.
  int64_t mark_us = 0;
  /// Capture clock at the last mark.
  uint32_t mark_ticks = 0;
  /// Events seen, accepted or not.
  uint32_t events = 0;
  /// Events that changed no level.
  uint32_t rejected = 0;
  /// Level of the captured phase at the last event; -1 before the first.
  int8_t level = -1;
  /// True from the first mark.
  bool marked = false;

  /// Remember the level of the captured phase before the first event.
  /// \param[in] level_now level read on the pin.
  void start(bool level_now)
  {
    level = level_now ? 1 : 0;
  }

  /// One event of the capture.
  /**
   * \param[in] level_a level of the captured phase, read in the interrupt.
   * \param[in] level_b level of the other phase, read in the interrupt.
   * \param[in] ticks capture clock latched at the edge.
   * \param[in] now_us time of the board.
   * \return step added to the count: +1, -1, or 0 for a rejected event.
   */
  BJ_ISR_INLINE int onEvent(bool level_a, bool level_b, uint32_t ticks, int64_t now_us)
  {
    events = events + 1;
    const int8_t now_level = level_a ? 1 : 0;
    if (now_level == level) {
      rejected = rejected + 1;
      return 0;
    }
    level = now_level;
    const int step = (level_a == level_b) ? 1 : -1;
    count = count + step;
    if (level_a && (!marked || count != mark_count)) {
      marked = true;
      mark_count = count;
      mark_ticks = ticks;
      mark_us = now_us;
    }
    return step;
  }
};

/// Bytes per second allowed to the lines 1001 and 1010 together (EXT-007).
constexpr int FEEDBACK_BYTES_PER_SECOND = 8700;

/// Events a recording of the diagnostics holds (DIA-006).
constexpr uint16_t TRACE_CAPACITY = 2048;
/// Events in one line 1015 (DIA-007).
constexpr uint16_t TRACE_EVENTS_PER_LINE = 16;
/// Time with no command after which the diagnostics end, in milliseconds (DIA-008).
constexpr uint32_t DIAG_KEEPALIVE_MS = 2000;
/// Time between two lines of a dump when the host gives none, in milliseconds (DIA-007).
/// A line of 252 bytes every 125 ms is 2016 bytes per second: with the 8700 of the feedback
/// (EXT-007) the port, which carries 11520, is never full.
constexpr uint32_t DIAG_LINE_MS = 125;
/// Longest time between two lines of a dump that the host may ask, in milliseconds.
constexpr uint32_t DIAG_LINE_MS_MAX = 1000;

/// \param[in] asked field ms of command 154; negative when it was not given.
/// \return time between two lines of the dump, in milliseconds.
inline uint32_t dumpPeriod(int32_t asked)
{
  if (asked < 0) {
    return DIAG_LINE_MS;
  }
  return static_cast<uint32_t>(asked) > DIAG_LINE_MS_MAX ? DIAG_LINE_MS_MAX
                                                         : static_cast<uint32_t>(asked);
}

/// Commands of the diagnostics kept when several come in one pass (DIA-005).
constexpr uint8_t DIAG_QUEUE = 4;
/// Room left in the transmit buffer by a line of the diagnostics, in bytes (DIA-007).
/// With 512 the feedback lines of the same pass waited for the port (seen on 2026-12-09).
constexpr int DIAG_TX_MARGIN = 1024;

// Flags of a recorded event (BJ-FIC-001, line 1015).
constexpr uint8_t TRACE_FLAG_RIGHT = 0x01;
constexpr uint8_t TRACE_FLAG_RISING = 0x02;
constexpr uint8_t TRACE_FLAG_LEVEL_A = 0x04;
constexpr uint8_t TRACE_FLAG_LEVEL_B = 0x08;
constexpr uint8_t TRACE_FLAG_ACCEPTED = 0x10;
constexpr uint8_t TRACE_FLAG_POSITIVE = 0x20;

/// One recorded event of the capture: 8 bytes.
struct TraceEvent
{
  uint32_t ticks;
  uint16_t count;
  uint8_t flags;
  uint8_t spare;
};

/// \param[in] side 0 left, 1 right.
/// \param[in] rising kind of edge reported by the hardware.
/// \param[in] level_a level of the captured phase read.
/// \param[in] level_b level of the other phase read.
/// \param[in] step step of the decoder: 0 for a rejected event.
/// \return flags of the event.
BJ_ISR_INLINE uint8_t traceFlags(uint8_t side, bool rising, bool level_a, bool level_b, int step)
{
  return static_cast<uint8_t>(
    (side ? TRACE_FLAG_RIGHT : 0) | (rising ? TRACE_FLAG_RISING : 0) |
    (level_a ? TRACE_FLAG_LEVEL_A : 0) | (level_b ? TRACE_FLAG_LEVEL_B : 0) |
    (step != 0 ? TRACE_FLAG_ACCEPTED : 0) | (step > 0 ? TRACE_FLAG_POSITIVE : 0));
}

/// Store of the events of one recording. The memory is given by the caller (DIA-006, DIA-009).
class EdgeTrace
{
public:
  /// \param[in] memory room for the events.
  /// \param[in] capacity events that fit in it.
  void attach(TraceEvent * memory, uint16_t capacity)
  {
    memory_ = memory;
    capacity_ = capacity;
    clear();
  }

  /// Forget the memory: nothing can be stored after this.
  void detach()
  {
    memory_ = nullptr;
    capacity_ = 0;
    clear();
  }

  /// Empty the store.
  void clear()
  {
    size_ = 0;
    lost_ = 0;
  }

  /// \param[in] event event to store.
  /// \return true when stored; with the store full the event is counted as lost.
  BJ_ISR_INLINE bool push(const TraceEvent & event)
  {
    if (memory_ == nullptr) {
      return false;
    }
    if (size_ >= capacity_) {
      lost_ = lost_ + 1;
      return false;
    }
    memory_[size_] = event;
    size_ = static_cast<uint16_t>(size_ + 1);
    return true;
  }

  uint16_t size() const
  {
    return size_;
  }
  uint32_t lost() const
  {
    return lost_;
  }
  bool full() const
  {
    return memory_ != nullptr && size_ >= capacity_;
  }
  /// \param[in] index index of a stored event, below size().
  const TraceEvent & at(uint16_t index) const
  {
    return memory_[index];
  }

private:
  TraceEvent * memory_ = nullptr;
  uint32_t lost_ = 0;
  uint16_t capacity_ = 0;
  uint16_t size_ = 0;
};

/// Keepalive of the diagnostics (DIA-008).
class KeepAlive
{
public:
  /// A command of the diagnostics arrived.
  /// \param[in] now_ms time of the board in milliseconds.
  void renew(uint32_t now_ms)
  {
    last_ms_ = now_ms;
  }

  /// \param[in] now_ms time of the board in milliseconds.
  /// \return true when no command has come for DIAG_KEEPALIVE_MS.
  bool expired(uint32_t now_ms) const
  {
    return static_cast<uint32_t>(now_ms - last_ms_) >= DIAG_KEEPALIVE_MS;
  }

private:
  uint32_t last_ms_ = 0;
};

/// Readings of the supply monitor and their sums since power-on (PWR-004 to PWR-009).
class EnergyMeter
{
public:
  /// \param[in] shunt_raw shunt voltage register, 10 microvolts per unit.
  /// \return current in milliamperes on the 0.010 ohm shunt (PWR-004).
  static int32_t currentMa(int16_t shunt_raw)
  {
    return static_cast<int32_t>(shunt_raw);
  }

  /// \param[in] bus_register bus voltage register as read.
  /// \return bus voltage in millivolts: 4 mV per unit of the upper 13 bits.
  static int32_t busMv(uint16_t bus_register)
  {
    return static_cast<int32_t>(bus_register >> 3) * 4;
  }

  /// \param[in] bus_register bus voltage register as read.
  /// \param[in] shunt_raw shunt voltage register.
  /// \return supply voltage in millivolts: bus plus shunt, as field v of the reference (PWR-005).
  static int32_t supplyMv(uint16_t bus_register, int16_t shunt_raw)
  {
    return busMv(bus_register) +
           static_cast<int32_t>(lround(static_cast<double>(shunt_raw) * 0.01));
  }

  /// \param[in] shunt_raw shunt voltage register.
  /// \return true when the reading is at the limit of the 320 mV range (PWR-009).
  static bool atLimit(int16_t shunt_raw)
  {
    return shunt_raw >= 32000 || shunt_raw <= -32000;
  }

  /// Take one reading into the sums.
  /// \param[in] bus_register bus voltage register as read.
  /// \param[in] shunt_raw shunt voltage register.
  /// \param[in] now_us time of the board at the reading, microseconds.
  /// \param[in] hold true while the battery is charged: the sums do not grow (PWR-014).
  void add(uint16_t bus_register, int16_t shunt_raw, int64_t now_us, bool hold = false)
  {
    mv_ = supplyMv(bus_register, shunt_raw);
    ma_ = currentMa(shunt_raw);
    if (atLimit(shunt_raw)) {
      at_limit_++;
    }
    if (primed_ && now_us > prev_us_ && !hold) {
      const double hours = static_cast<double>(now_us - prev_us_) / 3.6e9;
      mah_ += static_cast<double>(ma_) * hours;
      mwh_ += static_cast<double>(mv_) * static_cast<double>(ma_) / 1000.0 * hours;
    }
    prev_us_ = now_us;
    primed_ = true;
  }

  int32_t mv() const
  {
    return mv_;
  }
  int32_t ma() const
  {
    return ma_;
  }
  double mah() const
  {
    return mah_;
  }
  double mwh() const
  {
    return mwh_;
  }
  uint32_t atLimitCount() const
  {
    return at_limit_;
  }
  /// \return true after the first reading.
  bool hasReading() const
  {
    return primed_;
  }

private:
  int64_t prev_us_ = 0;
  double mah_ = 0.0;
  double mwh_ = 0.0;
  int32_t mv_ = 0;
  int32_t ma_ = 0;
  uint32_t at_limit_ = 0;
  bool primed_ = false;
};

/// Time at rest before the battery is looked at, in milliseconds (PWR-013).
constexpr uint32_t BATTERY_COOLDOWN_MS = 15000;
/// Time between two samples while the charge is looked for, in milliseconds (PWR-013).
constexpr uint32_t BATTERY_IDLE_SAMPLE_MS = 5000;
/// Time between two samples while the battery is charged, in milliseconds (PWR-013).
constexpr uint32_t BATTERY_CHARGE_SAMPLE_MS = 15000;
/// Samples in one window, in IDLE and in CHARGE (PWR-013).
constexpr uint8_t BATTERY_WINDOW = 10;
/// Readings of the supply monitor in one sample (PWR-012).
constexpr uint8_t BATTERY_READINGS = 10;
/// Growth of the voltage at rest that says a charger is connected, in millivolts (PWR-013).
/// Two steps of the supply monitor. A battery at rest with no charger does not grow.
constexpr int32_t BATTERY_RISE_MV = 8;
/// Fall of the voltage that says the charger was taken away, in millivolts (PWR-013).
constexpr int32_t BATTERY_FALL_MV = 15;

/// One sample of the supply voltage: the median of the last ten readings (PWR-012).
/**
 * A peak of current moves one reading or two, not the median. The supply
 * monitor reads in steps of 4 mV; the median of ten readings moves in steps
 * of 2 mV.
 */
class RecentMedian
{
public:
  /// \param[in] millivolts one reading of the supply monitor.
  void add(int32_t millivolts)
  {
    readings_[next_] = millivolts;
    next_ = static_cast<uint8_t>((next_ + 1) % BATTERY_READINGS);
    if (count_ < BATTERY_READINGS) {
      count_++;
    }
  }

  /// \return true once ten readings are held.
  bool full() const
  {
    return count_ == BATTERY_READINGS;
  }

  /// \return median of the readings held: the mean of the two in the middle; 0 with none.
  int32_t value() const
  {
    if (count_ == 0) {
      return 0;
    }
    int32_t sorted[BATTERY_READINGS];
    for (uint8_t i = 0; i < count_; i++) {
      sorted[i] = readings_[i];
    }
    // At most ten values: each one is moved down to its place.
    for (uint8_t i = 1; i < count_; i++) {
      for (uint8_t j = i; j > 0 && sorted[j - 1] > sorted[j]; j--) {
        const int32_t moved = sorted[j];
        sorted[j] = sorted[j - 1];
        sorted[j - 1] = moved;
      }
    }
    return (sorted[(count_ - 1) / 2] + sorted[count_ / 2]) / 2;
  }

private:
  int32_t readings_[BATTERY_READINGS] = {};
  uint8_t next_ = 0;
  uint8_t count_ = 0;
};

/// One point of the scale of the charge left against the voltage at rest (PWR-015).
struct ScalePoint
{
  int32_t millivolts;
  int32_t percent;
};

/// Scale of the charge left of a battery of three lithium-ion cells in series (PWR-015).
/**
 * A general scale of the cell, not the curve of one model: 4.2 V is full,
 * then 10 percent less every 0.1 V down to 3.7 V and 50 percent; below, the
 * voltage falls faster: 3.5 V is 10 percent and 3.0 V is empty. Times three.
 * The cells of the pack may be changed: the scale does not follow a model.
 */
constexpr ScalePoint BATTERY_SCALE[] = {
  {9000, 0},   {10500, 10}, {11100, 50}, {11400, 60},
  {11700, 70}, {12000, 80}, {12300, 90}, {12600, 100},
};
constexpr uint8_t BATTERY_SCALE_POINTS = 8;

/// \param[in] millivolts supply voltage at rest.
/// \return charge left, 0 to 100, on the scale, to the nearest whole number.
inline int32_t batteryPercent(int32_t millivolts)
{
  if (millivolts <= BATTERY_SCALE[0].millivolts) {
    return 0;
  }
  for (uint8_t i = 1; i < BATTERY_SCALE_POINTS; i++) {
    const ScalePoint low = BATTERY_SCALE[i - 1];
    const ScalePoint high = BATTERY_SCALE[i];
    if (millivolts <= high.millivolts) {
      const int32_t span = high.millivolts - low.millivolts;
      const int32_t gain = (high.percent - low.percent) * (millivolts - low.millivolts);
      return low.percent + (gain + span / 2) / span;
    }
  }
  return 100;
}

/// \param[in] reference lowest sample since the battery is looked at.
/// \param[in] sample sample now.
/// \return true when the voltage at rest grew enough to say that a charger is connected.
inline bool chargerSeen(int32_t reference, int32_t sample)
{
  return sample - reference >= BATTERY_RISE_MV;
}

/// \param[in] first first sample of a window of IDLE.
/// \param[in] last last sample of that window.
/// \return true when the voltage did not fall at all over the window: a battery held by its
/// charger. Word of the owner: a battery that feeds the rover falls, however slowly.
inline bool heldByCharger(int32_t first, int32_t last)
{
  return last >= first;
}

/// \param[in] first first sample of the window of the charge.
/// \param[in] sample sample now.
/// \return true when the voltage fell enough to say that the charger was taken away.
inline bool chargerGone(int32_t first, int32_t sample)
{
  return first - sample >= BATTERY_FALL_MV;
}

/// Choice of the input of the regulator (SPD-004, SAF-004, SAF-005).
class InputSelect
{
public:
  /// \param[in] wanted input asked by command 151.
  /// \param[in] at_rest true while both set-points are zero and the wheels are still.
  /// \return true when the input was changed; false when the command is refused.
  bool request(int32_t wanted, bool at_rest)
  {
    if (wanted < INPUT_REFERENCE || wanted > INPUT_MAPPED || !at_rest) {
      return false;
    }
    input_ = static_cast<uint8_t>(wanted);
    return true;
  }

  /// \return input in use: 0 reference, 1 windowed, 2 period-based, 3 windowed with the map.
  uint8_t input() const
  {
    return input_;
  }

private:
  uint8_t input_ = INPUT_REFERENCE;
};

/// Output given to the motor driver from the output of a regulator (EXT-009).
/**
 * The two rules the reference applies to its own output: below the threshold
 * nothing is applied, and nothing is applied at rest with a set-point of
 * zero. The driver takes a whole number.
 */
/// \param[in] output output of the regulator, -255 to 255.
/// \param[in] threshold least output that is applied.
/// \param[in] resting true when the set-point is zero and the measured speed is zero.
/// \return output applied, a whole number.
inline int32_t appliedOutput(double output, double threshold, bool resting)
{
  if (resting || fabs(output) < threshold) {
    return 0;
  }
  return static_cast<int32_t>(lround(output));
}

/// One side of the map of the output against the speed: output = offset + slope x speed.
struct MapSide
{
  double offset;  ///< output that only overcomes the friction, 0 to 255 scale.
  double slope;   ///< output per metre per second.
};

/// Largest offset a map may have (SPD-011).
constexpr double MAP_OFFSET_MAX = 60.0;
/// Largest slope a map may have, output per metre per second (SPD-011).
constexpr double MAP_SLOPE_MAX = 600.0;
/// Full scale of the output given to the motor driver.
constexpr double OUTPUT_FULL_SCALE = 255.0;

/// Directions of motion that have a calibration of their own: 0 forward, 1 backward.
constexpr uint8_t DIRECTIONS = 2;

/// \param[in] value a set-point, a speed or a step of a count, signed.
/// \return 0 for the motion forward (and for zero), 1 for the motion backward.
inline uint8_t directionOf(double value)
{
  return value < 0.0 ? 1 : 0;
}

/// Map of the output against the speed: one straight line per side for each direction of
/// motion (SPD-009, SPD-011).
/**
 * Its factory values are the lines measured on the hard floor going forward
 * on 2026-12-09 with the procedure of BJ-FAD-001, 3.4.2 (BJ-FST-001), at a
 * supply of 11.32 V while moving and with the speed in true metres: left
 * 11.5 + 205.8 x speed, right 12.7 + 207.9 x speed. The backward map holds
 * the same values until it is measured (BJ-FST-001, chapter 18).
 */
class OutputMap
{
public:
  OutputMap()
  {
    factory();
  }

  /// Put the factory values back, in both directions.
  void factory()
  {
    for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
      sides_[direction][0] = {11.5, 205.8};
      sides_[direction][1] = {12.7, 207.9};
    }
  }

  /// Take a new map for one direction, whole or not at all.
  /// \param[in] direction 0 forward, 1 backward.
  /// \param[in] offset_left offset of the left side, 0 to MAP_OFFSET_MAX.
  /// \param[in] slope_left slope of the left side, above 0 and up to MAP_SLOPE_MAX.
  /// \param[in] offset_right offset of the right side.
  /// \param[in] slope_right slope of the right side.
  /// \return true when the map was taken.
  bool set(
    int32_t direction, double offset_left, double slope_left, double offset_right,
    double slope_right)
  {
    if (
      direction < 0 || direction >= DIRECTIONS || !valid(offset_left, slope_left) ||
      !valid(offset_right, slope_right)) {
      return false;
    }
    sides_[direction][0] = {offset_left, slope_left};
    sides_[direction][1] = {offset_right, slope_right};
    return true;
  }

  /// \param[in] direction 0 forward, 1 backward.
  /// \param[in] side 0 left, 1 right.
  /// \return line of the side in that direction.
  MapSide side(uint8_t direction, uint8_t side) const
  {
    return sides_[direction][side];
  }

  /// Output the map gives for a set-point: the feed-forward term.
  /// \param[in] side 0 left, 1 right.
  /// \param[in] setpoint wanted speed, m/s, signed: its sign chooses the direction.
  /// \param[in] supply factor of the supply voltage, from supplyFactor(); 1 at that of the map.
  /// \return output with the sign of the set-point, within the full scale; 0 at a set-point of 0.
  double feedForward(uint8_t side, double setpoint, double supply = 1.0) const
  {
    if (setpoint == 0.0) {
      return 0.0;
    }
    const MapSide & line = sides_[directionOf(setpoint)][side];
    const double size = (line.offset + line.slope * fabs(setpoint)) * supply;
    return copysign(size > OUTPUT_FULL_SCALE ? OUTPUT_FULL_SCALE : size, setpoint);
  }

  /// \param[in] offset offset of a line.
  /// \param[in] slope slope of a line.
  /// \return true when both are within the limits of SPD-011.
  static bool valid(double offset, double slope)
  {
    return offset >= 0.0 && offset <= MAP_OFFSET_MAX && slope > 0.0 && slope <= MAP_SLOPE_MAX;
  }

private:
  MapSide sides_[DIRECTIONS][2];
};

/// Supply voltage at which the map of the output was measured, mV (SPD-015).
constexpr double MAP_REFERENCE_MV = 11320.0;
/// Below this voltage the supply is taken as not read, and the map is used as it is, mV.
constexpr double SUPPLY_KNOWN_MV = 9000.0;
/// Limits of the factor of the supply.
constexpr double SUPPLY_FACTOR_MIN = 0.85;
constexpr double SUPPLY_FACTOR_MAX = 1.30;

/// Factor that brings the map to the supply voltage of now (SPD-015).
/**
 * The motor driver gives the motors a share of the supply voltage: the same
 * output is a higher voltage with a full battery. The map was measured with
 * 11.32 V while moving (mean of the four runs from 0.10 m/s). Measured on
 * 2026-12-10 at 12.06 V while moving: output 29.8 at 0.10 m/s, left side;
 * the map times 11.32 / 12.06 gives 29.7.
 */
/// \param[in] supply_mv supply voltage, mV.
/// \return reference voltage over the supply voltage, within its limits; 1 with no reading.
inline double supplyFactor(double supply_mv)
{
  if (supply_mv < SUPPLY_KNOWN_MV) {
    return 1.0;
  }
  const double factor = MAP_REFERENCE_MV / supply_mv;
  return factor < SUPPLY_FACTOR_MIN ? SUPPLY_FACTOR_MIN
                                    : (factor > SUPPLY_FACTOR_MAX ? SUPPLY_FACTOR_MAX : factor);
}

/// Slow mean of the supply voltage, one step per speed window (SPD-015).
class SupplyMean
{
public:
  /// \param[in] supply_mv reading of now, mV. The first reading is taken whole.
  void add(double supply_mv)
  {
    mean_ = primed_ ? mean_ + (supply_mv - mean_) / 8.0 : supply_mv;
    primed_ = true;
  }

  /// \return mean, mV; 0 before the first reading.
  double mv() const
  {
    return mean_;
  }

private:
  double mean_ = 0.0;
  bool primed_ = false;
};

/// Points of the table of the steering correction (SPD-019).
constexpr uint8_t ADAPT_POINTS = 6;
/// Speeds of the points, m/s: the speeds of the runs on the floor.
constexpr double ADAPT_SPEEDS[ADAPT_POINTS] = {0.02, 0.05, 0.10, 0.15, 0.30, 0.50};
/// Share of the nominal travel a count loses on the reference floor: 1 - 0.9765, the scale
/// of the seven smooth runs with the travel read by tape (BJ-FST-001, chapter 12).
constexpr double TRAVEL_LOSS = 0.0235;
/// Travel of one count over the nominal one used for the travel and the speeds of the
/// reference (line 1001).
constexpr double TRAVEL_ODOMETRY = 0.9765;
/// Limits of a point of the tables of the travel of one count (SPD-022).
constexpr double TRAVEL_MIN = 0.90;
constexpr double TRAVEL_MAX = 1.05;
/// Limits of the coefficient of the terrain (SPD-014).
constexpr double TERRAIN_MIN = 0.0;
constexpr double TERRAIN_MAX = 3.0;

/// Value of a table of six points at a speed: straight lines between the points.
/// \param[in] table ADAPT_POINTS values, at the speeds of ADAPT_SPEEDS.
/// \param[in] speed speed, m/s; its size is used. Outside the points the nearest one holds.
inline double adaptValue(const double * table, double speed)
{
  const double size = fabs(speed);
  if (size <= ADAPT_SPEEDS[0]) {
    return table[0];
  }
  for (uint8_t i = 1; i < ADAPT_POINTS; i++) {
    if (size <= ADAPT_SPEEDS[i]) {
      const double share = (size - ADAPT_SPEEDS[i - 1]) / (ADAPT_SPEEDS[i] - ADAPT_SPEEDS[i - 1]);
      return table[i - 1] + share * (table[i] - table[i - 1]);
    }
  }
  return table[ADAPT_POINTS - 1];
}

/// Tables of the travel of one count over the nominal one: six points per direction (SPD-022).
/**
 * The factory value of every point is the scale of the seven smooth runs
 * forward on the hard floor read by tape (BJ-FST-001, chapter 12). The
 * backward table holds it until the calibration out and back measures its
 * own (chapter 18).
 */
class TravelTable
{
public:
  TravelTable()
  {
    factory();
  }

  /// Put the factory value back in every point.
  void factory()
  {
    for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
      for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
        points_[direction][i] = TRAVEL_ODOMETRY;
      }
    }
  }

  /// \param[in] direction 0 forward, 1 backward.
  /// \param[in] index point, 0 to 5.
  double point(uint8_t direction, uint8_t index) const
  {
    return points_[direction][index];
  }

  /// \param[in] direction 0 forward, 1 backward.
  /// \param[in] speed speed, m/s; its size is used.
  /// \return travel of one count over the nominal one at that speed.
  double value(uint8_t direction, double speed) const
  {
    return adaptValue(points_[direction], speed);
  }

  /// \param[in] direction 0 forward, 1 backward.
  /// \param[in] index point, 0 to 5.
  /// \param[in] value new value, TRAVEL_MIN to TRAVEL_MAX.
  /// \return true when it was taken.
  bool set(int32_t direction, int32_t index, double value)
  {
    if (
      direction < 0 || direction >= DIRECTIONS || index < 0 || index >= ADAPT_POINTS ||
      !(value >= TRAVEL_MIN && value <= TRAVEL_MAX)) {
      return false;
    }
    points_[direction][index] = value;
    return true;
  }

private:
  double points_[DIRECTIONS][ADAPT_POINTS];
};

/// Size of the last set-point of a side that was not zero (SPD-013, SPD-016).
/**
 * A count is scaled with the point of the table of the speed the side was
 * last asked: the wheels still roll for some counts after the set-point went
 * to zero.
 */
class LastSpeed
{
public:
  /// \param[in] setpoint set-point of the side now, m/s.
  void note(double setpoint)
  {
    if (setpoint != 0.0) {
      size_ = fabs(setpoint);
    }
  }

  /// \return size of the last set-point that was not zero, m/s; 0 before any motion.
  double size() const
  {
    return size_;
  }

private:
  double size_ = 0.0;
};

/// Travel of a side summed step by step (SPD-013, SPD-016).
/** Each step keeps the travel per count it was made with: a later scale moves nothing. */
class TravelSum
{
public:
  /// \param[in] counts step of the count, signed.
  /// \param[in] metres_per_count travel of one count for this step, m.
  /// \return travel of the step, m, signed.
  double add(int64_t counts, double metres_per_count)
  {
    const double step = static_cast<double>(counts) * metres_per_count;
    travel_ += step;
    return step;
  }

  /// \return travel summed, m.
  double travel() const
  {
    return travel_;
  }

private:
  double travel_ = 0.0;
};

/// Adaptation of each side to the speed and to the terrain (SPD-013, SPD-014; BJ-FST-001).
/**
 * The travel of one count on the terrain in use comes from the tables of
 * bj::TravelTable. The coefficient of the terrain scales its distance from
 * the nominal travel: 1 as measured, 0 for the nominal wheel. The difference
 * between the sides is not a table here: it is the steering correction of
 * the machine HEADING (SPD-018).
 */
class Adaptation
{
public:
  /// \param[in] terrain new coefficient, TERRAIN_MIN to TERRAIN_MAX.
  /// \return true when it was taken.
  bool setTerrain(double terrain)
  {
    if (!(terrain >= TERRAIN_MIN && terrain <= TERRAIN_MAX)) {
      return false;
    }
    terrain_ = terrain;
    return true;
  }

  /// \return coefficient of the terrain in use.
  double terrain() const
  {
    return terrain_;
  }

  /// \param[in] scale value of the table of the travel for the direction and the speed.
  /// \return travel of one count over the nominal one: 1 - c x (1 - scale).
  double travel(double scale) const
  {
    return 1.0 - terrain_ * (1.0 - scale);
  }

  /// Set-point of a side with the steering correction (SPD-013).
  /**
   * Applied when the two sides are asked to go the same way: the right side
   * is asked a larger speed and the left a smaller one, by half the
   * correction each. With a side at zero or the sides opposed (a turn on the
   * spot) the set-points are not changed.
   */
  /// \param[in] side 0 left, 1 right.
  /// \param[in] left wanted speed of the left side, m/s.
  /// \param[in] right wanted speed of the right side, m/s.
  /// \param[in] steer steering correction, a share of the speed; positive: right side faster.
  static double setpoint(uint8_t side, double left, double right, double steer)
  {
    const double own = side == 0 ? left : right;
    if (left * right <= 0.0) {
      return own;
    }
    return own * (side == 1 ? 1.0 + 0.5 * steer : 1.0 - 0.5 * steer);
  }

private:
  double terrain_ = 1.0;
};

/// Write line 1018, the answer to the commands 158, 159 and 162 (SPD-014, SPD-022).
/// \param[in] command 158, 159 or 162.
/// \param[in] accepted true when the command was carried out.
/// \param[in] terrain terrain in use, 0 to 4.
/// \param[in] adaptation adaptation in use after the command.
/// \param[in] travel tables of the travel of the terrain in use.
/// The points of the tables are given in parts per ten thousand.
inline int formatAdaptLine(
  char * buffer, size_t size, int command, bool accepted, uint8_t terrain,
  const Adaptation & adaptation, const TravelTable & travel)
{
  int32_t k[DIRECTIONS][ADAPT_POINTS];
  for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
    for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
      k[direction][i] = static_cast<int32_t>(lround(travel.point(direction, i) * 10000.0));
    }
  }
  const int written = snprintf(
    buffer, size,
    "{\"T\":1018,\"cmd\":%d,\"ok\":%d,\"ter\":%u,\"c\":%.2f,\"kf\":[%" PRId32 ",%" PRId32
    ",%" PRId32 ",%" PRId32 ",%" PRId32 ",%" PRId32 "],\"kb\":[%" PRId32 ",%" PRId32 ",%" PRId32
    ",%" PRId32 ",%" PRId32 ",%" PRId32 "]}",
    command, accepted ? 1 : 0, static_cast<unsigned>(terrain), adaptation.terrain(), k[0][0],
    k[0][1], k[0][2], k[0][3], k[0][4], k[0][5], k[1][0], k[1][1], k[1][2], k[1][3], k[1][4],
    k[1][5]);
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Counts of the rate gyro per degree per second, at the full scale of 2000 degrees per
/// second that the library of the IMU sets (BJ-FST-001, chapter 14).
constexpr double GYRO_COUNTS_PER_DPS = 16.4;
/// Period of the machine of the heading, ms (SPD-017, SPD-018).
constexpr uint32_t HEADING_STEP_MS = 20;
/// Maximum time since a successfully decoded gyro field (SPD-017).
constexpr uint32_t GYRO_MAX_AGE_MS = 100;

/// Accepted rest estimate, kept apart from the running zero.
struct GyroZeroBlock
{
  uint32_t number = 0;
  uint32_t completed_ms = 0;
  double mean = 0.0;
  bool valid = false;
};
/// Time at rest before the zero of the gyro is read, ms (SPD-017).
constexpr uint32_t GYRO_ZERO_SETTLE_MS = 1000;
/// Readings after which the zero of the gyro is valid (SPD-017).
constexpr uint16_t GYRO_ZERO_VALID = 100;
/// Readings of the plain mean, then share of each new reading (SPD-017).
constexpr uint16_t GYRO_ZERO_MEAN = 50;
/// Gains of the heading hold: share of the speed per radian, and per radian per metre.
constexpr double HOLD_KP = 2.0;
constexpr double HOLD_KI = 2.0;
/// Largest steering correction, as a share of the speed (SPD-018, SPD-019).
constexpr double STEER_MAX = 0.10;
/// A reading farther than this from the zero is the rover being moved, counts (SPD-017).
constexpr double GYRO_ZERO_GATE = 8.0;
/// Readings at rest of one block, 5 s, from which a zero that is wrong is found again
/// (SPD-017): the zero starts again from the mean of a block when the block is steady, its
/// mean is a possible zero, and it is not the zero in use.
constexpr uint16_t GYRO_ZERO_RELEARN = 250;
/// Largest standard deviation of a steady block, counts. At rest the records of the project
/// give 2.0 to 2.5 counts, with single readings up to 33 counts away; a rover handled gives
/// tens of counts.
constexpr double GYRO_ZERO_BLOCK_SD = 4.0;
/// Least distance of the mean of a block from the zero in use for the zero to start again,
/// counts: the mean of a block is good to about 0.27 counts (the gyro gives a new value
/// about 14.4 times per second, so the 250 readings hold about 72 values: 2.25 / sqrt(72)),
/// the zero in use follows it within about one.
constexpr double GYRO_ZERO_BLOCK_DIFF = 3.0;
/// Largest size of the mean of a block that may be a zero, counts: 5 degrees per second, the
/// largest zero-rate output the maker of the gyro gives. A steady turn faster than this is
/// never taken for a zero; a slower steady turn of 5 s with the wheels still is (what
/// remains: BJ-FHA-001, F16).
constexpr double GYRO_ZERO_RELEARN_MAX = 82.0;

/// Smallest size of the set-point with a hold, m/s: below it the error of the zero of the
/// gyro bends the path more than the drift does (SPD-018; BJ-FST-001, chapter 14).
constexpr double HOLD_SPEED_MIN = 0.04;
/// What a set-point may differ from a limit of speed and still be at it, m/s. The motion of
/// the reference carries the set-point as a number of single precision, in which 0.04 is
/// 0.0399999991 and 0.20 is 0.200000003: limits on the set-point are compared in tenths of a
/// millimetre per second, with this margin (SPD-018, SPD-029).
constexpr double SETPOINT_MARGIN = 0.0005;

/// \param[in] speed a set-point, m/s.
/// \return its size in whole tenths of a millimetre per second.
inline int32_t setpointTenths(double speed)
{
  return static_cast<int32_t>(lround(fabs(speed) * 1e4));
}

/// \param[in] setpoint set-point of a side, m/s.
/// \return true when it is a speed with a hold: HOLD_SPEED_MIN or more in size, as the base
/// carries it (SPD-018).
inline bool holdSpeed(double setpoint)
{
  return setpointTenths(setpoint) >= setpointTenths(HOLD_SPEED_MIN - SETPOINT_MARGIN);
}
/// Speed from which the gains of the hold are HOLD_KP and HOLD_KI, m/s (SPD-018). The
/// correction is a share of the speed, so with fixed gains a degree of heading asks half the
/// difference of speed between the sides at half the speed; below this speed both gains
/// grow as the inverse of the speed, up to HOLD_FACTOR_MAX times.
constexpr double HOLD_FACTOR_SPEED = 0.20;
/// Largest factor on the gains of the hold (SPD-018). 2 for the first trial on the floor: the
/// law alone would give 4 at 0.05 m/s and 5 at 0.04 m/s, not tried yet (BJ-FST-001, 15).
constexpr double HOLD_FACTOR_MAX = 2.0;

/// Factor on the two gains of the hold at a set-point (SPD-018).
/// \param[in] setpoint set-point of the hold, m/s, either sign.
/// \return 1 from HOLD_FACTOR_SPEED in size; below it HOLD_FACTOR_SPEED over the size of the
/// set-point, at most HOLD_FACTOR_MAX; 1 for a value that is not a number.
inline double holdFactor(double setpoint)
{
  const double size = fabs(setpoint);
  if (!(size < HOLD_FACTOR_SPEED)) {
    return 1.0;
  }
  return size * HOLD_FACTOR_MAX > HOLD_FACTOR_SPEED ? HOLD_FACTOR_SPEED / size : HOLD_FACTOR_MAX;
}

/// Longest time step counted by the hold, s: a longer pause of the loop is not a motion.
constexpr double HOLD_STEP_MAX_S = 0.1;
/// Travel of a hold from which the table learns, m (SPD-019).
constexpr double LEARN_DISTANCE_M = 0.5;
/// Travel with the heading on the line that a hold needs at its end to be learned, m.
constexpr double LEARN_SETTLED_M = 0.3;
/// Heading within which the rover is on the line, degrees (SPD-019).
constexpr double LEARN_HEADING_DEG = 0.2;
/// Smallest size of the set-point from which the table learns, m/s (SPD-019).
constexpr double LEARN_SPEED_MIN = 0.045;
/// Travel of a leg or of a hold after which its means and its heading are taken, m (SPD-026).
constexpr double CAL_STEADY_M = 0.3;
/// Smallest change of a point of the table that is taken (SPD-019).
constexpr double LEARN_CHANGE_MIN = 0.001;
/// Time at rest before a changed table is written to the flash, ms (SPD-020).
constexpr uint32_t TRIM_SAVE_REST_MS = 2000;
/// Factory values of the table of the steering correction (SPD-020).
constexpr double TRIM_FACTORY[ADAPT_POINTS] = {0.017, 0.019, 0.024, 0.027, 0.024, 0.020};
/// Bytes of the record of the table kept in the flash (SPD-020).
constexpr size_t TRIM_RECORD_BYTES = 32;

/// \param[in] value a number.
/// \return the number within -STEER_MAX and STEER_MAX; zero for a value that is not a number,
/// so that no sum gone wrong reaches the wheels as a correction.
inline double steerLimit(double value)
{
  if (!(value == value)) {
    return 0.0;
  }
  return value > STEER_MAX ? STEER_MAX : (value < -STEER_MAX ? -STEER_MAX : value);
}

/// \param[in] reading reading of the rate gyro, counts.
/// \param[in] zero zero of the gyro, counts.
/// \return rate in degrees per second, to the left positive.
inline double gyroRate(double reading, double zero)
{
  return (reading - zero) / GYRO_COUNTS_PER_DPS;
}

/// Zero of the rate gyro, from the readings taken at rest (SPD-017).
class GyroZero
{
public:
  /// \param[in] reading reading of the gyro, counts.
  /// \return true when, after the first 50 readings, the reading is farther than the gate
  /// from the zero: the rover is being moved by hand, it is not the zero.
  bool far(double reading) const
  {
    return count_ >= GYRO_ZERO_MEAN && fabs(reading - mean_) > GYRO_ZERO_GATE;
  }

  /// \param[in] reading reading of the gyro at rest, counts.
  /// \return false when the reading was refused because it is far from the zero.
  bool add(double reading)
  {
    if (far(reading)) {
      return false;
    }
    if (count_ < GYRO_ZERO_MEAN) {
      mean_ += (reading - mean_) / static_cast<double>(count_ + 1);
    } else {
      mean_ += (reading - mean_) / static_cast<double>(GYRO_ZERO_MEAN);
    }
    if (count_ < GYRO_ZERO_VALID) {
      count_++;
    }
    return true;
  }

  /// Every reading while the rover is at rest, taken or refused by the gate. The readings
  /// are gathered in blocks of GYRO_ZERO_RELEARN. When a block is steady (standard deviation
  /// up to GYRO_ZERO_BLOCK_SD), its mean is no larger in size than GYRO_ZERO_RELEARN_MAX and
  /// is farther than GYRO_ZERO_BLOCK_DIFF from the zero in use, the zero starts again from
  /// that mean and is valid: 250 steady readings stand behind it. No single reading decides,
  /// so the spread of the gyro cannot keep a wrong zero: one that is a few counts off, where
  /// some readings fall inside the gate and some outside, is found as one far off is.
  /// \param[in] reading reading of the gyro at rest, counts.
  /// \return true when the zero started again.
  bool watch(double reading)
  {
    block_sum_ += reading;
    block_squares_ += reading * reading;
    block_count_++;
    if (block_count_ < GYRO_ZERO_RELEARN) {
      return false;
    }
    const double mean = block_sum_ / block_count_;
    const double variance = block_squares_ / block_count_ - mean * mean;
    unwatch();
    if (variance > GYRO_ZERO_BLOCK_SD * GYRO_ZERO_BLOCK_SD || fabs(mean) > GYRO_ZERO_RELEARN_MAX) {
      return false;
    }
    // A steady block is the best estimate of the zero there is (its mean is good to about
    // 0.27 counts, the running mean to 0.42): the zero is its mean, valid, whether it moved
    // or not.
    const bool again = fabs(mean - mean_) > GYRO_ZERO_BLOCK_DIFF;
    mean_ = mean;
    count_ = GYRO_ZERO_VALID;
    blocks_++;
    return again;
  }

  /// \return steady blocks taken since power-on: a rest of a calibration cycle ends when one
  /// more has been taken (SPD-024).
  uint32_t blocks() const
  {
    return blocks_;
  }

  /// The rover is no longer at rest: the block in progress is dropped.
  void unwatch()
  {
    block_sum_ = 0.0;
    block_squares_ = 0.0;
    block_count_ = 0;
  }

  /// Forget the running zero and the unfinished block, retaining the block number.
  void invalidate()
  {
    count_ = 0;
    mean_ = 0.0;
    unwatch();
  }

  /// \return true from the 100th reading.
  bool valid() const
  {
    return count_ >= GYRO_ZERO_VALID;
  }

  /// \return zero, counts; 0 before the first reading.
  double value() const
  {
    return mean_;
  }

private:
  double mean_ = 0.0;
  double block_sum_ = 0.0;
  double block_squares_ = 0.0;
  uint32_t blocks_ = 0;
  uint16_t count_ = 0;
  uint16_t block_count_ = 0;
};

/// Table of the steering correction against the speed (SPD-019, SPD-020).
class TrimTable
{
public:
  TrimTable()
  {
    factory();
  }

  /// Put the factory values back.
  void factory()
  {
    for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
      points_[i] = TRIM_FACTORY[i];
    }
  }

  /// \param[in] index point, 0 to 5.
  double point(uint8_t index) const
  {
    return points_[index];
  }

  /// \param[in] speed speed, m/s; its size is used.
  /// \return steering correction at that speed.
  double value(double speed) const
  {
    return adaptValue(points_, speed);
  }

  /// \param[in] index point, 0 to 5.
  /// \param[in] value new value, within the limit of the correction.
  /// \return true when it was taken.
  bool set(uint8_t index, double value)
  {
    if (index >= ADAPT_POINTS || !(value >= -STEER_MAX && value <= STEER_MAX)) {
      return false;
    }
    points_[index] = value;
    return true;
  }

  /// \param[in] speed speed, m/s; its size is used.
  /// \return index of the point nearest to that speed.
  static uint8_t nearest(double speed)
  {
    const double size = fabs(speed);
    uint8_t best = 0;
    for (uint8_t i = 1; i < ADAPT_POINTS; i++) {
      if (fabs(size - ADAPT_SPEEDS[i]) < fabs(size - ADAPT_SPEEDS[best])) {
        best = i;
      }
    }
    return best;
  }

  /// A hold ended: the nearest point moves by what the hold had to add to the table.
  /// \param[in] speed speed of the hold, m/s.
  /// \param[in] integral integral term of the hold at its end.
  /// \return true when the point changed; a change below LEARN_CHANGE_MIN is not taken.
  /// \param[in] any_change true in a leg of a calibration cycle: every change is taken.
  bool learn(double speed, double integral, bool any_change = false)
  {
    const uint8_t index = nearest(speed);
    const double change = integral - value(speed);
    if (change == 0.0 || (!any_change && fabs(change) < LEARN_CHANGE_MIN)) {
      return false;
    }
    points_[index] = steerLimit(points_[index] + change);
    return true;
  }

private:
  double points_[ADAPT_POINTS];
};

/// Mark of the record of the table of WV 0.96 BJ 0.9.3: "BJT1".
constexpr uint8_t TRIM_MARK[4] = {0x42, 0x4A, 0x54, 0x31};

/// \param[in] record bytes of a record.
/// \return check sum of its first 28 bytes.
inline uint32_t trimChecksum(const uint8_t * record)
{
  uint32_t sum = 0;
  for (size_t i = 0; i < TRIM_RECORD_BYTES - 4; i++) {
    sum += record[i];
  }
  return sum ^ 0xA5A5A5A5U;
}

/// Write the record of a table: mark, six values of 4 bytes, check sum (SPD-020).
/// \param[in] table table to keep.
/// \param[out] record TRIM_RECORD_BYTES bytes.
inline void encodeTrim(const TrimTable & table, uint8_t * record)
{
  memcpy(record, TRIM_MARK, sizeof(TRIM_MARK));
  for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
    const float value = static_cast<float>(table.point(i));
    uint32_t bits = 0;
    memcpy(&bits, &value, sizeof(bits));
    for (uint8_t byte = 0; byte < 4; byte++) {
      record[4 + 4 * i + byte] = static_cast<uint8_t>(bits >> (8 * byte));
    }
  }
  const uint32_t sum = trimChecksum(record);
  for (uint8_t byte = 0; byte < 4; byte++) {
    record[TRIM_RECORD_BYTES - 4 + byte] = static_cast<uint8_t>(sum >> (8 * byte));
  }
}

/// Read the record of a table. The table is changed only when the whole record is good.
/// \param[in] record bytes read from the flash.
/// \param[in] size how many bytes were read.
/// \param[out] table table to fill.
/// \return true when the record was complete, with its mark, its check sum and six values
/// within the limit.
inline bool decodeTrim(const uint8_t * record, size_t size, TrimTable * table)
{
  if (size < TRIM_RECORD_BYTES || memcmp(record, TRIM_MARK, sizeof(TRIM_MARK)) != 0) {
    return false;
  }
  uint32_t sum = 0;
  for (uint8_t byte = 0; byte < 4; byte++) {
    sum |= static_cast<uint32_t>(record[TRIM_RECORD_BYTES - 4 + byte]) << (8 * byte);
  }
  if (sum != trimChecksum(record)) {
    return false;
  }
  TrimTable read;
  for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
    uint32_t bits = 0;
    for (uint8_t byte = 0; byte < 4; byte++) {
      bits |= static_cast<uint32_t>(record[4 + 4 * i + byte]) << (8 * byte);
    }
    float value = 0.0f;
    memcpy(&value, &bits, sizeof(value));
    // A value at the limit comes back from its 4 bytes a little beyond it: it is the limit.
    const double wide = static_cast<double>(value);
    if (!(wide >= -STEER_MAX - 1e-6 && wide <= STEER_MAX + 1e-6)) {
      return false;
    }
    read.set(i, steerLimit(wide));
  }
  *table = read;
  return true;
}

/// Heading hold: the steering correction that keeps the heading (SPD-018).
/**
 * Law per metre of travel, so that it behaves the same at every speed
 * (BJ-FST-001, chapter 15): correction = integral - d x Kp x heading; the
 * integral changes by -d x Ki x heading x step of travel; d is 1 going
 * forward and -1 going backward. At regime the heading is zero and the
 * integral is what the rover needs to go straight.
 */
class HeadingHold
{
public:
  /// A hold begins: heading and travel at zero, the integral at the value of the table.
  /// \param[in] start value of the table at the speed of the hold.
  /// \param[in] setpoint set-point of the hold, m/s, either sign: it gives the factor on the
  /// two gains (holdFactor); when not given the factor is 1.
  void begin(double start, double setpoint = HOLD_FACTOR_SPEED)
  {
    factor_ = holdFactor(setpoint);
    heading_deg_ = 0.0;
    distance_m_ = 0.0;
    settled_m_ = 0.0;
    integral_ = steerLimit(start);
    direction_ = 1;
    square_sum_ = 0.0;
    steady_m_ = 0.0;
    shift_m_ = 0.0;
  }

  /// \param[in] rate_dps turn rate, degrees per second, to the left positive.
  /// \param[in] seconds time step.
  /// \param[in] metres travel in the step, not negative.
  /// \param[in] direction 1 going forward, -1 going backward.
  void step(double rate_dps, double seconds, double metres, int direction)
  {
    turn(rate_dps * seconds, metres, direction);
  }

  /// \param[in] turn_deg change of the heading in the step, degrees, to the left positive:
  /// the one of the fused heading (SPD-029).
  /// \param[in] metres travel in the step, not negative.
  /// \param[in] direction 1 going forward, -1 going backward.
  void turn(double turn_deg, double metres, int direction)
  {
    direction_ = direction < 0 ? -1 : 1;
    heading_deg_ += turn_deg;
    distance_m_ += metres;
    settled_m_ = fabs(heading_deg_) > LEARN_HEADING_DEG ? 0.0 : settled_m_ + metres;
    integral_ = steerLimit(integral_ - direction_ * factor_ * HOLD_KI * headingRad() * metres);
    shift_m_ += direction_ * headingRad() * metres;
    if (distance_m_ > CAL_STEADY_M) {
      square_sum_ += heading_deg_ * heading_deg_ * metres;
      steady_m_ += metres;
    }
  }

  /// \return true when what the hold found is taken in a leg of a calibration cycle
  /// (SPD-019): enough travel and the integral term not at its limit. The leg is run for
  /// this, so the heading over the last part of it is not asked (BJ-FST-001, chapter 19).
  bool taught() const
  {
    return distance_m_ >= LEARN_DISTANCE_M && fabs(integral_) < STEER_MAX;
  }

  /// \return root mean square of the heading after the first 0.3 m, weighted by the travel,
  /// degrees; 0 before.
  double rmsDeg() const
  {
    return steady_m_ > 0.0 ? sqrt(square_sum_ / steady_m_) : 0.0;
  }

  /// \return side shift summed from the heading and the travel, m; to the left of the
  /// direction of the motion forward positive (small angles).
  double shiftM() const
  {
    return shift_m_;
  }

  /// \return true when what the hold found may be learned (SPD-019): enough travel, the last
  /// part of it with the heading on the line, and the integral term not at its limit.
  bool converged() const
  {
    return distance_m_ >= LEARN_DISTANCE_M && settled_m_ >= LEARN_SETTLED_M &&
           fabs(integral_) < STEER_MAX;
  }

  /// \return steering correction, a share of the speed, within its limit.
  double correction() const
  {
    return steerLimit(integral_ - direction_ * factor_ * HOLD_KP * headingRad());
  }

  /// \return heading since the hold began, degrees, to the left positive.
  double headingDeg() const
  {
    return heading_deg_;
  }

  /// \return factor of the two gains of this hold, by the speed it began with (SPD-018).
  double factor() const
  {
    return factor_;
  }

  /// \return integral term: what the table learns.
  double integral() const
  {
    return integral_;
  }

  /// \return travel since the hold began, m.
  double distance() const
  {
    return distance_m_;
  }

private:
  double headingRad() const
  {
    return heading_deg_ * 3.14159265358979323846 / 180.0;
  }

  double heading_deg_ = 0.0;
  double distance_m_ = 0.0;
  double settled_m_ = 0.0;
  double integral_ = 0.0;
  double factor_ = 1.0;
  int direction_ = 1;
  double square_sum_ = 0.0;
  double steady_m_ = 0.0;
  double shift_m_ = 0.0;
};

/// Degrees in one radian.
constexpr double DEG_PER_RAD = 57.29577951308232;
/// Effective track of the rover, m: the turn of the rover for a difference of travel between
/// its sides is that difference over this length (BJ-FST-001, chapter 13: 0.33 to 0.41 m from
/// one commanded run; chapter 23: the cycles of 2026-12-11 agree with it). Used by the fused
/// heading (SPD-029) and by the side balance (SPD-030).
constexpr double FUSE_TRACK_M = 0.37;
/// Largest difference between the heading of the encoders and the fused heading, degrees
/// (SPD-029): beyond it a wheel has slipped, and the encoders start again from the heading.
constexpr double FUSE_GATE_DEG = 0.5;
/// Gains of the fused heading (SPD-029): per second on the heading, per second squared on
/// the bias of the gyro. A filter of the second order, critically damped, with a natural
/// frequency of 0.5 rad/s (BJ-FST-001, chapter 24).
constexpr double FUSE_HEADING_GAIN = 1.0;
constexpr double FUSE_BIAS_GAIN = 0.25;
/// Largest size of the bias of the gyro found in a hold, degrees per second (SPD-029): by
/// the first of the two readings of the records of 2026-12-11 the largest error of the zero
/// in motion is 0.19 (BJ-FST-001, chapter 23).
constexpr double FUSE_BIAS_MAX_DPS = 0.25;
/// Time with the bias at its limit after which the encoders are dropped for the rest of the
/// hold, s (SPD-029): the two sensors disagree steadily by more than the bias may take. The
/// side balance in use is not the one of the rover, or the zero of the gyro is off by more
/// than the limit, or both by less: the hold cannot tell, and goes on with the gyro alone.
constexpr double FUSE_DROP_S = 2.0;
/// Largest size of the set-point with which the encoders are used, m/s (SPD-029): above it
/// the gyro is the better sensor per metre of travel (BJ-FST-001, chapter 24).
constexpr double FUSE_SPEED_MAX = 0.20;
/// What is allowed above FUSE_SPEED_MAX, m/s: the set-point is carried as a number of single
/// precision by the motion of the reference, and 0.20 is there 0.200000003.
constexpr double FUSE_SPEED_MARGIN = SETPOINT_MARGIN;

/// \param[in] setpoint set-point of the hold, m/s.
/// \return true when it is a speed at which the encoders are used: FUSE_SPEED_MAX or less in
/// size, as the base carries it (SPD-029).
inline bool fuseSpeed(double setpoint)
{
  return setpointTenths(setpoint) <= setpointTenths(FUSE_SPEED_MAX + FUSE_SPEED_MARGIN);
}
/// Largest size of the side balance (SPD-028): a difference of 5 percent between the sides.
constexpr double BALANCE_MAX = 0.05;
/// Value of the field `bf` or `bb` of command 160 that says the field is not there (SPD-031).
constexpr int32_t BALANCE_FIELD_NONE = 1000000;

/// Read a side balance given by the host for one direction, field `bf` or `bb` of command
/// 160 (SPD-031).
/// \param[in] field the balance in parts per hundred thousand.
/// \param[out] balance the balance as a share, written only when the field is taken.
/// \return true when the field is within the largest size of a side balance.
inline bool balanceOfField(int32_t field, double * balance)
{
  const int32_t limit = static_cast<int32_t>(lround(BALANCE_MAX * 1e5));
  if (field < -limit || field > limit) {
    return false;
  }
  *balance = static_cast<double>(field) * 1e-5;
  return true;
}

/// Largest uncertainty of the side balance with which the encoders are used by the fused
/// heading, parts per ten thousand (SPD-029): 0.30 percent, 0.46 degrees per metre with the
/// effective track, what an error of the zero of the gyro of 0.1 degrees per second gives at
/// 0.22 m/s (BJ-FST-001, chapter 24).
constexpr uint8_t BALANCE_USE_MAX = 30;
/// Most legs behind the side balance of a direction (SPD-028, SPD-030): with that many a
/// later leg moves the balance by one part in that many, so that a balance that has moved a
/// little is followed.
constexpr uint8_t BALANCE_LEGS_MAX = 8;
/// Uncertainty of the side balance found by one leg, as a share (SPD-030): the spread of one
/// leg measured on 2026-12-11, 0.65 and 0.53 percent over the 8 legs of each direction at 0.30
/// and 0.50 m/s (BJ-FST-001, 25.10). The uncertainty of a balance is this over the root of
/// its legs: four legs give the 0.30 percent of BALANCE_USE_MAX.
constexpr double BALANCE_LEG_SIGMA = 0.0060;
/// Distance from the stored side balance beyond which a leg is far, as a share (SPD-030):
/// three times the uncertainty of one leg.
constexpr double BALANCE_FAR_SHARE = 0.0180;
/// Legs behind a stored side balance from which a leg can be far from it (SPD-030).
constexpr uint8_t BALANCE_FAR_LEGS = 4;
/// Least speed of the point of a calibration cycle whose legs count for the side balance,
/// m/s (SPD-030): below it the encoders are used in the legs, and the error of the zero of
/// the gyro weighs on a leg for too long (BJ-FST-001, 25.10).
constexpr double BALANCE_LEG_SPEED_MIN = 0.30;

/// Fused heading of a hold: the rate gyro for the fast changes, the difference of travel
/// between the sides for the slow ones (SPD-029).
/**
 * The gyro alone keeps an error of its zero for the whole hold: the heading
 * then drifts by that error times the time, and the hold steers the rover
 * off its line to cancel a turn that is not there. The encoders do not
 * drift in time: with the side balance of the terrain, the difference of
 * travel between the sides is the turn of the rover. Each step the heading
 * goes on by the rate less the bias found so far; the difference between
 * the heading of the encoders and that heading then corrects the heading a
 * little and the bias a little (a complementary filter with the bias as a
 * state; BJ-FST-001, chapter 24). A difference beyond the gate is a wheel
 * that slipped: the encoders start again from the heading and nothing is
 * corrected in that step. A bias that stays at its limit says that the two
 * sensors disagree steadily by more than the bias may take: the encoders
 * are dropped for the rest of the hold, and the heading is put to the sum
 * of the gyro alone and goes on with it. When the cause is a side balance
 * that is wrong, that takes out of the heading what the encoders had put
 * in; when it is a zero of the gyro off by more than the limit, the hold
 * is as it would have been without the encoders.
 */
class HeadingFusion
{
public:
  /// \return side balance in use in this hold; 0 when the encoders are not used.
  double balance() const
  {
    return balance_;
  }

  /// A hold begins.
  /// \param[in] encoders true when the encoders are used: the fusion is on and the side
  /// balance of the terrain in use is known well enough (SPD-029).
  /// \param[in] balance side balance of the terrain in use (SPD-028).
  void begin(bool encoders, double balance)
  {
    *this = HeadingFusion();
    // A balance that is not a number or beyond its limit is never used.
    encoders_ = encoders && fabs(balance) <= BALANCE_MAX;
    used_ = encoders_;
    balance_ = encoders_ ? balance : 0.0;
  }

  /// \param[in] rate_dps rate of the gyro less its zero, degrees per second, left positive.
  /// \param[in] seconds time step.
  /// \param[in] left_m travel of the left side in the step, m, forward positive.
  /// \param[in] right_m travel of the right side in the step, m, forward positive.
  /// \return change of the heading in the step, degrees.
  double step(double rate_dps, double seconds, double left_m, double right_m)
  {
    const double before = heading_deg_;
    gyro_deg_ += rate_dps * seconds;
    seconds_ += seconds;
    travel_m_[0] += left_m;
    travel_m_[1] += right_m;
    heading_deg_ += (rate_dps - bias_dps_) * seconds;
    if (!encoders_) {
      return heading_deg_ - before;
    }
    encoder_deg_ += ((1.0 + balance_) * right_m - left_m) / FUSE_TRACK_M * DEG_PER_RAD;
    const double error = encoder_deg_ - heading_deg_;
    if (fabs(error) > FUSE_GATE_DEG) {
      if (limit_s_ > 0.0) {
        drop();  // with the bias at its limit this is no slip: the two disagree steadily
      } else {
        encoder_deg_ = heading_deg_;
        gates_ += gates_ < UINT16_MAX ? 1 : 0;
      }
      return heading_deg_ - before;
    }
    heading_deg_ += FUSE_HEADING_GAIN * error * seconds;
    const double bias = bias_dps_ - FUSE_BIAS_GAIN * error * seconds;
    const bool limited = fabs(bias) >= FUSE_BIAS_MAX_DPS;
    bias_dps_ = !limited ? bias : (bias > 0.0 ? FUSE_BIAS_MAX_DPS : -FUSE_BIAS_MAX_DPS);
    limit_s_ = limited ? limit_s_ + seconds : 0.0;
    if (limit_s_ >= FUSE_DROP_S) {
      drop();
    }
    return heading_deg_ - before;
  }

  /// \return true while the encoders are used in this hold.
  bool encoders() const
  {
    return encoders_;
  }

  /// \return true when the encoders were used when this hold began.
  bool used() const
  {
    return used_;
  }

  /// \return true when the encoders were dropped in this hold: the two sensors disagreed
  /// steadily, the bias at its limit for FUSE_DROP_S.
  bool dropped() const
  {
    return used_ && !encoders_;
  }

  /// \return fused heading since the hold began, degrees, to the left positive.
  double headingDeg() const
  {
    return heading_deg_;
  }

  /// \return sum of the rate of the gyro times the time since the hold began, degrees: the
  /// heading as the gyro alone gives it.
  double gyroDeg() const
  {
    return gyro_deg_;
  }

  /// \return bias of the gyro found in this hold, degrees per second.
  double biasDps() const
  {
    return bias_dps_;
  }

  /// \return times the encoders started again from the heading (a slip).
  uint16_t gates() const
  {
    return gates_;
  }

  /// \return time of the steps since the hold began, s.
  double seconds() const
  {
    return seconds_;
  }

  /// \param[in] side 0 left, 1 right.
  /// \return travel of the side since the hold began, m, forward positive.
  double travelM(uint8_t side) const
  {
    return travel_m_[side];
  }

private:
  /// The encoders are no longer used in this hold; the heading is the one of the gyro alone.
  void drop()
  {
    encoders_ = false;
    heading_deg_ = gyro_deg_;
    bias_dps_ = 0.0;
    limit_s_ = 0.0;
  }

  double heading_deg_ = 0.0;
  double gyro_deg_ = 0.0;
  double encoder_deg_ = 0.0;
  double bias_dps_ = 0.0;
  double balance_ = 0.0;
  double seconds_ = 0.0;
  double limit_s_ = 0.0;
  double travel_m_[2] = {0.0, 0.0};
  uint16_t gates_ = 0;
  bool encoders_ = false;
  bool used_ = false;
};

/// What the last hold was, for the record of a leg of a calibration cycle (SPD-026).
struct HoldResult
{
  uint32_t serial;     ///< grows by one at the end of every hold.
  uint8_t direction;   ///< 0 forward, 1 backward.
  double speed;        ///< size of the set-point of the hold, m/s.
  double before;       ///< value of the table at that speed when the hold began.
  double integral;     ///< integral term at the end of the hold.
  double distance;     ///< travel of the hold, m.
  double rms_deg;      ///< root mean square of the heading after the first 0.3 m, degrees.
  double shift_m;      ///< side shift summed from the heading, m.
  bool taught;         ///< the rule of a calibration cycle would take it: enough travel, fast
                       ///< enough, the integral term not at its limit.
  bool learned;        ///< the table changed at the end of this hold (ordinary driving).
  double heading_deg;  ///< heading at the end of the hold, degrees (fused when fused is true).
  double gyro_deg;     ///< heading as the gyro alone gave it at the end of the hold, degrees.
  double seconds;      ///< time of the steps of the hold, s.
  double travel_m[2];  ///< travel of each side in the hold, m, forward positive.
  double bias_dps;     ///< bias of the gyro found in the hold, degrees per second (SPD-029).
  uint16_t gates;      ///< times the encoders started again from the heading (a slip).
  bool fused;          ///< the encoders were used when the hold began (SPD-029).
  bool dropped;        ///< they were dropped in it: the two sensors disagreed steadily.
};

/// Terrains that have a calibration of their own (SPD-023).
constexpr uint8_t TERRAINS = 5;
/// Mark of a point of the correction that was never calibrated, and largest uncertainty.
constexpr uint8_t QUALITY_NONE = 255;
constexpr uint8_t QUALITY_MAX = 250;

/// \param[in] terrain terrain, 0 to 4.
/// \return its name, as shown on the display and in line 1022; "?" for another value.
inline const char * terrainName(uint8_t terrain)
{
  static const char * const names[TERRAINS] = {
    "HARD FLOOR", "CARPET", "ASPHALT", "GRASS", "GRAVEL"};
  return terrain < TERRAINS ? names[terrain] : "?";
}

/// \param[in] direction 0 forward, 1 backward.
/// \param[in] index point, 0 to 5.
/// \return bit that says that the point of the travel was set by command 162.
inline uint16_t travelBit(uint8_t direction, uint8_t index)
{
  return static_cast<uint16_t>(1U << (direction * ADAPT_POINTS + index));
}

/// \param[in] direction 0 forward, 1 backward.
/// \return bit that says that the map of the direction was set by command 156.
inline uint16_t mapBit(uint8_t direction)
{
  return static_cast<uint16_t>(1U << (2 * ADAPT_POINTS + direction));
}

/// The calibration of one terrain (SPD-011, SPD-019, SPD-022, SPD-023, SPD-026).
struct TerrainProfile
{
  TrimTable trim[DIRECTIONS];                 ///< steering correction, per direction.
  TravelTable travel;                         ///< travel of one count, per direction.
  OutputMap map;                              ///< output against speed, per direction.
  uint8_t quality[DIRECTIONS][ADAPT_POINTS];  ///< uncertainty of each point of the correction.
  uint16_t set_bits;                          ///< what was set by command: travelBit, mapBit.
  /// Side balance of each direction of motion: travel of a count right over left, less 1.
  double balance[DIRECTIONS];
  uint8_t balance_quality[DIRECTIONS];  ///< its uncertainty, parts per ten thousand, or none.
  uint8_t balance_legs[DIRECTIONS];     ///< legs behind it; 0 when it is not known.

  TerrainProfile()
  {
    factory();
  }

  /// Put the factory values back in the two tables of the correction; no uncertainty value is
  /// left, and the two side balances are not known (SPD-021, SPD-028).
  void factoryTrim()
  {
    for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
      trim[direction].factory();
      for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
        quality[direction][i] = QUALITY_NONE;
      }
      balance[direction] = 0.0;
      balance_quality[direction] = QUALITY_NONE;
      balance_legs[direction] = 0;
    }
  }

  /// \param[in] direction 0 forward, 1 backward.
  /// \return true when the side balance of the direction is known well enough for the fused
  /// heading (SPD-029): a number within its limits with an uncertainty within
  /// BALANCE_USE_MAX, which is four legs or more behind it.
  bool balanceUsable(uint8_t direction) const
  {
    // Four legs or more, whatever uncertainty a record says (SPD-029): the firmware never
    // writes a small uncertainty with fewer legs, a tool or another version could.
    return balance_quality[direction] <= BALANCE_USE_MAX &&
           balance_legs[direction] >= BALANCE_FAR_LEGS && fabs(balance[direction]) <= BALANCE_MAX;
  }

  /// Put the factory values back in the whole calibration of the terrain.
  void factory()
  {
    factoryTrim();
    travel.factory();
    map.factory();
    set_bits = 0;
  }
};

/// Write line 1019, the answer to the commands 160 and 161 (SPD-021).
/// \param[in] command 160 or 161.
/// \param[in] accepted true when the command was carried out.
/// \param[in] state state of the machine of the heading.
/// \param[in] hold_on true while the hold is switched on.
/// \param[in] zero_valid true when the zero of the gyro is valid.
/// \param[in] zero zero of the gyro, counts.
/// \param[in] terrain terrain in use, 0 to 4.
/// \param[in] direction direction of the hold in progress or of the last one: 0 or 1.
/// \param[in] heading_deg heading of that hold, degrees.
/// \param[in] correction steering correction now, a share of the speed.
/// \param[in] forward table of the steering correction going forward.
/// \param[in] backward table of the steering correction going backward.
/// \param[in] saved true when the calibration in use is the one in the flash.
/// \param[in] fuse_on true while the fused heading is switched on (SPD-029).
/// \param[in] fused 1 when the encoders are used in that hold, 2 when they were and were
/// dropped in it, 0 when they were not.
/// \param[in] bias_dps bias of the gyro found in that hold, degrees per second.
/// \param[in] gates times the encoders started again in that hold.
/// \param[in] profile calibration of the terrain in use, for its two side balances; with
/// none they are written as not known.
/// \param[in] given true while the side balances given by the host are in use (SPD-031).
/// \param[in] given_forward the one given for the motion forward.
/// \param[in] given_backward the one given for the motion backward.
/// Correction and tables are given in parts per ten thousand, the bias in thousandths of a
/// degree per second, the side balance in parts per hundred thousand.
inline int formatHeadingLine(
  char * buffer, size_t size, int command, bool accepted, uint32_t state, bool hold_on,
  bool zero_valid, double zero, uint8_t terrain, uint8_t direction, double heading_deg,
  double correction, const TrimTable & forward, const TrimTable & backward, bool saved,
  bool fuse_on = true, uint8_t fused = 0, double bias_dps = 0.0, uint16_t gates = 0,
  const TerrainProfile * profile = nullptr, bool given = false, double given_forward = 0.0,
  double given_backward = 0.0)
{
  const TerrainProfile none;
  const TerrainProfile & shown = profile == nullptr ? none : *profile;
  double balance[DIRECTIONS];
  for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
    balance[direction] =
      shown.balance_quality[direction] == QUALITY_NONE ? 0.0 : shown.balance[direction] * 1e5;
  }
  int32_t t[DIRECTIONS][ADAPT_POINTS];
  for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
    t[0][i] = static_cast<int32_t>(lround(forward.point(i) * 10000.0));
    t[1][i] = static_cast<int32_t>(lround(backward.point(i) * 10000.0));
  }
  // A heading that rounds to zero is written without a sign.
  const double heading = fabs(heading_deg) < 0.005 ? 0.0 : heading_deg;
  const int written = snprintf(
    buffer, size,
    "{\"T\":1019,\"cmd\":%d,\"ok\":%d,\"st\":%" PRIu32
    ",\"hold\":%d,\"zv\":%d,\"zero\":%.2f,\"ter\":%u,\"d\":%u,"
    "\"th\":%.2f,\"u\":%" PRId32 ",\"tr\":[%" PRId32 ",%" PRId32 ",%" PRId32 ",%" PRId32 ",%" PRId32
    ",%" PRId32 "],\"tb\":[%" PRId32 ",%" PRId32 ",%" PRId32 ",%" PRId32 ",%" PRId32 ",%" PRId32
    "],\"saved\":%d,\"fu\":%d,\"fz\":%u,\"gb\":%ld,\"ge\":%u,\"kf\":%ld,\"uf\":%u,\"nf\":%u,"
    "\"kb\":%ld,\"ub\":%u,\"nb\":%u,\"bt\":%d,\"bf\":%ld,\"bb\":%ld}",
    command, accepted ? 1 : 0, state, hold_on ? 1 : 0, zero_valid ? 1 : 0, zero,
    static_cast<unsigned>(terrain), static_cast<unsigned>(direction), heading,
    static_cast<int32_t>(lround(correction * 10000.0)), t[0][0], t[0][1], t[0][2], t[0][3], t[0][4],
    t[0][5], t[1][0], t[1][1], t[1][2], t[1][3], t[1][4], t[1][5], saved ? 1 : 0, fuse_on ? 1 : 0,
    static_cast<unsigned>(fused), lround(bias_dps * 1000.0), static_cast<unsigned>(gates),
    lround(balance[0]), static_cast<unsigned>(shown.balance_quality[0]),
    static_cast<unsigned>(shown.balance_legs[0]), lround(balance[1]),
    static_cast<unsigned>(shown.balance_quality[1]), static_cast<unsigned>(shown.balance_legs[1]),
    given ? 1 : 0, lround(given_forward * 1e5), lround(given_backward * 1e5));
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// What the hold of one leg of a calibration cycle saw of the turn of the rover (SPD-030).
struct LegTurn
{
  double gyro_rad;  ///< heading as the gyro alone gave it, with the zero of the two rests, rad.
  double left_m;    ///< travel of the left side in the hold, m, forward positive.
  double right_m;   ///< travel of the right side in the hold, m, forward positive.
  double seconds;   ///< time of the hold, s.
};

/// Find the side balance of the direction of a leg (SPD-030).
/**
 * The turn of the rover in a leg is seen twice: by the gyro, and by the
 * encoders, with the side balance b that grows with the travel of the right
 * side:
 *   gyro = (right - left) / track + b x right / track.
 * b is the balance with which the two agree. The error of the zero of the
 * gyro in motion is not found: over a hold of T seconds an error e is in b
 * as e x T x track / right, with opposite signs in the two directions.
 * Until WV 0.96 BJ 0.9.6 the two legs of a cycle were solved together for
 * one balance and for that error; the floor showed a balance for each
 * direction (BJ-FST-001, 25.9), and two legs do not give three unknowns.
 */
/// \param[in] leg what the hold of the leg saw.
/// \param[out] balance the balance, written only when the leg is solved.
/// \return false when the right side did not travel.
inline bool legBalance(const LegTurn & leg, double * balance)
{
  if (!(fabs(leg.right_m) > 0.0)) {
    return false;
  }
  *balance = (leg.gyro_rad * FUSE_TRACK_M - (leg.right_m - leg.left_m)) / leg.right_m;
  return true;
}

/// \param[in] legs legs behind a side balance.
/// \return its uncertainty in parts per ten thousand, rounded up: BALANCE_LEG_SIGMA over the
/// root of the legs (60, 43, 35, 30 for 1 to 4 legs, 22 for 8); QUALITY_NONE with no leg.
inline uint8_t balanceLegsQuality(uint8_t legs)
{
  if (legs == 0) {
    return QUALITY_NONE;
  }
  const double parts = ceil(BALANCE_LEG_SIGMA * 1e4 / sqrt(static_cast<double>(legs)) - 1e-9);
  return parts >= QUALITY_MAX ? QUALITY_MAX : (parts < 1.0 ? 1 : static_cast<uint8_t>(parts));
}

/// What a leg did to the side balance of its direction, fields `rf` and `rb` of line 1025
/// (SPD-030). The value 6, given until WV 0.96 BJ 0.9.6, is no longer given.
enum BalanceResult : uint8_t
{
  BALANCE_NOTHING = 0,  ///< nothing found: the leg not covered by one hold, or no hold.
  BALANCE_LEARNED = 1,  ///< found and taken into the stored balance of its direction.
  BALANCE_LIMIT = 2,    ///< found beyond its limit: nothing stored.
  BALANCE_DRY = 3,      ///< found in a dry run: nothing stored.
  BALANCE_SLIP = 4,     ///< the encoders started again in the leg (a slip): nothing stored.
  BALANCE_AGAIN = 5,    ///< far from the stored value for the second leg in a row: the two
                        ///< take its place.
  BALANCE_COARSE = 7,   ///< found by a leg too slow to count: nothing stored.
  BALANCE_FAR = 8,      ///< far from the stored value: held back and remembered.
};

/// Say whether what a leg found of the side balance is refused before it is looked at, and
/// why (SPD-030). The first reason that holds is the one said, in this order: a slip seen by
/// the fused heading in the leg; a value beyond its limit; a dry run; a point too slow.
/// \param[in] gates times the encoders started again in the leg.
/// \param[in] balance what the leg found.
/// \param[in] dry true in a dry run.
/// \param[in] speed speed of the point of the cycle, m/s.
/// \param[out] why the reason, when refused.
/// \return true when nothing shall be stored.
inline bool legRefused(uint32_t gates, double balance, bool dry, double speed, BalanceResult * why)
{
  if (gates > 0) {
    *why = BALANCE_SLIP;
  } else if (!(fabs(balance) <= BALANCE_MAX)) {
    *why = BALANCE_LIMIT;
  } else if (dry) {
    *why = BALANCE_DRY;
  } else if (setpointTenths(speed) < setpointTenths(BALANCE_LEG_SPEED_MIN)) {
    *why = BALANCE_COARSE;
  } else {
    return false;
  }
  return true;
}

/// A leg held back for one direction: far from the stored side balance (SPD-030).
struct BalanceFar
{
  bool held;     ///< true while a far leg is remembered.
  double value;  ///< what that leg found.
};

/// Take what a leg found into the side balance of its direction (SPD-030).
/**
 * The balance of a direction is the mean of its legs, each with one weight,
 * BALANCE_LEGS_MAX at most behind it: from then a leg moves it by one part
 * in that many. With BALANCE_FAR_LEGS or more behind it, a leg farther than
 * BALANCE_FAR_SHARE is far: it is held back and remembered, and the stored
 * balance stays as it is, in use. A second far leg in a row that is within
 * BALANCE_FAR_SHARE of the remembered one says that the rover or the floor
 * has changed: the two take the place of the stored balance, as two legs,
 * so that it is found again with no command of the host (the owner,
 * 2026-12-11 21:31) and is not used until four legs are behind it. A leg
 * that is not far forgets the remembered one, so that one leg gone wrong
 * changes nothing. Distances are taken in parts per hundred thousand, as
 * line 1025 prints the values. A stored balance that is not a number or
 * beyond its limit, which this code never stores, is taken as not known.
 */
/// \param[in,out] profile calibration of the terrain of the cycle.
/// \param[in] direction 0 forward, 1 backward.
/// \param[in] balance what the leg found.
/// \param[in,out] far the leg held back for the direction, kept by the caller.
/// \return BALANCE_LEARNED, BALANCE_LIMIT, BALANCE_AGAIN or BALANCE_FAR.
inline BalanceResult learnLegBalance(
  TerrainProfile * profile, uint8_t direction, double balance, BalanceFar * far)
{
  if (!(fabs(balance) <= BALANCE_MAX)) {
    return BALANCE_LIMIT;
  }
  const bool known = profile->balance_quality[direction] != QUALITY_NONE &&
                     profile->balance_legs[direction] > 0 &&
                     fabs(profile->balance[direction]) <= BALANCE_MAX;
  const uint8_t legs = known ? profile->balance_legs[direction] : 0;
  // Each value in whole parts per hundred thousand first, as line 1025 prints it.
  const int32_t limit = static_cast<int32_t>(lround(BALANCE_FAR_SHARE * 1e5));
  const int32_t printed = static_cast<int32_t>(lround(balance * 1e5));
  // The stored balance is rounded only when it is known: one that is not a number is not.
  const int32_t from_stored =
    known ? printed - static_cast<int32_t>(lround(profile->balance[direction] * 1e5)) : 0;
  if (legs >= BALANCE_FAR_LEGS && (from_stored > limit || from_stored < -limit)) {
    const int32_t from_far =
      far->held ? printed - static_cast<int32_t>(lround(far->value * 1e5)) : 0;
    if (far->held && from_far <= limit && from_far >= -limit) {
      profile->balance[direction] = 0.5 * (far->value + balance);
      profile->balance_legs[direction] = 2;
      profile->balance_quality[direction] = balanceLegsQuality(2);
      far->held = false;
      return BALANCE_AGAIN;
    }
    far->held = true;
    far->value = balance;
    return BALANCE_FAR;
  }
  far->held = false;
  const uint8_t behind = legs < BALANCE_LEGS_MAX ? legs : BALANCE_LEGS_MAX - 1;
  profile->balance[direction] =
    behind == 0 ? balance
                : (static_cast<double>(behind) * profile->balance[direction] + balance) /
                    static_cast<double>(behind + 1);
  profile->balance_legs[direction] = static_cast<uint8_t>(behind + 1);
  profile->balance_quality[direction] = balanceLegsQuality(profile->balance_legs[direction]);
  return BALANCE_LEARNED;
}

/// \param[in] result what a leg did to the side balance of its direction.
/// \return true when the stored balance changed, so that the calibration is to be written.
inline bool balanceStored(BalanceResult result)
{
  return result == BALANCE_LEARNED || result == BALANCE_AGAIN;
}

/// The calibration of the base: five terrains, one in use (SPD-020, SPD-023).
/**
 * One object, built by the composition root and given by pointer to the
 * machines that read it or change it. Whoever changes it calls touch(): the
 * machine HEADING sees the count move and writes the record at rest.
 */
class Calibration
{
public:
  /// \return calibration of the terrain in use.
  TerrainProfile & active()
  {
    return profiles_[terrain_];
  }
  const TerrainProfile & active() const
  {
    return profiles_[terrain_];
  }

  /// \param[in] terrain terrain, 0 to 4.
  TerrainProfile & profile(uint8_t terrain)
  {
    return profiles_[terrain];
  }
  const TerrainProfile & profile(uint8_t terrain) const
  {
    return profiles_[terrain];
  }

  /// \return terrain in use, 0 to 4.
  uint8_t terrain() const
  {
    return terrain_;
  }

  /// Choose the terrain in use. A new choice is counted as a change.
  /// \param[in] terrain terrain, 0 to 4.
  /// \return true when it is the terrain in use after the call.
  bool select(int32_t terrain)
  {
    if (terrain < 0 || terrain >= TERRAINS) {
      return false;
    }
    if (terrain != terrain_) {
      terrain_ = static_cast<uint8_t>(terrain);
      revision_++;
    }
    return true;
  }

  /// The host chose the terrain in use (command 165). As select(), and the choice is
  /// counted also when it is the terrain already in use: the display shows it (DSP-021).
  /// \param[in] terrain terrain, 0 to 4.
  /// \return true when it is the terrain in use after the call.
  bool choose(int32_t terrain)
  {
    if (!select(terrain)) {
      return false;
    }
    choices_++;
    return true;
  }

  /// \return count of the choices of the host since the object was built.
  uint32_t choices() const
  {
    return choices_;
  }

  /// Put the factory values back in every terrain; the terrain in use stays.
  void factoryAll()
  {
    for (uint8_t terrain = 0; terrain < TERRAINS; terrain++) {
      profiles_[terrain].factory();
    }
  }

  /// Say that the calibration was changed.
  void touch()
  {
    revision_++;
  }

  /// Say that a command took the side balances of a terrain away or wrote them (command 160
  /// with 2, 3, 4 or 9): a far leg remembered before it is of a balance that is gone
  /// (SPD-030).
  void balanceCommand()
  {
    balance_commands_++;
  }

  /// \return count of those commands since the object was built.
  uint32_t balanceCommands() const
  {
    return balance_commands_;
  }

  /// The calibration was just read from a record: nothing of it is a change.
  void markRead()
  {
    revision_ = 0;
  }

  /// \return count of the changes since the object was built or read from a record.
  uint32_t revision() const
  {
    return revision_;
  }

private:
  TerrainProfile profiles_[TERRAINS];
  uint8_t terrain_ = 0;
  uint32_t revision_ = 0;
  uint32_t choices_ = 0;
  uint32_t balance_commands_ = 0;
};

/// Values of 4 bytes of one terrain in the record: 12 of the correction, 12 of the travel,
/// 8 of the maps, 2 of the side balances, forward then backward.
constexpr size_t CALIBRATION_VALUES = 34;
/// Bytes of one terrain in the record: its values, 12 uncertainties, 2 bytes of what was set,
/// then for each direction the uncertainty of its side balance and the legs behind it.
constexpr size_t CALIBRATION_BLOCK_BYTES = 4 * CALIBRATION_VALUES + 18;
/// Bytes before the first terrain: the mark, the terrain in use, 3 bytes at zero.
constexpr size_t CALIBRATION_HEAD_BYTES = 8;
/// Bytes of the record of the calibration kept in the flash (SPD-020).
constexpr size_t CALIBRATION_RECORD_BYTES =
  CALIBRATION_HEAD_BYTES + TERRAINS * CALIBRATION_BLOCK_BYTES + 4;
/// Mark of the record of the calibration: "BJC3".
constexpr uint8_t CALIBRATION_MARK[4] = {0x42, 0x4A, 0x43, 0x33};
/// The form with one side balance for both directions (WV 0.96 BJ 0.9.4 to 0.9.6): 33
/// values per terrain, the last the balance, its uncertainty and its cycles in the two last
/// bytes of the terrain, the mark "BJC2". Read whole but for the balance, which is not
/// carried into the two (FW-D-075).
constexpr size_t CALIBRATION_VALUES_2 = 33;
constexpr size_t CALIBRATION_BLOCK_BYTES_2 = 4 * CALIBRATION_VALUES_2 + 16;
constexpr size_t CALIBRATION_RECORD_BYTES_2 =
  CALIBRATION_HEAD_BYTES + TERRAINS * CALIBRATION_BLOCK_BYTES_2 + 4;
constexpr uint8_t CALIBRATION_MARK_2[4] = {0x42, 0x4A, 0x43, 0x32};
/// The form before the side balance (builds of WV 0.96 BJ 0.9.4 up to 2026-12-11): 32 values
/// per terrain, 2 bytes at zero at the end of each terrain, the mark "BJC1".
constexpr size_t CALIBRATION_VALUES_1 = 32;
constexpr size_t CALIBRATION_BLOCK_BYTES_1 = 4 * CALIBRATION_VALUES_1 + 16;
constexpr size_t CALIBRATION_RECORD_BYTES_1 =
  CALIBRATION_HEAD_BYTES + TERRAINS * CALIBRATION_BLOCK_BYTES_1 + 4;
constexpr uint8_t CALIBRATION_MARK_1[4] = {0x42, 0x4A, 0x43, 0x31};

/// What a record read from the flash was.
enum RecordKind : uint8_t
{
  RECORD_NONE = 0,    ///< missing or refused: nothing was changed.
  RECORD_OLD = 1,     ///< of the form of WV 0.96 BJ 0.9.3: the forward table of terrain 0.
  RECORD_FULL = 2,    ///< the whole calibration.
  RECORD_BEFORE = 3,  ///< the whole calibration in a form before this one: no side balance.
};

/// \param[in] bytes bytes to check.
/// \param[in] size how many.
/// \return their CRC-32 (polynomial 0xEDB88320, as in IEEE 802.3): every error of up to 32
/// bits in a row and every exchange of two different bytes changes it.
inline uint32_t crc32(const uint8_t * bytes, size_t size)
{
  uint32_t crc = 0xFFFFFFFFU;
  for (size_t i = 0; i < size; i++) {
    crc ^= bytes[i];
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc >> 1) ^ (0xEDB88320U & (0U - (crc & 1U)));
    }
  }
  return ~crc;
}

/// Bits of TerrainProfile::set_bits that have a meaning: 12 of the travel, 2 of the maps.
constexpr uint16_t SET_BITS_KNOWN = 0x3FFF;

/// \param[in] record bytes of a record of the calibration.
/// \param[in] size bytes of the record, its check sum included.
/// \return check sum of all its bytes but the last four: their CRC-32.
inline uint32_t calibrationChecksum(const uint8_t * record, size_t size = CALIBRATION_RECORD_BYTES)
{
  return crc32(record, size - 4);
}

/// \param[in] value a number.
/// \param[out] bytes its 4 bytes as a single-precision number, the least significant first.
inline void putFloat(double value, uint8_t * bytes)
{
  const float narrow = static_cast<float>(value);
  uint32_t bits = 0;
  memcpy(&bits, &narrow, sizeof(bits));
  for (uint8_t byte = 0; byte < 4; byte++) {
    bytes[byte] = static_cast<uint8_t>(bits >> (8 * byte));
  }
}

/// \param[in] bytes 4 bytes written by putFloat().
/// \return the number.
inline double getFloat(const uint8_t * bytes)
{
  uint32_t bits = 0;
  for (uint8_t byte = 0; byte < 4; byte++) {
    bits |= static_cast<uint32_t>(bytes[byte]) << (8 * byte);
  }
  float value = 0.0f;
  memcpy(&value, &bits, sizeof(value));
  return static_cast<double>(value);
}

/// Write the record of the calibration (SPD-020).
/// \param[in] calibration calibration to keep.
/// \param[out] record CALIBRATION_RECORD_BYTES bytes.
inline void encodeCalibration(const Calibration & calibration, uint8_t * record)
{
  memset(record, 0, CALIBRATION_RECORD_BYTES);
  memcpy(record, CALIBRATION_MARK, sizeof(CALIBRATION_MARK));
  record[4] = calibration.terrain();
  for (uint8_t terrain = 0; terrain < TERRAINS; terrain++) {
    const TerrainProfile & profile = calibration.profile(terrain);
    uint8_t * block = record + CALIBRATION_HEAD_BYTES + terrain * CALIBRATION_BLOCK_BYTES;
    uint8_t * tail = block + 4 * CALIBRATION_VALUES;
    for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
      for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
        const size_t at = direction * ADAPT_POINTS + i;
        putFloat(profile.trim[direction].point(i), block + 4 * at);
        putFloat(profile.travel.point(direction, i), block + 4 * (12 + at));
        tail[at] = profile.quality[direction][i];
      }
      for (uint8_t side = 0; side < 2; side++) {
        const size_t at = 24 + 4 * direction + 2 * side;
        putFloat(profile.map.side(direction, side).offset, block + 4 * at);
        putFloat(profile.map.side(direction, side).slope, block + 4 * (at + 1));
      }
    }
    tail[12] = static_cast<uint8_t>(profile.set_bits);
    tail[13] = static_cast<uint8_t>(profile.set_bits >> 8);
    for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
      // A balance that is not known is kept as zero: the record says one thing in one way.
      const bool known = profile.balance_quality[direction] != QUALITY_NONE;
      putFloat(known ? profile.balance[direction] : 0.0, block + 4 * (32 + direction));
      tail[14 + 2 * direction] = profile.balance_quality[direction];
      tail[15 + 2 * direction] = known ? profile.balance_legs[direction] : 0;
    }
  }
  const uint32_t sum = calibrationChecksum(record);
  for (uint8_t byte = 0; byte < 4; byte++) {
    record[CALIBRATION_RECORD_BYTES - 4 + byte] = static_cast<uint8_t>(sum >> (8 * byte));
  }
}

/// Read the calibration of one terrain from its bytes in a record (SPD-020).
/// \param[in] block bytes of the terrain.
/// \param[in] values values of 4 bytes of a terrain in the form of the record: 34; 33 in
/// the form with one side balance; 32 in the form before the side balance.
/// \param[out] profile calibration to fill.
/// \return false when a value is outside its limits, an uncertainty of a point is neither 0
/// to 250 nor 255, the one of a side balance is neither 1 to 250 nor 255, a side balance
/// that is known has no leg or more than BALANCE_LEGS_MAX behind it or one that is not known
/// has a value or a leg, a bit with no meaning is set, or in a form before a byte or a
/// balance breaks the rules of that form.
inline bool decodeTerrain(const uint8_t * block, size_t values, TerrainProfile * profile)
{
  const uint8_t * tail = block + 4 * values;
  for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
    for (uint8_t i = 0; i < ADAPT_POINTS; i++) {
      const size_t at = direction * ADAPT_POINTS + i;
      // A value at a limit comes back from its 4 bytes a little beyond it: it is the limit.
      const double trim = getFloat(block + 4 * at);
      const double travel = getFloat(block + 4 * (12 + at));
      if (
        !(trim >= -STEER_MAX - 1e-6 && trim <= STEER_MAX + 1e-6) ||
        !(travel >= TRAVEL_MIN - 1e-6 && travel <= TRAVEL_MAX + 1e-6)) {
        return false;
      }
      profile->trim[direction].set(i, steerLimit(trim));
      profile->travel.set(
        direction, i,
        travel < TRAVEL_MIN ? TRAVEL_MIN : (travel > TRAVEL_MAX ? TRAVEL_MAX : travel));
      const uint8_t quality = tail[at];
      if (quality > QUALITY_MAX && quality != QUALITY_NONE) {
        return false;
      }
      profile->quality[direction][i] = quality;
    }
    const double left_offset = getFloat(block + 4 * (24 + 4 * direction));
    const double left_slope = getFloat(block + 4 * (25 + 4 * direction));
    const double right_offset = getFloat(block + 4 * (26 + 4 * direction));
    const double right_slope = getFloat(block + 4 * (27 + 4 * direction));
    if (!profile->map.set(direction, left_offset, left_slope, right_offset, right_slope)) {
      return false;
    }
  }
  profile->set_bits = static_cast<uint16_t>(tail[12] | (tail[13] << 8));
  if ((profile->set_bits & ~SET_BITS_KNOWN) != 0) {
    return false;
  }
  if (values == CALIBRATION_VALUES_1) {
    return tail[14] == 0 && tail[15] == 0;  // the balance is not in this form: not known
  }
  if (values == CALIBRATION_VALUES_2) {
    // One balance for both directions: held to the rules of its form, and not carried.
    const double one = getFloat(block + 4 * 32);
    if (tail[14] == QUALITY_NONE) {
      return one == 0.0 && tail[15] == 0;
    }
    return tail[14] != 0 && tail[14] <= QUALITY_MAX && tail[15] != 0 &&
           one >= -BALANCE_MAX - 1e-6 && one <= BALANCE_MAX + 1e-6;
  }
  for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
    const double balance = getFloat(block + 4 * (32 + direction));
    const uint8_t quality = tail[14 + 2 * direction];
    const uint8_t legs = tail[15 + 2 * direction];
    if (quality == QUALITY_NONE) {
      if (!(balance == 0.0 && legs == 0)) {
        return false;
      }
      continue;
    }
    // An uncertainty is 1 to 250, and a balance that is known has 1 to 8 legs behind it.
    if (
      quality == 0 || quality > QUALITY_MAX || legs == 0 || legs > BALANCE_LEGS_MAX ||
      !(balance >= -BALANCE_MAX - 1e-6 && balance <= BALANCE_MAX + 1e-6)) {
      return false;
    }
    profile->balance[direction] =
      balance < -BALANCE_MAX ? -BALANCE_MAX : (balance > BALANCE_MAX ? BALANCE_MAX : balance);
    profile->balance_quality[direction] = quality;
    profile->balance_legs[direction] = legs;
  }
  return true;
}

/// Read a record of the calibration. The calibration is changed only when the whole record
/// is good (SPD-020).
/**
 * A record of the form of WV 0.96 BJ 0.9.3 (one table of 32 bytes) that
 * passes its own check gives the forward table of the correction of terrain
 * 0; everything else takes the factory values. A record of the form before
 * the side balance (mark "BJC1", 732 bytes) gives the whole calibration
 * with no side balance, and so does one of the form with one side balance
 * (mark "BJC2", 752 bytes), whose balance is not carried.
 */
/// \param[in] record bytes read from the flash.
/// \param[in] size how many bytes were read.
/// \param[out] calibration calibration to fill.
/// \return what the record was.
inline RecordKind decodeCalibration(const uint8_t * record, size_t size, Calibration * calibration)
{
  if (size >= TRIM_RECORD_BYTES && memcmp(record, TRIM_MARK, sizeof(TRIM_MARK)) == 0) {
    TrimTable forward;
    if (!decodeTrim(record, size, &forward)) {
      return RECORD_NONE;
    }
    *calibration = Calibration();
    calibration->profile(0).trim[0] = forward;
    return RECORD_OLD;
  }
  if (size < sizeof(CALIBRATION_MARK)) {
    return RECORD_NONE;
  }
  const bool first = memcmp(record, CALIBRATION_MARK_1, sizeof(CALIBRATION_MARK_1)) == 0;
  const bool second = memcmp(record, CALIBRATION_MARK_2, sizeof(CALIBRATION_MARK_2)) == 0;
  const bool before = first || second;
  const size_t bytes = first ? CALIBRATION_RECORD_BYTES_1
                             : (second ? CALIBRATION_RECORD_BYTES_2 : CALIBRATION_RECORD_BYTES);
  const size_t block_bytes = first ? CALIBRATION_BLOCK_BYTES_1
                                   : (second ? CALIBRATION_BLOCK_BYTES_2 : CALIBRATION_BLOCK_BYTES);
  const size_t values =
    first ? CALIBRATION_VALUES_1 : (second ? CALIBRATION_VALUES_2 : CALIBRATION_VALUES);
  if (
    size < bytes || (!before && memcmp(record, CALIBRATION_MARK, sizeof(CALIBRATION_MARK)) != 0)) {
    return RECORD_NONE;
  }
  uint32_t sum = 0;
  for (uint8_t byte = 0; byte < 4; byte++) {
    sum |= static_cast<uint32_t>(record[bytes - 4 + byte]) << (8 * byte);
  }
  if (sum != calibrationChecksum(record, bytes)) {
    return RECORD_NONE;
  }
  Calibration read;
  if (!read.select(record[4]) || record[5] != 0 || record[6] != 0 || record[7] != 0) {
    return RECORD_NONE;
  }
  for (uint8_t terrain = 0; terrain < TERRAINS; terrain++) {
    const uint8_t * block = record + CALIBRATION_HEAD_BYTES + terrain * block_bytes;
    if (!decodeTerrain(block, values, &read.profile(terrain))) {
      return RECORD_NONE;
    }
  }
  read.markRead();
  *calibration = read;
  return before ? RECORD_BEFORE : RECORD_FULL;
}

/// Period of the machine of the calibration cycle, ms (SPD-024 to SPD-027).
constexpr uint32_t CAL_STEP_MS = 20;
/// Longest time at rest in a rest of a cycle with no steady block of the gyro, ms (SPD-024):
/// three blocks and a margin. A block is 250 steps of the machine HEADING, and a step is
/// taken at the first pass 20 ms or more after the one before, so that on the board a
/// block lasts 5.01 to 5.05 s (5.25 s with passes of 3 ms). After the limit the cycle ends:
/// the zero of the gyro cannot be taken there.
constexpr uint32_t CAL_ZERO_LIMIT_MS = 16000;
/// Longest time with no command 163 or 164 during a cycle, ms (SPD-025).
constexpr uint32_t CAL_KEEPALIVE_MS = 500;
/// Longest wait for a rest, ms (SPD-025).
constexpr uint32_t CAL_REST_LIMIT_MS = 10000;
/// Time at rest with no output applied, without a break, after which the end of a cycle that
/// was cut is settled, ms (SPD-025): two windows of the speed, so that a window with counts
/// has closed if the wheels turn faster than about 5 mm/s (one count in a window).
constexpr uint32_t CAL_END_QUIET_MS = 150;
/// Time from the start of a leg after which the hold must be in force, ms (SPD-025).
constexpr uint32_t CAL_HOLD_WAIT_MS = 1000;
/// Least speed of a leg of a calibration that ends with a ramp, m/s (SPD-024; FW-D-075).
constexpr double CAL_RAMP_SPEED_MIN = 0.20;
/// Time in which the set-points of such a leg go from its speed to zero at the deceleration
/// of its ramp at the end, and from zero to its speed at its start, ms (SPD-024).
constexpr uint32_t CAL_RAMP_MS = 1000;

/// \param[in] speed speed of a leg of a calibration, m/s, above zero.
/// \return travel before the place of its stop at which its ramp begins, m: half the speed
/// times the time of the ramp; zero for a leg that stops with no ramp (SPD-024).
inline double rampDistance(double speed)
{
  return setpointTenths(speed) >= setpointTenths(CAL_RAMP_SPEED_MIN)
           ? 0.5 * speed * (static_cast<double>(CAL_RAMP_MS) * 1e-3)
           : 0.0;
}

/// \param[in] speed speed of the leg, m/s, above zero.
/// \param[in] left_m travel left to the place of the stop of the leg, m.
/// \return size of the set-points of the ramp at the end of the leg there, m/s (SPD-024;
/// FW-D-078): the square root of twice that travel times the deceleration that takes the leg
/// from its speed to zero in the time of the ramp, not above the speed and not below the
/// least speed of a hold; zero at the place of the stop and past it. By the travel and not
/// by the time: a rover that runs behind its set-points comes to the place at the least
/// speed all the same.
inline double brakeSetpoint(double speed, double left_m)
{
  if (!(left_m > 0.0) || !(speed > 0.0)) {
    return 0.0;  // at the place or past it; also a travel or a speed that is not a number
  }
  const double deceleration = speed / (static_cast<double>(CAL_RAMP_MS) * 1e-3);
  const double value = sqrt(2.0 * deceleration * left_m);
  if (value >= speed || speed <= HOLD_SPEED_MIN) {
    return speed;  // never above the speed of the leg
  }
  return value >= HOLD_SPEED_MIN ? value : HOLD_SPEED_MIN;
}

/// \param[in] speed speed of the leg, m/s, above zero.
/// \param[in] elapsed_ms time since the leg began, ms.
/// \return size of the set-points of the leg now, before the ramp at its end (SPD-024;
/// FW-D-077): for a leg that has ramps, the speed times that time over the time of the ramp,
/// not below the least speed of a hold, and the speed from the time of the ramp on; for a
/// slower leg the speed at once.
inline double riseSetpoint(double speed, uint32_t elapsed_ms)
{
  if (rampDistance(speed) <= 0.0 || elapsed_ms >= CAL_RAMP_MS) {
    return speed;
  }
  const double value = speed * static_cast<double>(elapsed_ms) / static_cast<double>(CAL_RAMP_MS);
  return value >= HOLD_SPEED_MIN ? value : HOLD_SPEED_MIN;
}

/// Limits and default of the length of a leg, mm (SPD-024). The least is 1 m: the bound of
/// the uncertainty (SPD-026) holds from a hold of about 1 m (BJ-FST-001, chapter 19).
constexpr int32_t CAL_LEG_MIN_MM = 1000;
constexpr int32_t CAL_LEG_MAX_MM = 3000;
constexpr int32_t CAL_LEG_DEFAULT_MM = 1000;
/// Answer of the rover to a commanded difference between the sides, per metre: an estimate
/// from one run forward on the hard floor at 0.10 m/s, 1.4 to 1.8, 1.2 to 2.0 with its
/// spread (BJ-FST-001, chapter 13). Used by the uncertainty of SPD-026 only.
constexpr double HOLD_ANSWER = 1.6;
/// The error left in a point after a leg is at most 1.4 times the change the leg made
/// (BJ-FST-001, chapter 19): the uncertainty counts 1.5 times the change.
constexpr double UNCERTAINTY_GAIN = 1.5;
/// Least travel of the hold of a leg for which that bound is used, m: a shorter hold gets no
/// uncertainty (BJ-FST-001, chapter 19: at the lowest answer, 0.7 per metre, the bound holds
/// from 0.98 m).
constexpr double UNCERTAINTY_MIN_M = 0.98;
/// A leg is stalled when, from this time after its start, ms, its travel is less than this
/// share of its speed times the time (SPD-025).
constexpr uint32_t CAL_STALL_MS = 2000;
constexpr double CAL_STALL_SHARE = 0.25;
/// Largest difference between a set-point read back and the one given, m/s (SPD-025): the
/// reference keeps set-points in single precision.
constexpr double CAL_SPEED_TOLERANCE = 1e-6;
/// Share of the travel of a leg that its one hold must cover for the leg to teach (SPD-026).
constexpr double CAL_HOLD_SHARE = 0.9;
/// Largest size of the heading of the hold in a leg, degrees (SPD-025): beyond it the rover
/// has left its line and the leg is ended.
constexpr double CAL_HEADING_MAX_DEG = 5.0;
/// Longest travel of a leg with the steering correction at its limit, m (SPD-025).
constexpr double CAL_LIMIT_M = 0.3;
/// The length of a leg is counted from where its hold came in force when that is within
/// this travel from the start of the leg, m (SPD-024): the hold then covers the length.
constexpr double CAL_HOLD_LATE_M = 0.05;

/// Maximum time a radio command that can affect motion may wait for the loop.
constexpr uint32_t RADIO_COMMAND_MAX_AGE_MS = 100;

constexpr uint8_t RADIO_WHEEL_ZERO = 1u;
constexpr uint8_t RADIO_WHEEL_SWITCH = 2u;
constexpr uint8_t RADIO_DEFER_SERVO = 4u;
constexpr uint8_t RADIO_CUT_OUTPUT = 8u;

/// Wait that lets the bridge take a PWM value before a direction input rises, microseconds:
/// three PWM periods, rounded up (SAF-007). The PWM driver applies a new value at the next
/// period.
inline uint32_t restartSettleUs(uint32_t pwm_hz)
{
  return pwm_hz == 0 ? 3000u : (3000000u + pwm_hz - 1u) / pwm_hz;
}

/// \return true when a UART line is one object or array and, before and after it, nothing
/// but blanks: the form of a whole line (SAF-006, FW-D-062). Text is in double or in
/// single quotes, as the JSON library of the build reads it. Whether the value parses is
/// for that library to say; this tells that nothing stands beside it.
inline bool uartLineIsOneValue(const char * line, size_t length)
{
  size_t depth = 0;
  char quote = 0;
  bool escaped = false;
  bool closed = false;
  for (size_t at = 0; at != length; at++) {
    const char byte = line[at];
    const bool blank = byte == ' ' || byte == '\t' || byte == '\r' || byte == '\n';
    if (depth == 0) {
      // Before the value only blanks and its opening; after it only blanks.
      if (!closed && (byte == '{' || byte == '[')) {
        depth = 1;
      } else if (!blank) {
        return false;
      }
    } else if (quote != 0) {
      if (escaped) {
        escaped = false;
      } else if (byte == '\\') {
        escaped = true;
      } else if (byte == quote) {
        quote = 0;
      }
    } else if (byte == '"' || byte == '\'') {
      quote = byte;
    } else if (byte == '{' || byte == '[') {
      depth++;
    } else if (byte == '}' || byte == ']') {
      closed = --depth == 0;
    }
  }
  return closed;
}

/// Maximum bytes accepted before LF on the physical UART (SAF-006).
constexpr size_t UART_LINE_MAX = 4096;

/// Offer every opening brace of a damaged line with the bytes that follow it: where a
/// whole stop is looked for when the quotes and the brackets of the line cannot be
/// trusted (FW-D-061). The visitor reads one value and tells whether it is a stop.
/// One call of the visitor per opening brace; a parser that ends at the first byte that
/// cannot follow keeps the whole search linear in the length of the line.
template <typename Visit>
bool visitUartOpenings(const char * line, size_t length, Visit visit)
{
  for (size_t at = 0; at != length; at++) {
    if (line[at] == '{' && visit(line + at, length - at)) {
      return true;
    }
  }
  return false;
}

/// UART emergency handshake. The loop owns the latch and passes an observed bridge cut.
class MotionEmergency
{
public:
  void stop()
  {
    if (!latched_) {
      tracked_ = false;
    }
    latched_ = true;
    drive_ = false;
    key_ = 0;
    reported_ = false;
  }

  void observe(uint32_t now, int64_t left, int64_t right)
  {
    if (!tracked_ || left != left_ || right != right_) {
      left_ = left;
      right_ = right;
      still_since_ = now;
      tracked_ = true;
    }
  }

  bool rearm(uint32_t now, bool bridge_off, uint32_t key)
  {
    if (!latched_ || !tracked_ || !bridge_off || now - still_since_ < 500u || key == 0) {
      return false;
    }
    latched_ = false;
    key_ = key;
    reported_ = false;
    return true;
  }

  bool restartReady(uint32_t key) const
  {
    return key_ != 0 && key == key_;
  }

  bool restart(uint32_t key)
  {
    if (!restartReady(key)) {
      return false;
    }
    key_ = 0;
    drive_ = true;
    return true;
  }

  /// \return true when a refused start with no key is to be said now: the first after a
  /// stop or a rearm, then at most once per second (SAF-007).
  bool reportRefusal(uint32_t now)
  {
    if (reported_ && now - reported_at_ < 1000u) {
      return false;
    }
    reported_ = true;
    reported_at_ = now;
    return true;
  }

  bool latched() const
  {
    return latched_;
  }
  bool canDrive() const
  {
    return drive_;
  }

private:
  bool latched_ = true;
  bool drive_ = false;
  bool tracked_ = false;
  bool reported_ = false;
  uint32_t reported_at_ = 0;
  uint32_t key_ = 0;
  uint32_t still_since_ = 0;
  int64_t left_ = 0;
  int64_t right_ = 0;
};

/// Order a radio stop against a bounded wheel action without a blocking lock.
class RadioWheelOrder
{
public:
  uint32_t stamp() const
  {
    return state_.load() & STAMP_MASK;
  }

  void postStop(uint8_t stop)
  {
    state_.fetch_or(stop);
  }

  bool tryCommand(uint32_t ticket)
  {
    const uint32_t busy = ticket | BUSY;
    return state_.compare_exchange_strong(ticket, busy);
  }

  /// Retire pending motion tickets at an authorized restart under wheel ownership.
  void invalidate()
  {
    state_.fetch_add(STAMP_STEP);
  }

  bool stopPending() const
  {
    return (state_.load() & STOP_MASK) != 0;
  }

  bool tryStop()
  {
    uint32_t state = state_.load();
    return (state & STOP_MASK) != 0 && (state & BUSY) == 0 &&
           state_.compare_exchange_strong(state, state | BUSY);
  }

  uint8_t takeStops()
  {
    const uint8_t stops = state_.fetch_and(~STOP_MASK) & STOP_MASK;
    if (stops != 0) {
      // The stop bits block admission until the owner clears them. BUSY
      // keeps that exclusion until the stop changes the generation.
      state_.fetch_add(STAMP_STEP);
    }
    return stops;
  }

  void release()
  {
    state_.fetch_and(~BUSY);
  }

private:
  static constexpr uint32_t BUSY = 16u;
  static constexpr uint32_t STOP_MASK =
    RADIO_WHEEL_ZERO | RADIO_WHEEL_SWITCH | RADIO_DEFER_SERVO | RADIO_CUT_OUTPUT;
  static constexpr uint32_t FLAG_MASK = BUSY | STOP_MASK;
  static constexpr uint32_t STAMP_STEP = FLAG_MASK + 1;
  static constexpr uint32_t STAMP_MASK = ~FLAG_MASK;
  std::atomic<uint32_t> state_{0};
};

/// One loop writer publishes a matching receive mode and MAC without blocking Wi-Fi.
class RadioReceivePolicy
{
public:
  void publish(bool receiving, bool broadcast, const uint8_t mac[6])
  {
    const uint32_t old = stamp_.fetch_or(UPDATING);
    leader_low_ = low(mac);
    leader_high_ = high(mac);
    const uint32_t flags = (receiving ? RECEIVING : 0u) | (broadcast ? BROADCAST : 0u);
    stamp_ = ((old & ~FLAGS) + FLAGS + 1u) | flags;
  }

  bool admit(const uint8_t mac[6], uint32_t & ticket) const
  {
    ticket = stamp_.load();
    return ((ticket & (UPDATING | RECEIVING)) == RECEIVING) &&
           ((ticket & BROADCAST) != 0u ||
            (leader_low_.load() == low(mac) && leader_high_.load() == high(mac))) &&
           current(ticket);
  }

  bool current(uint32_t ticket) const
  {
    return (ticket & (UPDATING | RECEIVING)) == RECEIVING && stamp_.load() == ticket;
  }

private:
  static uint32_t low(const uint8_t mac[6])
  {
    return static_cast<uint32_t>(mac[0]) | (static_cast<uint32_t>(mac[1]) << 8) |
           (static_cast<uint32_t>(mac[2]) << 16) | (static_cast<uint32_t>(mac[3]) << 24);
  }

  static uint32_t high(const uint8_t mac[6])
  {
    return static_cast<uint32_t>(mac[4]) | (static_cast<uint32_t>(mac[5]) << 8);
  }

  static constexpr uint32_t RECEIVING = 1u;
  static constexpr uint32_t BROADCAST = 2u;
  static constexpr uint32_t UPDATING = 4u;
  static constexpr uint32_t FLAGS = RECEIVING | BROADCAST | UPDATING;
  std::atomic<uint32_t> stamp_{0};
  std::atomic<uint32_t> leader_low_{0};
  std::atomic<uint32_t> leader_high_{0};
};

struct RadioCommand
{
  char text[210] = {};
  uint32_t stamp = 0;
  uint32_t received_ms = 0;
  uint32_t wheel_stamp = 0;
  uint32_t policy_stamp = 0;
};

/// One producer (radio callback), one consumer (main loop), with no wait.
class RadioMailbox
{
public:
  bool offer(
    const char * text, uint32_t stamp, uint32_t now, uint32_t wheel_stamp = 0,
    uint32_t policy_stamp = 0)
  {
    if (ready_.load(std::memory_order_acquire)) {
      return false;
    }
    strncpy(command_.text, text, sizeof(command_.text) - 1);
    command_.stamp = stamp;
    command_.received_ms = now;
    command_.wheel_stamp = wheel_stamp;
    command_.policy_stamp = policy_stamp;
    ready_.store(true, std::memory_order_release);
    return true;
  }

  bool take(RadioCommand & command)
  {
    if (!ready_.load(std::memory_order_acquire)) {
      return false;
    }
    command = command_;
    ready_.store(false, std::memory_order_release);
    return true;
  }

private:
  RadioCommand command_;
  std::atomic<bool> ready_{false};
};

/// Odd stamps cover the cycle and its settling interval.
inline bool radioCommandExpired(const RadioCommand & command, uint32_t stamp, uint32_t now)
{
  return (command.stamp & 1u) != 0u || command.stamp != stamp ||
         static_cast<uint32_t>(now - command.received_ms) > RADIO_COMMAND_MAX_AGE_MS;
}

/// \param[in] command field T of a command of the reference (not one of 150 to 166).
/// \return true when the command is carried out also while a calibration cycle runs: the
/// two that stop the wheels (0, 115), whose own lines end the cycle; three readings (126,
/// 130, 139); and four settings of the lines that the base sends (131 feedback flow, 142
/// its interval, 143 the echo, 605 the kind of prints), which change nothing of the motion.
/// Every other command of the reference is not carried out during a cycle and ends it
/// (SPD-025): among them are the ones that would hold the loop with the wheels driven.
inline bool cycleLets(int command)
{
  switch (command) {
    case 0:
    case 115:
    case 126:
    case 130:
    case 131:
    case 139:
    case 142:
    case 143:
    case 605:
      return true;
    default:
      return false;
  }
}
/// Radio reads and writes of wheel state and periodic feedback belong to the loop.
inline bool radioUsesLoop(int command)
{
  switch (command) {
    case 0:
    case 115:
      return false;  // stop publication has its own path
    case 1:
    case 2:
    case 11:
    case 13:
    case 127:
    case 128:
    case 129:
    case 136:
    case 138:
    case 140:
    case 300:
    case 301:
    case 900:
      return true;
    default:
      return cycleLets(command);
  }
}

inline bool radioMaintenance(int command)
{
  return command == 127 || command == 129 || command == 140 || command == 900;
}

inline bool validWheelDemand(double left, double right, double limit)
{
  return fabs(left) <= limit && fabs(right) <= limit;
}

/// Field `lrn` of line 1021.
constexpr uint8_t LEG_NO_HOLD = 0;  ///< no hold at this speed.
constexpr uint8_t LEG_LEARNED = 1;  ///< the table learned.
constexpr uint8_t LEG_NOTHING = 2;  ///< nothing learned.
constexpr uint8_t LEG_DRY_RUN = 3;  ///< a dry run: nothing is learned or stored.

/// Result of a calibration cycle, field `res` of line 1020 (SPD-027).
enum CalResult : uint8_t
{
  CAL_NONE = 0,            ///< no cycle since power-on.
  CAL_RUNNING = 1,         ///< a cycle is in progress.
  CAL_DONE = 2,            ///< the last cycle was completed.
  CAL_NOT_AT_REST = 10,    ///< start refused: the rover is not at rest.
  CAL_INPUT = 11,          ///< start refused: the input of the regulator is not 3.
  CAL_NO_HOLD = 12,        ///< no start or cycle ended: hold off, or no zero of the gyro.
  CAL_BAD_FIELD = 13,      ///< start refused: a field outside its limits.
  CAL_BUSY = 14,           ///< start refused: a cycle already runs.
  CAL_NOT_READY = 15,      ///< start refused: the machine of the heading is not in IDLE.
  CAL_STOPPED = 20,        ///< ended by command 163 with cmd 0.
  CAL_KEEPALIVE = 21,      ///< ended: no command 163 or 164 for 500 ms.
  CAL_FOREIGN = 22,        ///< ended: a motion command of another source, or the time-out.
  CAL_LEG_TIME = 23,       ///< ended: a leg too long in time.
  CAL_HOLD_LOST = 24,      ///< ended: the heading hold not in force.
  CAL_NO_REST = 25,        ///< ended: a rest not reached.
  CAL_INPUT_CHANGED = 26,  ///< ended: the input of the regulator no longer 3.
  CAL_EMERGENCY = 27,      ///< ended or refused: an emergency or an error of the machine.
  CAL_SPEED = 28,          ///< ended: the base did not take the set-point given.
  CAL_STALL = 29,          ///< ended: a side of the rover does not advance.
  CAL_HEADING = 30,        ///< ended: the heading of the hold beyond its limit.
  CAL_LIMIT = 31,          ///< ended: the steering correction at its limit for too long.
};

/// Phase of a calibration cycle as the display says it (DSP-021).
enum RunPhase : uint8_t
{
  RUN_NONE = 0,
  RUN_OUT = 1,
  RUN_BACK = 2,
  RUN_REST = 3,
};

/// \param[in] travel_m size of the travel of a leg so far, m.
/// \param[in] speed speed of the leg, m/s.
/// \param[in] elapsed_ms time since the start of the leg, ms.
/// \return true when the rover does not advance: from 2 s, less than a quarter of the travel
/// that the speed asks (SPD-025).
inline bool legStalled(double travel_m, double speed, uint32_t elapsed_ms)
{
  return elapsed_ms >= CAL_STALL_MS &&
         travel_m < CAL_STALL_SHARE * speed * (static_cast<double>(elapsed_ms) / 1000.0);
}

/// \param[in] length_m length of a leg, m.
/// \param[in] speed speed of the leg, m/s, above zero.
/// \return longest time the leg may last, ms: twice its length over its speed, plus 3 s.
inline uint32_t legTimeLimitMs(double length_m, double speed)
{
  return static_cast<uint32_t>(lround(2000.0 * length_m / speed)) + 3000U;
}

/// Uncertainty of a point of the correction after a leg (SPD-026).
/// \param[in] change difference between the integral term at the end of the leg and the value
/// the table had before it, a share of the speed.
/// \param[in] zero_shift change of the zero of the gyro across the leg, counts.
/// \param[in] speed speed of the leg, m/s.
/// \param[in] hold_m travel of the hold of the leg, m.
/// \return 1.5 x size of the change + size of the change of the zero in rad/s over
/// (speed x 1.6 per metre), in parts per ten thousand, at most 250; QUALITY_NONE for a hold
/// shorter than UNCERTAINTY_MIN_M.
inline uint8_t uncertainty(double change, double zero_shift, double speed, double hold_m)
{
  if (!(speed > 0.0)) {
    return QUALITY_MAX;
  }
  if (hold_m < UNCERTAINTY_MIN_M) {
    return QUALITY_NONE;
  }
  const double zero_rad_s = fabs(zero_shift) / GYRO_COUNTS_PER_DPS * 3.14159265358979323846 / 180.0;
  const double parts = (UNCERTAINTY_GAIN * fabs(change) + zero_rad_s / (speed * HOLD_ANSWER)) * 1e4;
  return parts >= QUALITY_MAX ? QUALITY_MAX : static_cast<uint8_t>(lround(parts));
}

/// Means of a leg of a calibration cycle after its first 0.3 m (SPD-026).
class LegSums
{
public:
  /// A leg begins.
  void begin()
  {
    *this = LegSums();
  }

  /// \param[in] travel_m travel of the leg so far, m.
  /// \param[in] speed_left windowed speed of the left side, m/s.
  /// \param[in] speed_right windowed speed of the right side, m/s.
  /// \param[in] output_left output applied to the left side.
  /// \param[in] output_right output applied to the right side.
  /// \param[in] supply_mv supply voltage, mV.
  void add(
    double travel_m, double speed_left, double speed_right, double output_left, double output_right,
    double supply_mv)
  {
    if (travel_m < CAL_STEADY_M) {
      return;
    }
    speed_[0] += fabs(speed_left);
    speed_[1] += fabs(speed_right);
    output_[0] += fabs(output_left);
    output_[1] += fabs(output_right);
    supply_ += supply_mv;
    samples_++;
  }

  /// \return steps counted.
  uint32_t samples() const
  {
    return samples_;
  }

  /// \param[in] side 0 left, 1 right.
  /// \return mean size of the windowed speed, m/s; 0 with no step counted.
  double speed(uint8_t side) const
  {
    return samples_ > 0 ? speed_[side] / samples_ : 0.0;
  }

  /// \param[in] side 0 left, 1 right.
  /// \return mean size of the applied output; 0 with no step counted.
  double output(uint8_t side) const
  {
    return samples_ > 0 ? output_[side] / samples_ : 0.0;
  }

  /// \return mean supply voltage, mV; 0 with no step counted.
  double supplyMv() const
  {
    return samples_ > 0 ? supply_ / samples_ : 0.0;
  }

private:
  double speed_[2] = {0.0, 0.0};
  double output_[2] = {0.0, 0.0};
  double supply_ = 0.0;
  uint32_t samples_ = 0;
};

/// Record of one leg of a calibration cycle (SPD-026).
struct LegRecord
{
  uint8_t terrain;       ///< terrain in use.
  uint8_t point;         ///< point of the tables, 0 to 5.
  uint8_t direction;     ///< 0 forward, 1 backward.
  int64_t counts[2];     ///< size of the counts of each side in the leg.
  double travel_m;       ///< travel summed by the base from the start of the leg to rest, m.
  double rollout_m;      ///< part of it made after the stop was commanded, m.
  uint32_t duration_ms;  ///< duration of the leg, ms.
  double speed[2];       ///< mean size of the windowed speed after 0.3 m, m/s.
  double output[2];      ///< mean size of the applied output after 0.3 m.
  double supply_mv;      ///< mean supply voltage after 0.3 m, mV.
  double integral;       ///< integral term of the hold at the end of the leg.
  double change;         ///< its difference from the value of the table before the leg.
  double rms_deg;        ///< root mean square of the heading after 0.3 m, degrees.
  double shift_m;        ///< side shift summed from the heading, m.
  double zero_shift;     ///< change of the zero of the gyro across the leg, counts.
  uint8_t learned;       ///< LEG_NO_HOLD, LEG_LEARNED, LEG_NOTHING or LEG_DRY_RUN.
  uint8_t quality;       ///< uncertainty, or QUALITY_NONE.
  double heading_deg;    ///< heading at the end of the hold of the leg, degrees (SPD-029).
  double gyro_deg;       ///< the same as the gyro alone gave it, degrees.
  double bias_dps;       ///< bias of the gyro found in the hold, degrees per second.
  uint16_t gates;        ///< times the encoders started again in the hold (a slip).
  uint8_t fused;         ///< 1 the encoders used in the hold, 2 used and dropped, 0 not.
};

/// Write line 1020, the state of the calibration (SPD-027).
/// \param[in] command 163, 164, or 0 when the line is sent at the end of a cycle.
/// \param[in] accepted true when the command was carried out.
/// \param[in] state state of the machine CALIB.
/// \param[in] terrain terrain of the cycle in progress or of the last one.
/// \param[in] point its point.
/// \param[in] direction its direction now.
/// \param[in] result one of CalResult.
/// \param[in] cycles cycles completed since power-on.
/// \param[in] travel_mm travel of the leg in progress or of the last one, mm.
/// \param[in] taking true while the commands of the reference are not carried out.
inline int formatCalLine(
  char * buffer, size_t size, int command, bool accepted, uint32_t state, uint8_t terrain,
  uint8_t point, uint8_t direction, uint8_t result, uint32_t cycles, int32_t travel_mm, bool taking)
{
  const int written = snprintf(
    buffer, size,
    "{\"T\":1020,\"cmd\":%d,\"ok\":%d,\"st\":%" PRIu32
    ",\"ter\":%u,\"i\":%u,\"d\":%u,\"res\":%u,\"n\":%" PRIu32 ",\"mm\":%" PRId32 ",\"tk\":%d}",
    command, accepted ? 1 : 0, state, static_cast<unsigned>(terrain), static_cast<unsigned>(point),
    static_cast<unsigned>(direction), static_cast<unsigned>(result), cycles, travel_mm,
    taking ? 1 : 0);
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Write line 1021, the record of a leg (SPD-026).
inline int formatLegLine(char * buffer, size_t size, const LegRecord & leg)
{
  const int written = snprintf(
    buffer, size,
    "{\"T\":1021,\"ter\":%u,\"i\":%u,\"d\":%u,\"nl\":%" PRId64 ",\"nr\":%" PRId64
    ",\"mm\":%ld,\"ro\":%ld,\"ms\":%" PRIu32
    ",\"vl\":%ld,\"vr\":%ld,\"ol\":%ld,\"or\":%ld,\"mv\":%ld,\"u\":%ld,\"du\":%ld,\"hr\":%ld,"
    "\"ys\":%ld,\"zs\":%ld,\"lrn\":%u,\"q\":%u,\"th\":%ld,\"gy\":%ld,\"gb\":%ld,\"ge\":%u,"
    "\"fz\":%u}",
    static_cast<unsigned>(leg.terrain), static_cast<unsigned>(leg.point),
    static_cast<unsigned>(leg.direction), leg.counts[0], leg.counts[1],
    lround(leg.travel_m * 1000.0), lround(leg.rollout_m * 1000.0), leg.duration_ms,
    lround(leg.speed[0] * 1000.0), lround(leg.speed[1] * 1000.0), lround(leg.output[0]),
    lround(leg.output[1]), lround(leg.supply_mv), lround(leg.integral * 1e4),
    lround(leg.change * 1e4), lround(leg.rms_deg * 100.0), lround(leg.shift_m * 1000.0),
    lround(leg.zero_shift / GYRO_COUNTS_PER_DPS * 1000.0), static_cast<unsigned>(leg.learned),
    static_cast<unsigned>(leg.quality), lround(leg.heading_deg * 100.0),
    lround(leg.gyro_deg * 100.0), lround(leg.bias_dps * 1000.0), static_cast<unsigned>(leg.gates),
    static_cast<unsigned>(leg.fused));
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Write line 1022, the terrain in use and what of it is calibrated (SPD-023).
/// \param[in] command 165 or 166.
/// \param[in] accepted true when the command was carried out.
/// \param[in] calibration calibration of the base.
/// \param[in] saved true when the calibration in use is the one in the flash.
inline int formatTerrainLine(
  char * buffer, size_t size, int command, bool accepted, const Calibration & calibration,
  bool saved)
{
  const TerrainProfile & profile = calibration.active();
  const uint8_t (*q)[ADAPT_POINTS] = profile.quality;
  const int written = snprintf(
    buffer, size,
    "{\"T\":1022,\"cmd\":%d,\"ok\":%d,\"ter\":%u,\"name\":\"%s\",\"qf\":[%u,%u,%u,%u,%u,%u],"
    "\"qb\":[%u,%u,%u,%u,%u,%u],\"ks\":%u,\"ms\":%u,\"saved\":%d,\"kf\":%ld,\"uf\":%u,"
    "\"nf\":%u,\"kb\":%ld,\"ub\":%u,\"nb\":%u}",
    command, accepted ? 1 : 0, static_cast<unsigned>(calibration.terrain()),
    terrainName(calibration.terrain()), static_cast<unsigned>(q[0][0]),
    static_cast<unsigned>(q[0][1]), static_cast<unsigned>(q[0][2]), static_cast<unsigned>(q[0][3]),
    static_cast<unsigned>(q[0][4]), static_cast<unsigned>(q[0][5]), static_cast<unsigned>(q[1][0]),
    static_cast<unsigned>(q[1][1]), static_cast<unsigned>(q[1][2]), static_cast<unsigned>(q[1][3]),
    static_cast<unsigned>(q[1][4]), static_cast<unsigned>(q[1][5]),
    static_cast<unsigned>(profile.set_bits & 0x0FFFU),
    static_cast<unsigned>((profile.set_bits >> 12) & 0x3U), saved ? 1 : 0,
    lround((profile.balance_quality[0] == QUALITY_NONE ? 0.0 : profile.balance[0]) * 1e5),
    static_cast<unsigned>(profile.balance_quality[0]),
    static_cast<unsigned>(profile.balance_legs[0]),
    lround((profile.balance_quality[1] == QUALITY_NONE ? 0.0 : profile.balance[1]) * 1e5),
    static_cast<unsigned>(profile.balance_quality[1]),
    static_cast<unsigned>(profile.balance_legs[1]));
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// \param[in] value a number.
/// \param[in] limit largest size of the number given.
/// \return the number within the limit; the limit for one that is not a number, so that
/// what is printed of it always fits its field.
inline double limitedSize(double value, double limit)
{
  if (!(value < limit)) {
    return limit;
  }
  return value < -limit ? -limit : value;
}

/// Write line 1025, what the two legs of a calibration cycle found of the side balance of
/// their direction (SPD-030).
/// \param[in] terrain terrain of the cycle.
/// \param[in] point its point.
/// \param[in] forward what the leg forward did, one of BalanceResult.
/// \param[in] found_forward what it found; written as zero with BALANCE_NOTHING and
/// BALANCE_SLIP.
/// \param[in] backward what the leg backward did.
/// \param[in] found_backward what it found.
/// \param[in] profile calibration of the terrain after the cycle.
/// A side balance is given in parts per hundred thousand, its uncertainty in parts per ten
/// thousand; what a leg found is given within 99999 in size. `use` says which of the two
/// stored balances the fused heading may use: 1 forward, 2 backward, 3 both.
inline int formatBalanceLine(
  char * buffer, size_t size, uint8_t terrain, uint8_t point, BalanceResult forward,
  double found_forward, BalanceResult backward, double found_backward,
  const TerrainProfile & profile)
{
  const BalanceResult result[DIRECTIONS] = {forward, backward};
  const double found[DIRECTIONS] = {found_forward, found_backward};
  double seen[DIRECTIONS];
  double stored[DIRECTIONS];
  for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
    const bool has = result[direction] != BALANCE_NOTHING && result[direction] != BALANCE_SLIP;
    seen[direction] = has ? limitedSize(found[direction] * 1e5, 99999.0) : 0.0;
    stored[direction] =
      profile.balance_quality[direction] == QUALITY_NONE ? 0.0 : profile.balance[direction] * 1e5;
  }
  const int written = snprintf(
    buffer, size,
    "{\"T\":1025,\"ter\":%u,\"i\":%u,\"rf\":%u,\"ef\":%ld,\"rb\":%u,\"eb\":%ld,\"kf\":%ld,"
    "\"uf\":%u,\"nf\":%u,\"kb\":%ld,\"ub\":%u,\"nb\":%u,\"use\":%d}",
    static_cast<unsigned>(terrain), static_cast<unsigned>(point), static_cast<unsigned>(forward),
    lround(seen[0]), static_cast<unsigned>(backward), lround(seen[1]), lround(stored[0]),
    static_cast<unsigned>(profile.balance_quality[0]),
    static_cast<unsigned>(profile.balance_legs[0]), lround(stored[1]),
    static_cast<unsigned>(profile.balance_quality[1]),
    static_cast<unsigned>(profile.balance_legs[1]),
    (profile.balanceUsable(0) ? 1 : 0) + (profile.balanceUsable(1) ? 2 : 0));
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// First point of the tables that the heading hold can calibrate: 0.05 m/s (SPD-018).
constexpr uint8_t CAL_FIRST_HELD_POINT = 1;

/// Write the first line of screen 4 with the inputs 1, 2 and 3 (DSP-021).
/**
 * For each direction how many of the five points from 0.05 m/s have a
 * uncertainty, then the largest of those uncertainties as a percentage of the
 * speed, as in "CAL  F5 B3 0.24%"; "CAL  F0 B0 --" when no point has one.
 */
/// \param[in] profile calibration of the terrain in use.
inline int formatTerrainCal(char * buffer, size_t size, const TerrainProfile & profile)
{
  unsigned done[DIRECTIONS] = {0, 0};
  int worst = -1;
  for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
    for (uint8_t i = CAL_FIRST_HELD_POINT; i < ADAPT_POINTS; i++) {
      const uint8_t quality = profile.quality[direction][i];
      if (quality != QUALITY_NONE) {
        done[direction]++;
        worst = quality > worst ? quality : worst;
      }
    }
  }
  if (worst < 0) {
    return snprintf(buffer, size, "CAL  F%u B%u --", done[0], done[1]);
  }
  return snprintf(
    buffer, size, "CAL  F%u B%u %d.%02d%%", done[0], done[1], worst / 100, worst % 100);
}

/// Write the second line of screen 4 during a cycle, as in "RUN  0.10 OUT" (DSP-021).
/// \param[in] speed speed of the cycle, m/s.
/// \param[in] phase phase of the cycle.
inline int formatTerrainRun(char * buffer, size_t size, double speed, RunPhase phase)
{
  const char * word = phase == RUN_OUT ? "OUT" : (phase == RUN_BACK ? "BACK" : "REST");
  return snprintf(buffer, size, "RUN  %.2f %s", speed, word);
}

/// Output given to the motor driver with the input of the map (SPD-010).
/**
 * The feed-forward term plus the correction of the regulator, within the full
 * scale, as a whole number. There is no dead zone: the map already holds the
 * output that overcomes the friction. Nothing is applied at rest with a
 * set-point of zero.
 */
/// \param[in] feed feed-forward term of the map.
/// \param[in] correction output of the regulator.
/// \param[in] resting true when the set-point is zero and the measured speed is zero.
/// \return output applied, a whole number from -255 to 255.
inline int32_t mappedOutput(double feed, double correction, bool resting)
{
  if (resting) {
    return 0;
  }
  const double sum = feed + correction;
  const double limited = sum > OUTPUT_FULL_SCALE
                           ? OUTPUT_FULL_SCALE
                           : (sum < -OUTPUT_FULL_SCALE ? -OUTPUT_FULL_SCALE : sum);
  return static_cast<int32_t>(lround(limited));
}

/// Least share of the integral gain of command 2 that the regulator of a side uses
/// (SPD-033; FW-D-076: a quarter, 500 of the 2000 of power-on).
constexpr double KI_SHARE_MIN = 0.25;
/// Size of the set-point from which that least share is used, m/s (SPD-033): with the whole
/// gain at 0.30 m/s and more the rover sprints at the start (record of 7419288 on the floor).
constexpr double KI_SHARE_MIN_SPEED = 0.30;

/// \param[in] setpoint set-point of a side, m/s.
/// \return share of the integral gain of command 2 with which the regulator of the side
/// computes (SPD-033): 1 up to 0.075 m/s in size (the least share times its speed), that
/// speed over the size from there to 0.30 m/s, a quarter from 0.30 m/s.
inline double integralShare(double setpoint)
{
  const double size = fabs(setpoint);
  const double full = KI_SHARE_MIN * KI_SHARE_MIN_SPEED;
  if (size <= full) {
    return 1.0;
  }
  const double share = full / size;
  return share > KI_SHARE_MIN ? share : KI_SHARE_MIN;
}

/// Speed regulator used with the windowed and the period-based input (SPD-006, SPD-007).
/**
 * Same law as the library of the reference (proportional on the error, sum
 * of the integral limited, output limited), with the gains given per second
 * and the period passed at every computation: the gains set by command 2
 * keep their meaning at any period.
 */
class Regulator
{
public:
  /// \param[in] kp proportional gain.
  /// \param[in] ki integral gain, per second.
  /// \param[in] kd derivative gain, seconds.
  void setGains(double kp, double ki, double kd)
  {
    // Refused: a gain below zero, and one that is not a number (the comparison is then false).
    if (!(kp >= 0.0) || !(ki >= 0.0) || !(kd >= 0.0)) {
      return;
    }
    kp_ = kp;
    ki_ = ki;
    kd_ = kd;
  }

  /// \param[in] low least output.
  /// \param[in] high largest output.
  void setLimits(double low, double high)
  {
    if (low >= high) {
      return;
    }
    low_ = low;
    high_ = high;
  }

  /// Start from rest: no sum, no step of the derivative.
  /// \param[in] input speed now.
  void reset(double input)
  {
    sum_ = 0.0;
    last_input_ = input;
    output_ = 0.0;
  }

  /// \param[in] setpoint wanted speed, m/s.
  /// \param[in] input measured speed, m/s.
  /// \param[in] period_s time since the previous computation, seconds.
  /// \return output, within the limits.
  double compute(double setpoint, double input, double period_s)
  {
    if (period_s <= 0.0) {
      return output_;
    }
    const double error = setpoint - input;
    const double step = input - last_input_;
    sum_ = clamp(sum_ + ki_ * period_s * error);
    output_ = clamp(kp_ * error + sum_ - kd_ / period_s * step);
    last_input_ = input;
    return output_;
  }

  /// \return last output.
  double output() const
  {
    return output_;
  }

private:
  double clamp(double value) const
  {
    return value > high_ ? high_ : (value < low_ ? low_ : value);
  }

  double kp_ = 20.0;
  double ki_ = 2000.0;
  double kd_ = 0.0;
  double low_ = -255.0;
  double high_ = 255.0;
  double sum_ = 0.0;
  double last_input_ = 0.0;
  double output_ = 0.0;
};

/// Longest pass of the main loop since power-on (TIM-008).
class PassTimer
{
public:
  /// \param[in] now_us time of the board at the start of a pass, microseconds.
  void pass(int64_t now_us)
  {
    if (primed_) {
      last_us_ = static_cast<uint32_t>(now_us - prev_us_);
      if (last_us_ > longest_us_) {
        longest_us_ = last_us_;
      }
    }
    prev_us_ = now_us;
    primed_ = true;
  }

  /// \return time of the last pass in microseconds; zero before the second pass.
  uint32_t lastUs() const
  {
    return last_us_;
  }

  /// \return longest pass in microseconds.
  uint32_t longestUs() const
  {
    return longest_us_;
  }

private:
  int64_t prev_us_ = 0;
  uint32_t longest_us_ = 0;
  uint32_t last_us_ = 0;
  bool primed_ = false;
};

/// Width of a bin of the statistics of the pass time, microseconds (DIA-010).
constexpr uint32_t PASS_BIN_US = 250;
/// Bins of the statistics of the pass time; the last one holds every longer pass.
constexpr uint8_t PASS_BINS = 64;

/// Statistics of the pass time of the loop, kept while the diagnostics ask for them (DIA-010).
class PassHistogram
{
public:
  /// Start from zero.
  void reset()
  {
    for (uint8_t index = 0; index < PASS_BINS; index++) {
      bins_[index] = 0;
    }
    sum_us_ = 0;
    count_ = 0;
    least_us_ = 0;
    longest_us_ = 0;
  }

  /// \param[in] pass_us time of one pass, microseconds.
  void add(uint32_t pass_us)
  {
    const uint32_t index = pass_us / PASS_BIN_US;
    bins_[index < PASS_BINS ? index : PASS_BINS - 1]++;
    if (count_ == 0 || pass_us < least_us_) {
      least_us_ = pass_us;
    }
    if (pass_us > longest_us_) {
      longest_us_ = pass_us;
    }
    sum_us_ += pass_us;
    count_++;
  }

  uint32_t count() const
  {
    return count_;
  }
  uint32_t leastUs() const
  {
    return least_us_;
  }
  uint32_t longestUs() const
  {
    return longest_us_;
  }
  uint64_t sumUs() const
  {
    return sum_us_;
  }
  /// \param[in] index index of a bin, below PASS_BINS.
  uint32_t bin(uint8_t index) const
  {
    return bins_[index];
  }

private:
  uint32_t bins_[PASS_BINS] = {};
  uint64_t sum_us_ = 0;
  uint32_t count_ = 0;
  uint32_t least_us_ = 0;
  uint32_t longest_us_ = 0;
};

/// Which screen the display shows (DSP-001, DSP-002, DSP-007).
class ScreenTurn
{
public:
  enum Screen : uint8_t
  {
    WORDMARK_AT_START = 0,
    SCREEN_1 = 1,
    SCREEN_2 = 2,
    SCREEN_3 = 3,
    SCREEN_4 = 4,
    SCREEN_5 = 5,
    CUSTOM = 6
  };

  /// \param[in] now_ms time of the board in milliseconds.
  /// \return true when the screen to show has changed and must be drawn.
  bool poll(uint32_t now_ms)
  {
    if (!started_) {
      started_ = true;
      since_ms_ = now_ms;
      return true;
    }
    if (screen_ == CUSTOM) {
      return false;
    }
    if (static_cast<uint32_t>(now_ms - since_ms_) >= SCREEN_MS) {
      screen_ = (screen_ == SCREEN_5 || screen_ == WORDMARK_AT_START)
                  ? SCREEN_1
                  : static_cast<Screen>(screen_ + 1);
      since_ms_ = now_ms;
      return true;
    }
    return false;
  }

  /// Show a screen at once, out of its turn (DSP-021). Not while the custom text is shown.
  /// \param[in] screen screen to show.
  /// \param[in] now_ms time of the board in milliseconds.
  /// \return true when the screen changed and must be drawn.
  bool show(Screen screen, uint32_t now_ms)
  {
    if (!started_ || screen_ == CUSTOM || screen_ == screen) {
      return false;
    }
    screen_ = screen;
    since_ms_ = now_ms;
    return true;
  }

  /// Keep the screen shown: its 5 s count from now.
  /// \param[in] now_ms time of the board in milliseconds.
  void hold(uint32_t now_ms)
  {
    since_ms_ = now_ms;
  }

  /// The custom text command of the reference arrived: the turn stops.
  void custom()
  {
    screen_ = CUSTOM;
  }

  /// The reset of the custom text arrived: the turn starts again from screen 1.
  /// \param[in] now_ms time of the board in milliseconds.
  void restart(uint32_t now_ms)
  {
    screen_ = SCREEN_1;
    since_ms_ = now_ms;
    redraw_ = true;
  }

  /// \return true once after restart(), so that screen 1 is drawn at once.
  bool takeRedraw()
  {
    const bool value = redraw_;
    redraw_ = false;
    return value;
  }

  /// \return screen to show.
  Screen screen() const
  {
    return screen_;
  }

private:
  Screen screen_ = WORDMARK_AT_START;
  uint32_t since_ms_ = 0;
  bool started_ = false;
  bool redraw_ = false;
};

/// Clock of the I2C bus of the sensors and of the display, Hz (DSP-017).
constexpr uint32_t I2C_BUS_HZ = 400000;
/// Wait between the start of the application and the start of the display, ms (DSP-016).
constexpr uint32_t START_DISPLAY_WAIT_MS = 100;
/// Times the display is asked for its acknowledge before its first transfer (DSP-016).
constexpr uint8_t START_DISPLAY_TRIES = 16;
/// Time between two of those tries, ms: the last one is 250 ms after the wait began.
constexpr uint32_t START_DISPLAY_TRY_MS = 10;

/// Write the text line that says how the display answered at start (DSP-016).
/// \param[in] tries times the display was asked.
/// \param[in] now_ms time since the start of the application, ms.
/// \param[in] answered true when the display acknowledged.
/// \return characters written, or a negative number when the buffer is too small.
inline int formatDisplayReady(
  char * buffer, size_t size, uint8_t tries, uint32_t now_ms, bool answered)
{
  const int written = snprintf(
    buffer, size, "BJ display ready: %u tries, %" PRIu32 " ms, answered %d",
    static_cast<unsigned>(tries), now_ms, answered ? 1 : 0);
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}
/// First GPIO of this processor that has no internal pull resistor (CAP-010).
constexpr uint8_t FIRST_PIN_WITHOUT_PULL = 34;

/// Say whether a GPIO has internal pull resistors (CAP-010).
/// \param[in] pin number of the GPIO.
/// \return true below GPIO 34; GPIO 34 to 39 are inputs with no pull.
inline bool pinHasInternalPull(uint8_t pin)
{
  return pin < FIRST_PIN_WITHOUT_PULL;
}

/// Orientation of the base (CMP-007).
struct Orientation
{
  double q0 = 1.0;     ///< quaternion, scalar part
  double q1 = 0.0;     ///< quaternion, x
  double q2 = 0.0;     ///< quaternion, y
  double q3 = 0.0;     ///< quaternion, z
  double roll = 0.0;   ///< rotation about x, rad
  double pitch = 0.0;  ///< rotation about y, rad
  double yaw = 0.0;    ///< rotation about z, rad
};

/// Orientation from the 9 axis quaternion of the motion processor (CMP-007).
/**
 * The motion processor sends the three vector parts as integers scaled by
 * 2^30; the scalar part follows from the norm. The formulas are those of
 * the lines that upstream keeps commented out in its loop. When the three
 * parts exceed norm 1 the scalar part is 0 instead of the root of a
 * negative number.
 */
/// \param[in] raw_q1 x part, scaled by 2^30.
/// \param[in] raw_q2 y part, scaled by 2^30.
/// \param[in] raw_q3 z part, scaled by 2^30.
/// \return quaternion and angles.
inline Orientation orientationFromDmp(int32_t raw_q1, int32_t raw_q2, int32_t raw_q3)
{
  Orientation result;
  result.q1 = static_cast<double>(raw_q1) / 1073741824.0;
  result.q2 = static_cast<double>(raw_q2) / 1073741824.0;
  result.q3 = static_cast<double>(raw_q3) / 1073741824.0;
  const double rest = 1.0 - (result.q1 * result.q1 + result.q2 * result.q2 + result.q3 * result.q3);
  result.q0 = rest > 0.0 ? sqrt(rest) : 0.0;
  const double q2_squared = result.q2 * result.q2;
  result.roll = atan2(
    2.0 * (result.q0 * result.q1 + result.q2 * result.q3),
    1.0 - 2.0 * (result.q1 * result.q1 + q2_squared));
  double sine = 2.0 * (result.q0 * result.q2 - result.q3 * result.q1);
  sine = sine > 1.0 ? 1.0 : (sine < -1.0 ? -1.0 : sine);
  result.pitch = asin(sine);
  result.yaw = atan2(
    2.0 * (result.q0 * result.q3 + result.q1 * result.q2),
    1.0 - 2.0 * (q2_squared + result.q3 * result.q3));
  return result;
}

/// Phases of the initialisation shown on the display (DSP-009).
constexpr uint8_t START_PHASES = 13;
/// Longest name of a phase, in characters (DSP-010).
constexpr uint8_t START_NAME_MAX = 10;
/// Characters of one text row of the display.
constexpr uint8_t START_TEXT_MAX = 21;
/// Longest outcome text, so that a space and the time of the phase fit beside it.
constexpr uint8_t START_DETAIL_MAX = 16;
/// Phase of the check of the arm servos, whose outcome is named "ARM" (DSP-011).
constexpr uint8_t START_PHASE_ARM = 7;
/// Time an outcome stays on the display before the next phase, ms (DSP-012).
constexpr uint32_t START_OUTCOME_HOLD_MS = 1000;
/// Period of the redraw of the start screen, ms (DSP-015).
constexpr uint32_t START_REDRAW_MS = 200;
/// Largest time of a phase that is shown, s (DSP-013).
constexpr uint16_t START_SECONDS_MAX = 999;
/// Distance between the segments of the bar, their width, top row and rows, pixels (DSP-010).
constexpr uint8_t START_SEGMENT_PITCH = 10;
constexpr uint8_t START_SEGMENT_WIDTH = 6;
constexpr uint8_t START_SEGMENT_TOP = 6;
constexpr uint8_t START_SEGMENT_ROWS = 8;

/// Outcome of a phase of the initialisation (DSP-011, DSP-014; BJ-FAD-001, 4.2).
enum StartOutcome : uint8_t
{
  START_RUNNING = 0,  ///< the phase is in progress
  START_OK,           ///< the phase checked its result and the result is good
  START_DONE,         ///< the phase has no result to check
  START_OFF,          ///< what the phase checks is not fitted
  START_FAIL,         ///< the phase checked its result and the result is bad
  START_ERR,          ///< the phase cannot end and is tried again
};

/// How a segment of the bar is drawn (DSP-010).
enum StartSegment : uint8_t
{
  SEGMENT_COMING = 0,  ///< two short marks
  SEGMENT_CURRENT,     ///< outline with one row moving inside
  SEGMENT_WHOLE,       ///< filled
  SEGMENT_FAULT,       ///< outline that blinks
};

/// What the start screen shows: written by setup(), read by the task that redraws.
struct StartView
{
  uint8_t phase = 0;                     ///< 1 to START_PHASES; 0 before the first
  StartOutcome outcome = START_RUNNING;  ///< outcome of that phase
  uint32_t since_ms = 0;                 ///< time at which the phase started
  uint32_t outcome_ms = 0;               ///< time at which the outcome was set
};

/// Name of a phase of the initialisation (DSP-009).
/// \param[in] phase number of the phase, 1 to START_PHASES.
/// \return the name, or an empty text outside that range.
inline const char * startPhaseName(uint8_t phase)
{
  static const char * const NAMES[START_PHASES] = {
    "IMU",  "SUPPLY", "FILES",   "MOTOR PINS", "SERVO PWR", "SERVO BUS", "ARM CHECK",
    "WIFI", "WEB",    "ESP-NOW", "IMU CAL",    "ENCODERS",  "SETTINGS"};
  return (phase >= 1 && phase <= START_PHASES) ? NAMES[phase - 1] : "";
}

/// Word of an outcome (DSP-011, DSP-014).
/// \param[in] outcome the outcome.
/// \return the word, empty while the phase is in progress.
inline const char * startOutcomeWord(StartOutcome outcome)
{
  switch (outcome) {
    case START_OK:
      return "OK";
    case START_DONE:
      return "DONE";
    case START_OFF:
      return "OFF";
    case START_FAIL:
      return "FAIL";
    case START_ERR:
      return "ERR";
    default:
      return "";
  }
}

/// Outcome of the check of the arm servos (DSP-011).
/// \param[in] succeeded true when every servo answered.
/// \param[in] module_type module type of the reference: 0 none, 1 arm, 2 gimbal.
/// \return OK, OFF when it failed with no module, FAIL when it failed with a module.
inline StartOutcome startArmOutcome(bool succeeded, uint8_t module_type)
{
  if (succeeded) {
    return START_OK;
  }
  return module_type == 0 ? START_OFF : START_FAIL;
}

/// Second text row of the start screen: number and name of the phase (DSP-008).
/// \param[out] buffer where the text is written.
/// \param[in] size size of the buffer.
/// \param[in] phase number of the phase, 1 to START_PHASES.
/// \return characters written, as snprintf.
inline int startHeadline(char * buffer, size_t size, uint8_t phase)
{
  return snprintf(
    buffer, size, "%u/%u %s", static_cast<unsigned>(phase), static_cast<unsigned>(START_PHASES),
    startPhaseName(phase));
}

/// Outcome text of the start screen: name, colon, word (DSP-011).
/// \param[out] buffer where the text is written; empty while the phase is in progress.
/// \param[in] size size of the buffer.
/// \param[in] phase number of the phase, 1 to START_PHASES.
/// \param[in] outcome outcome of the phase.
/// \return characters written, as snprintf.
inline int startDetail(char * buffer, size_t size, uint8_t phase, StartOutcome outcome)
{
  if (outcome == START_RUNNING) {
    return snprintf(buffer, size, "%s", "");
  }
  const char * name = (phase == START_PHASE_ARM) ? "ARM" : startPhaseName(phase);
  return snprintf(buffer, size, "%s: %s", name, startOutcomeWord(outcome));
}

/// Time an outcome is held before the initialisation goes on (DSP-012).
/// \param[in] outcome the outcome just shown.
/// \return START_OUTCOME_HOLD_MS, or 0 while in progress and with ERR, which is not left.
inline uint32_t startOutcomeHold(StartOutcome outcome)
{
  return (outcome == START_RUNNING || outcome == START_ERR) ? 0 : START_OUTCOME_HOLD_MS;
}

/// Time of the phase in whole seconds (DSP-013).
/// \param[in] view state of the start screen.
/// \param[in] now_ms time now, same clock as the view.
/// \return seconds since the phase started, stopped at its outcome unless ERR; at most 999.
inline uint16_t startPhaseSeconds(const StartView & view, uint32_t now_ms)
{
  const bool stopped = view.outcome != START_RUNNING && view.outcome != START_ERR;
  const uint32_t seconds = ((stopped ? view.outcome_ms : now_ms) - view.since_ms) / 1000U;
  return seconds > START_SECONDS_MAX ? START_SECONDS_MAX : static_cast<uint16_t>(seconds);
}

/// Text of the time of the phase (DSP-013).
/// \param[out] buffer where the text is written.
/// \param[in] size size of the buffer.
/// \param[in] seconds time of the phase.
/// \return characters written, as snprintf.
inline int startSecondsText(char * buffer, size_t size, uint16_t seconds)
{
  return snprintf(buffer, size, "%us", static_cast<unsigned>(seconds));
}

/// How one segment of the bar is drawn (DSP-010).
/// \param[in] index segment, 0 to START_PHASES - 1; segment n - 1 is phase n.
/// \param[in] view state of the start screen.
/// \return state of the segment.
inline StartSegment startSegmentState(uint8_t index, const StartView & view)
{
  if (view.phase == 0 || index + 1 > view.phase) {
    return SEGMENT_COMING;
  }
  if (index + 1 < view.phase) {
    return SEGMENT_WHOLE;
  }
  switch (view.outcome) {
    case START_RUNNING:
      return SEGMENT_CURRENT;
    case START_FAIL:
    case START_ERR:
      return SEGMENT_FAULT;
    default:
      return SEGMENT_WHOLE;
  }
}

/// Left column of one row of a segment: the segments lean to the right (DSP-010).
/// \param[in] index segment, 0 to START_PHASES - 1.
/// \param[in] row row of the segment, 0 at the top to START_SEGMENT_ROWS - 1.
/// \return column of the first pixel of that row.
inline uint8_t startSegmentRowLeft(uint8_t index, uint8_t row)
{
  return static_cast<uint8_t>(index * START_SEGMENT_PITCH + (START_SEGMENT_ROWS - row) / 3);
}

/// Column of a tick of the ruler (DSP-010).
/// \param[in] tick 0 to START_PHASES.
/// \return column, 0 to 127.
inline uint8_t startRulerTick(uint8_t tick)
{
  return static_cast<uint8_t>((static_cast<uint16_t>(tick) * 127U) / START_PHASES);
}

/// Row that is lit inside the segment of the phase in progress (DSP-010).
/// \param[in] now_ms time now.
/// \return row of the segment, 1 to START_SEGMENT_ROWS - 2; another at every redraw.
inline uint8_t startMovingRow(uint32_t now_ms)
{
  return static_cast<uint8_t>(1U + (now_ms / START_REDRAW_MS) % (START_SEGMENT_ROWS - 2U));
}

/// Blink of the segment of a fault (DSP-010).
/// \param[in] now_ms time now.
/// \return true in the half of the blink in which the segment is filled.
inline bool startBlinkOn(uint32_t now_ms)
{
  return (now_ms / (2U * START_REDRAW_MS)) % 2U == 1U;
}

/// Place on the display of one slice of the picture (DSP-006).
/// \param[in] slice number of the slice, 0 to DISPLAY_SLICES - 1.
/// \param[out] page page of the display, 0 to 3.
/// \param[out] column first column of the slice, 0 to 112.
inline void sliceAddress(uint8_t slice, uint8_t * page, uint8_t * column)
{
  *page = static_cast<uint8_t>(slice / 8);
  *column = static_cast<uint8_t>((slice % 8) * DISPLAY_SLICE_BYTES);
}

/// Values of one extended line (BJ-FIC-001, 6.2).
struct ExtendedLine
{
  uint32_t n;
  int64_t t_us;
  int64_t count_left;
  int64_t count_right;
  double windowed_left;
  double windowed_right;
  double period_left;
  double period_right;
  uint32_t edge_ticks_left;
  uint32_t edge_ticks_right;
  int64_t edges_left;
  int64_t edges_right;
  int32_t mv;
  int32_t ma;
  double mah;
  double mwh;
  uint32_t at_limit;
  uint8_t input;
  int32_t output_left;
  int32_t output_right;
};

/// Write line 1010, with no end of line.
/// \param[out] buffer where the text goes.
/// \param[in] size size of the buffer.
/// \param[in] line values.
/// \return number of characters written, or a negative number when the buffer is too small.
inline int formatExtendedLine(char * buffer, size_t size, const ExtendedLine & line)
{
  const int written = snprintf(
    buffer, size,
    "{\"T\":1010,\"n\":%" PRIu32 ",\"t\":%" PRId64 ",\"cl\":%" PRId64 ",\"cr\":%" PRId64
    ",\"wl\":%.4f,\"wr\":%.4f,\"pl\":%.4f,\"pr\":%.4f,\"el\":%" PRIu32 ",\"er\":%" PRIu32
    ",\"nl\":%" PRId64 ",\"nr\":%" PRId64 ",\"mv\":%" PRId32 ",\"ma\":%" PRId32
    ",\"mah\":%.2f,\"mwh\":%.2f,\"ovf\":%" PRIu32 ",\"reg\":%u,\"ol\":%" PRId32 ",\"or\":%" PRId32
    "}",
    line.n, line.t_us, line.count_left, line.count_right, line.windowed_left, line.windowed_right,
    line.period_left, line.period_right, line.edge_ticks_left, line.edge_ticks_right,
    line.edges_left, line.edges_right, line.mv, line.ma, line.mah, line.mwh, line.at_limit,
    static_cast<unsigned>(line.input), line.output_left, line.output_right);
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Write line 1011, the answer to command 152 (DIA-001).
inline int formatVersionLine(char * buffer, size_t size, const char * commit, uint32_t capture_hz)
{
  const int written = snprintf(
    buffer, size,
    "{\"T\":1011,\"fw\":\"%s\",\"git\":\"%s\",\"cap\":%" PRIu32 ",\"win\":%" PRIu32 "}", FW_NAME,
    commit, capture_hz, WINDOW_MS);
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Write line 1012, the answer to command 153 (DIA-002).
inline int formatDiagnosisLine(
  char * buffer, size_t size, uint32_t longest_pass_us, uint32_t differences_left,
  uint32_t differences_right, uint32_t at_limit, bool charging, uint32_t battery_state,
  int32_t rest_mv, int32_t percent)
{
  const int written = snprintf(
    buffer, size,
    "{\"T\":1012,\"pmax\":%" PRIu32 ",\"dl\":%" PRIu32 ",\"dr\":%" PRIu32 ",\"ovf\":%" PRIu32
    ",\"chg\":%d,\"bat\":%" PRIu32 ",\"rest\":%" PRId32 ",\"pct\":%" PRId32 "}",
    longest_pass_us, differences_left, differences_right, at_limit, charging ? 1 : 0, battery_state,
    rest_mv, percent);
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Write line 1013, the answer to command 151 (SAF-005).
inline int formatInputAnswer(char * buffer, size_t size, bool accepted, uint8_t input)
{
  const int written = snprintf(
    buffer, size, "{\"T\":1013,\"cmd\":151,\"ok\":%d,\"reg\":%u}", accepted ? 1 : 0,
    static_cast<unsigned>(input));
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Write line 1017, the answer to the commands 156 and 157: the map in use (SPD-011, SPD-012).
/// \param[in] command 156 or 157.
/// \param[in] accepted true when the command was carried out.
/// \param[in] terrain terrain in use, 0 to 4.
/// \param[in] direction direction of the map written: 0 forward, 1 backward.
/// \param[in] map map in use after the command.
inline int formatMapLine(
  char * buffer, size_t size, int command, bool accepted, uint8_t terrain, uint8_t direction,
  const OutputMap & map)
{
  const int written = snprintf(
    buffer, size,
    "{\"T\":1017,\"cmd\":%d,\"ok\":%d,\"ter\":%u,\"d\":%u,\"al\":%.1f,\"bl\":%.1f,\"ar\":%.1f,"
    "\"br\":%.1f}",
    command, accepted ? 1 : 0, static_cast<unsigned>(terrain), static_cast<unsigned>(direction),
    map.side(direction, 0).offset, map.side(direction, 0).slope, map.side(direction, 1).offset,
    map.side(direction, 1).slope);
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Write line 1014, the answer of the diagnostics (DIA-005).
/// \param[in] command 154, 155, or 3 at the end of a dump.
/// \param[in] accepted true when the command was carried out.
/// \param[in] state state of the diagnostic machine after the command.
/// \param[in] stored events stored.
/// \param[in] lost events that came with the store full.
/// \param[in] tx_room free bytes that the serial port reports now.
/// \param[in] write_max_us longest time one write of a line of the dump took, microseconds.
inline int formatDiagAnswer(
  char * buffer, size_t size, int command, bool accepted, uint32_t state, uint16_t stored,
  uint32_t lost, int tx_room, uint32_t write_max_us)
{
  const int written = snprintf(
    buffer, size,
    "{\"T\":1014,\"cmd\":%d,\"ok\":%d,\"st\":%" PRIu32 ",\"n\":%u,\"cap\":%u,\"lost\":%" PRIu32
    ",\"tx\":%d,\"wmax\":%" PRIu32 "}",
    command, accepted ? 1 : 0, state, static_cast<unsigned>(stored),
    static_cast<unsigned>(TRACE_CAPACITY), lost, tx_room, write_max_us);
  return (written < 0 || static_cast<size_t>(written) >= size) ? -1 : written;
}

/// Write one line 1015: up to 16 events of a recording from a given index (DIA-007).
/// \param[in] trace store of the events.
/// \param[in] first index of the first event of the line.
/// \return characters written; 0 when there is no event from that index; negative when the
/// buffer is too small.
inline int formatTraceLine(char * buffer, size_t size, const EdgeTrace & trace, uint16_t first)
{
  if (first >= trace.size()) {
    return 0;
  }
  int written =
    snprintf(buffer, size, "{\"T\":1015,\"i\":%u,\"d\":\"", static_cast<unsigned>(first));
  if (written < 0 || static_cast<size_t>(written) >= size) {
    return -1;
  }
  const uint16_t left = static_cast<uint16_t>(trace.size() - first);
  const uint16_t events = left < TRACE_EVENTS_PER_LINE ? left : TRACE_EVENTS_PER_LINE;
  for (uint16_t index = 0; index < events; index++) {
    const TraceEvent & event = trace.at(static_cast<uint16_t>(first + index));
    const int more = snprintf(
      buffer + written, size - static_cast<size_t>(written), "%08" PRIx32 "%04x%02x", event.ticks,
      static_cast<unsigned>(event.count), static_cast<unsigned>(event.flags));
    if (more < 0 || static_cast<size_t>(written + more) >= size) {
      return -1;
    }
    written += more;
  }
  const int tail = snprintf(buffer + written, size - static_cast<size_t>(written), "\"}");
  if (tail < 0 || static_cast<size_t>(written + tail) >= size) {
    return -1;
  }
  return written + tail;
}

/// Write line 1016, the statistics of the pass time (DIA-010).
/// \param[in] passes the statistics.
/// \return characters written, or a negative number when the buffer is too small.
inline int formatPassTimes(char * buffer, size_t size, const PassHistogram & passes)
{
  uint8_t first = 0;
  uint8_t last = 0;
  bool any = false;
  for (uint8_t index = 0; index < PASS_BINS; index++) {
    if (passes.bin(index) != 0) {
      first = any ? first : index;
      last = index;
      any = true;
    }
  }
  int written = snprintf(
    buffer, size,
    "{\"T\":1016,\"n\":%" PRIu32 ",\"min\":%" PRIu32 ",\"max\":%" PRIu32 ",\"sum\":%" PRIu64
    ",\"w\":%" PRIu32 ",\"f\":%u,\"b\":[",
    passes.count(), passes.leastUs(), passes.longestUs(), passes.sumUs(), PASS_BIN_US,
    static_cast<unsigned>(first));
  if (written < 0 || static_cast<size_t>(written) >= size) {
    return -1;
  }
  for (uint8_t index = first; any && index <= last; index++) {
    const int more = snprintf(
      buffer + written, size - static_cast<size_t>(written),
      index == first ? "%" PRIu32 : ",%" PRIu32, passes.bin(index));
    if (more < 0 || static_cast<size_t>(written + more) >= size) {
      return -1;
    }
    written += more;
  }
  const int tail = snprintf(buffer + written, size - static_cast<size_t>(written), "]}");
  if (tail < 0 || static_cast<size_t>(written + tail) >= size) {
    return -1;
  }
  return written + tail;
}

/// First column of the text of a screen with an icon (DSP-018).
constexpr uint8_t SCREEN_TEXT_LEFT = 32;
/// Characters of a row beside the icon.
constexpr uint8_t SCREEN_TEXT_MAX = 16;
/// Top rows of the title and of the two lines, and row of the rule (DSP-018).
constexpr uint8_t SCREEN_TITLE_TOP = 0;
constexpr uint8_t SCREEN_RULE_ROW = 9;
/// The two lines end at the lower edge of the icon: the letters of the second one stand on
/// row 31.
constexpr uint8_t SCREEN_LINE_1_TOP = 15;
constexpr uint8_t SCREEN_LINE_2_TOP = 25;

/// Left column of the number of the input on screen 4, at twice the size of the text
/// (DSP-021). Its cell is 12 columns wide and must end within the display: one column
/// further and the display library draws the character on the next line of text.
constexpr uint8_t SCREEN_MODE_LEFT = 116;
/// Length of the rule of screen 4 when the number of the input is shown: it ends at column 111.
constexpr uint8_t SCREEN_MODE_RULE = SCREEN_MODE_LEFT - 4 - SCREEN_TEXT_LEFT;

/// Write the line of the gains of the regulator, as in "PID  20 500 0" (DSP-021).
/**
 * Each gain with at most four significant digits; the line is cut to the
 * characters that fit beside the icon.
 */
/// \param[in] p proportional gain in use.
/// \param[in] i integral gain in use.
/// \param[in] d derivative gain in use.
inline int formatGains(char * buffer, size_t size, double p, double i, double d)
{
  char whole[64];
  snprintf(whole, sizeof(whole), "PID  %.4g %.4g %.4g", p, i, d);
  return snprintf(buffer, size, "%.*s", static_cast<int>(SCREEN_TEXT_MAX), whole);
}

/// Write the first line of the screen RAW, as in "ODO  HARD FLOOR" (DSP-021).
/**
 * With input 0 the travel of one count is the only part of the calibration
 * of the terrain that acts (SPD-016).
 */
/// \param[in] terrain terrain in use.
inline int formatRawTravel(char * buffer, size_t size, uint8_t terrain)
{
  return snprintf(buffer, size, "ODO  %s", terrainName(terrain));
}

/// Write a line of a screen: label in a column of 5 characters, then the value (DSP-018).
/// \param[out] buffer where the text is written.
/// \param[in] size size of the buffer.
/// \param[in] label label, at most 4 characters.
/// \param[in] value value; cut to the 11 characters that fit.
/// \return characters written, as snprintf.
inline int formatLabelled(char * buffer, size_t size, const char * label, const char * value)
{
  return snprintf(buffer, size, "%-5s%.11s", label, value);
}

/// Write the time since power-on in whole minutes, as in "UP   12 min" (DSP-003).
inline int formatUptime(char * buffer, size_t size, uint32_t now_ms)
{
  return snprintf(buffer, size, "UP   %" PRIu32 " min", now_ms / 60000U);
}

/// Width and height of the bolt shown while the battery is charged, in pixels (DSP-020).
constexpr uint8_t BOLT_WIDTH = 12;
constexpr uint8_t BOLT_HEIGHT = 18;
/// Left column of the bolt: it ends at the right edge of the display.
constexpr uint8_t BOLT_LEFT = 116;
/// Bolt: one bit per pixel, rows from the top, most significant bit on the left, 2 bytes per row.
/// As tall as the two lines of text of a screen: from the top of the first to the end of the
/// second.
// clang-format off
const uint8_t BOLT[36] = {
  0x01, 0xC0, 0x03, 0x80, 0x07, 0x00, 0x0E, 0x00, 0x1C, 0x00, 0x38, 0x00,
  0x7F, 0xC0, 0x3F, 0xC0, 0x03, 0x80, 0x07, 0x00, 0x0E, 0x00, 0x1C, 0x00,
  0x38, 0x00, 0x70, 0x00, 0x60, 0x00, 0xC0, 0x00, 0x80, 0x00, 0x00, 0x00,
};
// clang-format on

/// Write the supply voltage with two decimals, as in "BAT  12.10 V" (DSP-003).
inline int formatBattery(char * buffer, size_t size, int32_t mv)
{
  return snprintf(buffer, size, "BAT  %.2f V", static_cast<double>(mv) / 1000.0);
}

/// Write the charge left of the battery, as in "BAT  87%"; "BAT  --%" while not known (DSP-003).
/// \param[in] percent charge left, 0 to 100; negative while it is not known.
inline int formatBatteryPercent(char * buffer, size_t size, int32_t percent)
{
  if (percent < 0) {
    return snprintf(buffer, size, "BAT  --%%");
  }
  return snprintf(buffer, size, "BAT  %" PRId32 "%%", percent);
}

/// Write the energy since power-on with two decimals, as in "USED 35.85 Wh" (DSP-003).
/** A value that would print as a zero with a minus sign is written as zero. */
inline int formatEnergy(char * buffer, size_t size, double mwh)
{
  double wh = mwh / 1000.0;
  if (wh < 0.0 && wh > -0.005) {
    wh = 0.0;
  }
  return snprintf(buffer, size, "USED %.2f Wh", wh);
}

/// Write the name of the access point with its label, as in "AP   UGV" (DSP-004).
inline int formatAccessPoint(char * buffer, size_t size, const char * name)
{
  return formatLabelled(buffer, size, "AP", name);
}

/// Write the password of the access point with its label, as in "KEY  12345678" (DSP-004).
inline int formatKey(char * buffer, size_t size, const char * key)
{
  return formatLabelled(buffer, size, "KEY", key);
}

/// Write the number of clients of the access point, as in "CLIENTS 1" (DSP-019).
inline int formatClients(char * buffer, size_t size, uint8_t clients)
{
  return snprintf(buffer, size, "CLIENTS %u", static_cast<unsigned>(clients));
}

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_LOGIC_HPP_
