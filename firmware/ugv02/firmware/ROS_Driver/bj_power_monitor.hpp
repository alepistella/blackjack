// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Machine of the supply monitor of the driver board (INA219 at address 0x42).

#ifndef BLACKJACK_BASE_FW__BJ_POWER_MONITOR_HPP_
#define BLACKJACK_BASE_FW__BJ_POWER_MONITOR_HPP_

#include <Arduino.h>
#include <Wire.h>

#include "bj_logic.hpp"
#include "bj_state_machine.hpp"
#include "esp_timer.h"

namespace bj
{

/// One transfer on the I2C bus per pass of the loop, whoever makes it (TIM-001).
/**
 * The composition root clears it at the start of every pass; a machine that
 * wants the bus takes it, and waits for the next pass when it is taken.
 */
class BusTurn
{
public:
  /// Start of a pass: the bus is free.
  static void newPass()
  {
    taken() = false;
  }

  /// \return true when the caller may make its one transfer in this pass.
  static bool take()
  {
    if (taken()) {
      return false;
    }
    taken() = true;
    // The display library of the reference leaves the bus at 100 kHz after its calls.
    if (Wire.getClock() != BUS_HZ) {
      Wire.setClock(BUS_HZ);
    }
    return true;
  }

private:
  static constexpr uint32_t BUS_HZ = 400000;
  static bool & taken()
  {
    static bool value = false;
    return value;
  }
};

/// Machine that reads the supply monitor and keeps the sums (PWR-001 to PWR-009).
/**
 * Conversions of 64 samples for shunt and bus, continuous (configuration
 * register 0x1F77: bus range 16 V and shunt range 320 mV as the reference
 * sets them). Every 75 ms the shunt register is read in one pass and the
 * bus register in a later one.
 */
class PowerMonitor : public StateMachine
{
public:
  /// \param[in] supply_volts variable of the reference that feeds field v of line 1001.
  /// \param[in] charging function that says whether the battery is being charged (PWR-014).
  PowerMonitor(float * supply_volts, bool (*charging)())
  : StateMachine("POWER", 1, POWER_MONITOR_TRANSITIONS, POWER_MONITOR_TRANSITION_COUNT),
    supply_volts_(supply_volts),
    charging_(charging)
  {
  }

  /// \return true while the battery is being charged, as the machine BATTERY says (PWR-014).
  bool charging() const
  {
    return charging_();
  }

  /// \return number of readings taken since power-on; it grows by one at every reading.
  uint32_t readings() const
  {
    return readings_;
  }

  /// \return the readings and their sums.
  const EnergyMeter & meter() const
  {
    return meter_;
  }

protected:
  using S = PowerMonitorStates;

  void step(uint32_t now) override
  {
    switch (state()) {
      case ST_INIT:
        changeMachineState(ST_SETUP, true);
        break;
      case ST_SETUP:
        if (!BusTurn::take()) {
          break;
        }
        if (!writeRegister(REGISTER_CONFIGURATION, CONFIGURATION)) {
          fail("configuration of the supply monitor not written", REASON_IO_ERROR);
          break;
        }
        operational();
        changeMachineState(ST_IDLE, true);
        break;
      case ST_IDLE:
        if (clock_.due(now)) {
          changeMachineState(S::READ_SHUNT, true);
        }
        break;
      case S::READ_SHUNT:
        if (!BusTurn::take()) {
          break;
        }
        if (!readRegister(REGISTER_SHUNT, &shunt_)) {
          fail("shunt register not read", REASON_IO_ERROR);
          break;
        }
        changeMachineState(S::READ_BUS, true);
        break;
      case S::READ_BUS: {
        if (!BusTurn::take()) {
          break;
        }
        uint16_t bus = 0;
        if (!readRegister(REGISTER_BUS, &bus)) {
          fail("bus register not read", REASON_IO_ERROR);
          break;
        }
        // While the battery is charged the sums of the consumption do not grow (PWR-014).
        meter_.add(bus, static_cast<int16_t>(shunt_), esp_timer_get_time(), charging_());
        readings_++;
        *supply_volts_ = static_cast<float>(meter_.mv()) / 1000.0f;
        changeMachineState(ST_IDLE, true);
        break;
      }
      default:
        fail("state with no handler", REASON_NO_HANDLER);
        break;
    }
  }

  /// After the retries are exhausted the supply monitor is tried again every 10 s.
  /** The base stays in use for hours: a fault that passes must not stop the machine for good. */
  ErrorPolicy errorPolicy(uint16_t reason_id) const override
  {
    ErrorPolicy policy = StateMachine::errorPolicy(reason_id);
    policy.failure_restart_ms = 10000;
    return policy;
  }

  /// The readings go on during an emergency: the sums must not have holes.
  bool stopsOnEmergency() const override
  {
    return false;
  }

private:
  static constexpr uint8_t ADDRESS = 0x42;
  static constexpr uint8_t REGISTER_CONFIGURATION = 0x00;
  static constexpr uint8_t REGISTER_SHUNT = 0x01;
  static constexpr uint8_t REGISTER_BUS = 0x02;
  /// 16 V bus range, 320 mV shunt range, 64 samples on both, shunt and bus continuous.
  static constexpr uint16_t CONFIGURATION = 0x1F77;

  bool readRegister(uint8_t number, uint16_t * value)
  {
    Wire.beginTransmission(ADDRESS);
    Wire.write(number);
    if (Wire.endTransmission(false) != 0) {
      return false;
    }
    if (Wire.requestFrom(ADDRESS, static_cast<uint8_t>(2)) != 2) {
      return false;
    }
    const uint8_t high = Wire.read();
    const uint8_t low = Wire.read();
    *value = static_cast<uint16_t>((high << 8) | low);
    return true;
  }

  bool writeRegister(uint8_t number, uint16_t value)
  {
    Wire.beginTransmission(ADDRESS);
    Wire.write(number);
    Wire.write(static_cast<uint8_t>(value >> 8));
    Wire.write(static_cast<uint8_t>(value & 0xFF));
    return Wire.endTransmission() == 0;
  }

  float * supply_volts_;
  bool (*charging_)();
  EnergyMeter meter_;
  uint32_t readings_ = 0;
  PeriodClock clock_{WINDOW_MS};
  uint16_t shunt_ = 0;
};

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_POWER_MONITOR_HPP_
