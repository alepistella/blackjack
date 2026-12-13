// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Machine of the state of charge of the battery, from the supply voltage at rest.

#ifndef BLACKJACK_BASE_FW__BJ_BATTERY_HPP_
#define BLACKJACK_BASE_FW__BJ_BATTERY_HPP_

#include <Arduino.h>

#include "bj_logic.hpp"
#include "bj_power_monitor.hpp"
#include "bj_state_machine.hpp"

namespace bj
{

/// Machine that says whether the battery is being charged (PWR-012 to PWR-014).
/**
 * The supply monitor reads the current the board takes, not the current into
 * the battery (measured on 2026-12-09), so a charge is seen only in the
 * supply voltage. States, as the owner set them on 2026-12-10 (FW-D-033):
 *
 * - DISCHARGE: the wheels move. No charge is possible.
 * - COOLDOWN: the wheels stopped; the voltage recovers. After 15 s: IDLE.
 * - IDLE: at rest. A sample every 5 s; the lowest one is the reference. A
 *   sample 8 mV or more above the reference: CHARGE. At the end of a window
 *   of ten samples, a voltage that did not fall at all since the first of
 *   the window is a battery held by its charger: CHARGE; one that fell
 *   starts another window.
 * - CHARGE: the sums of the consumption do not grow and the display shows
 *   the bolt. A sample every 15 s; one that is 15 mV or more below the first
 *   of its window of ten: IDLE.
 *
 * The charge left, as a percentage, comes from the samples of IDLE alone, on
 * a general scale of the voltage of three cells (PWR-015): under load and on
 * the charger the voltage says nothing of it, and the last value is kept.
 *
 * A motion leads to DISCHARGE from every state. A sample is the median of
 * the last ten readings of the supply monitor.
 */
class Battery : public StateMachine
{
public:
  /// \param[in] power machine of the supply monitor, for its readings.
  /// \param[in] resting function that says whether the rover is at rest.
  Battery(const PowerMonitor * power, bool (*resting)())
  : StateMachine("BATTERY", 1, BATTERY_TRANSITIONS, BATTERY_TRANSITION_COUNT),
    power_(power),
    resting_(resting)
  {
  }

  /// \return true while the state is CHARGE.
  bool charging() const
  {
    return state() == S::CHARGE;
  }

  /// \return charge left, 0 to 100, from the last sample taken in IDLE; -1 before the first one.
  int32_t percent() const
  {
    return percent_;
  }

  /// \return last sample taken in IDLE or in CHARGE, in millivolts; 0 before the first one.
  int32_t restMv() const
  {
    return sample_mv_;
  }

protected:
  using S = BatteryStates;

  void step(uint32_t now) override
  {
    if (power_->readings() != seen_readings_) {
      seen_readings_ = power_->readings();
      recent_.add(power_->meter().mv());
    }
    switch (state()) {
      case ST_INIT:
        changeMachineState(ST_SETUP, true);
        break;
      case ST_SETUP:
        operational();
        changeMachineState(S::COOLDOWN, true);
        break;
      case S::DISCHARGE:
        if (resting_()) {
          changeMachineState(S::COOLDOWN, true);
        }
        break;
      case S::COOLDOWN:
        if (!resting_()) {
          changeMachineState(S::DISCHARGE, true);
        } else if (inStateFor(now) >= BATTERY_COOLDOWN_MS && recent_.full()) {
          changeMachineState(ST_IDLE, true);
        }
        break;
      case ST_IDLE:
        if (!resting_()) {
          changeMachineState(S::DISCHARGE, true);
        } else if (sampleDue(now, BATTERY_IDLE_SAMPLE_MS)) {
          lookForCharge();
        }
        break;
      case S::CHARGE:
        if (!resting_()) {
          changeMachineState(S::DISCHARGE, true);
        } else if (sampleDue(now, BATTERY_CHARGE_SAMPLE_MS)) {
          lookForEnd();
        }
        break;
      default:
        fail("state with no handler", REASON_NO_HANDLER);
        break;
    }
  }

  void onEnterState(uint32_t state) override
  {
    if (state == ST_IDLE || state == S::CHARGE) {
      // The voltage at the entry is the reference of IDLE and the first sample of CHARGE.
      sample_mv_ = recent_.value();
      reference_mv_ = sample_mv_;
      window_first_mv_ = sample_mv_;
      samples_ = 0;
      sampled_ms_ = millis();
      if (state == ST_IDLE) {
        percent_ = batteryPercent(sample_mv_);
      }
    }
  }

  /// The state of charge is kept during an emergency: the sums must stay right.
  bool stopsOnEmergency() const override
  {
    return false;
  }

private:
  /// \return true when the time of a new sample has come; the sample is then taken.
  bool sampleDue(uint32_t now, uint32_t period_ms)
  {
    if (static_cast<uint32_t>(now - sampled_ms_) < period_ms) {
      return false;
    }
    sampled_ms_ = now;
    sample_mv_ = recent_.value();
    samples_++;
    return true;
  }

  /// IDLE, at a new sample: a growth is a charger; a full window with none is looked at.
  void lookForCharge()
  {
    if (chargerSeen(reference_mv_, sample_mv_)) {
      changeMachineState(S::CHARGE, true);
      return;
    }
    // Only a sample taken at rest with no charger says how much charge is left (PWR-015).
    percent_ = batteryPercent(sample_mv_);
    if (sample_mv_ < reference_mv_) {
      reference_mv_ = sample_mv_;
    }
    if (samples_ >= BATTERY_WINDOW) {
      if (heldByCharger(window_first_mv_, sample_mv_)) {
        changeMachineState(S::CHARGE, true);
      } else {
        window_first_mv_ = sample_mv_;
        samples_ = 0;
      }
    }
  }

  /// CHARGE, at a new sample: a fall is the charger taken away; a full window starts another.
  void lookForEnd()
  {
    if (chargerGone(reference_mv_, sample_mv_)) {
      changeMachineState(ST_IDLE, true);
      return;
    }
    if (samples_ >= BATTERY_WINDOW) {
      reference_mv_ = sample_mv_;
      samples_ = 0;
    }
  }

  const PowerMonitor * power_;
  bool (*resting_)();
  RecentMedian recent_;
  uint32_t seen_readings_ = 0;
  uint32_t sampled_ms_ = 0;
  int32_t reference_mv_ = 0;
  int32_t window_first_mv_ = 0;
  int32_t sample_mv_ = 0;
  int32_t percent_ = -1;
  uint8_t samples_ = 0;
};

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_BATTERY_HPP_
