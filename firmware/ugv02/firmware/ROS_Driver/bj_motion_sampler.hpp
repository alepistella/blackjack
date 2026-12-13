// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Machine of the motion of the two sides: speeds, check of the capture, regulator.

#ifndef BLACKJACK_BASE_FW__BJ_MOTION_SAMPLER_HPP_
#define BLACKJACK_BASE_FW__BJ_MOTION_SAMPLER_HPP_

#include <Arduino.h>
#include <ESP32Encoder.h>
#include <PID_v2.h>

#include "bj_edge_capture.hpp"
#include "bj_logic.hpp"
#include "bj_state_machine.hpp"
#include "esp_timer.h"

namespace bj
{

/// What the machine needs of the code of the reference, by pointer: nothing is copied.
struct MotionBindings
{
  ESP32Encoder * encoders[2];
  PID_v2 * regulators[2];
  double * setpoints[2];
  double * metres_per_count;
  bool * reversed;
  bool * regulator_enabled;
  float * gains[3];
  double threshold;
  void (*drive[2])(float);
  void (*reinit_regulators)();
  double * reference_outputs[2];
  int32_t (*supply_mv)();
  double (*steer)();
  bool (*calibrating)();  ///< true while a calibration cycle runs.
  bool (*begin_drive)() = nullptr;
  void (*end_drive)() = nullptr;
  const bool * drive_enabled = nullptr;
};

/// Machine that closes the speed windows and, with a new input, runs the regulator.
/**
 * Its state is the input of the regulator (SPD-004): IDLE is the reference
 * input and the regulator of the reference drives the wheels; in WINDOWED,
 * PERIOD and MAPPED this machine computes and drives every 75 ms (SPD-006).
 * In MAPPED the output starts from the map of the output against the speed
 * and has no dead zone (SPD-009, SPD-010; BJ-FAD-001, 3.4). In the three
 * states the adaptation gives each side its travel per count and its
 * set-point (SPD-013, SPD-014), and the map follows the supply (SPD-015). The
 * windowed and the period-based speed are computed in every state (SPD-008).
 * Map and travel per count are those of the terrain in use, for the direction
 * of the motion (SPD-011, SPD-022, SPD-023): the machine reads them from the
 * calibration of the base and counts the changes it makes to it.
 */
class MotionSampler : public StateMachine
{
public:
  /// \param[in] bindings variables and functions of the reference.
  /// \param[in] capture machine of the capture unit.
  /// \param[in] calibration calibration of the base, shared with the other machines.
  MotionSampler(
    const MotionBindings & bindings, const EdgeCapture * capture, Calibration * calibration)
  : StateMachine("MOTION", 1, MOTION_SAMPLER_TRANSITIONS, MOTION_SAMPLER_TRANSITION_COUNT),
    bind_(bindings),
    capture_(capture),
    cal_(calibration)
  {
  }

  /// Ask for an input of the regulator (command 151). The answer is sent by the machine.
  /// \param[in] wanted 0 reference, 1 windowed, 2 period-based, 3 windowed with the map.
  void requestInput(int32_t wanted)
  {
    wanted_ = wanted;
    pending_ = true;
  }

  /// Ask to read the map (command 157) or to change it (command 156). Answered with line 1017.
  /// \param[in] change true to change it; the values are then the new map.
  /// \param[in] direction direction of motion of the map: 0 forward, 1 backward.
  /// \param[in] offset_left offset of the left side.
  /// \param[in] slope_left slope of the left side.
  /// \param[in] offset_right offset of the right side.
  /// \param[in] slope_right slope of the right side.
  void requestMap(
    bool change, int32_t direction, double offset_left, double slope_left, double offset_right,
    double slope_right)
  {
    map_change_ = change;
    map_direction_ = direction;
    map_wanted_[0] = {offset_left, slope_left};
    map_wanted_[1] = {offset_right, slope_right};
    map_pending_ = true;
  }

  /// Ask to read the adaptation (command 159) or to change the coefficient of the terrain
  /// (command 158). Answered with line 1018.
  /// \param[in] change true to change it.
  /// \param[in] terrain new coefficient of the terrain.
  void requestAdaptation(bool change, double terrain)
  {
    adapt_change_ = change;
    adapt_wanted_ = terrain;
    adapt_pending_ = true;
  }

  /// Ask to set one point of the tables of the travel (command 162). Answered with line 1018.
  /// \param[in] direction 0 forward, 1 backward.
  /// \param[in] index point, 0 to 5.
  /// \param[in] parts travel of one count over the nominal one, parts per ten thousand.
  void requestTravel(int32_t direction, int32_t index, int32_t parts)
  {
    travel_direction_ = direction;
    travel_index_ = index;
    travel_parts_ = parts;
    travel_pending_ = true;
  }

  /// Travel of a step of the count of a side, for the travel and the speeds of the reference
  /// (SPD-016): the step times the travel of one count of the direction of the step, at the
  /// last speed the side was asked, with the coefficient of the terrain: the same travel of
  /// one count that the speed windows use (SPD-013), so that the two travels agree.
  /// \param[in] side 0 left, 1 right.
  /// \param[in] counts step of the count, positive as the travel grows.
  /// \return travel of the step, m, signed.
  double odometryStep(uint8_t side, int64_t counts) const
  {
    return static_cast<double>(counts) * *bind_.metres_per_count *
           adapt_.travel(cal_->active().travel.value(
             directionOf(static_cast<double>(counts)), asked_[side].size()));
  }

  /// \param[in] side 0 left, 1 right.
  /// \return travel of the side summed at every speed window since the start, m (SPD-013).
  double travel(uint8_t side) const
  {
    return travels_[side].travel();
  }

  /// \param[in] side 0 left, 1 right.
  /// \return travel of the side to this moment, m: the travel summed at the windows and the
  /// travel of the counts that came after the last window. What the machine CALIB ends its
  /// legs on: a leg then ends within one of its steps, not within one window of 75 ms.
  double travelNow(uint8_t side) const
  {
    const int64_t moved = closed_us_ != 0 ? count(side) - closed_counts_[side] : 0;
    return travels_[side].travel() + static_cast<double>(moved) * metresPerCount(side, moved);
  }

  /// \param[in] side 0 left, 1 right.
  /// \return wanted speed of the side as commanded, m/s.
  double setpoint(uint8_t side) const
  {
    return bind_.regulators[side]->GetSetpoint();
  }

  /// \return true while the regulator of the reference must drive the wheels.
  bool referenceInput() const
  {
    return state() != S::WINDOWED && state() != S::PERIOD && state() != S::MAPPED;
  }

  /// \return true while both set-points are zero and the wheels are still (PWR-012).
  bool resting() const
  {
    return atRest();
  }

  /// \return input in use.
  uint8_t input() const
  {
    return select_.input();
  }

  /// \param[in] side 0 left, 1 right.
  double windowed(uint8_t side) const
  {
    return windows_[side].speed();
  }
  double period(uint8_t side) const
  {
    return periods_[side].speed();
  }
  uint32_t differences(uint8_t side) const
  {
    return checks_[side].differences();
  }

  /// \return how many commands 151 were taken, the input in use asked again included: the
  /// display shows each of them (DSP-021).
  uint32_t inputChoices() const
  {
    return input_choices_;
  }

  /// \param[in] side 0 left, 1 right.
  /// \return last output given to the motor driver by the regulator in use (EXT-009).
  int32_t applied(uint8_t side) const
  {
    if (referenceInput()) {
      return static_cast<int32_t>(lround(*bind_.reference_outputs[side]));
    }
    return applied_[side];
  }

  /// \param[in] side 0 left, 1 right.
  /// \return count of the side, positive in the direction in which the travel grows (EXT-004).
  int64_t count(uint8_t side) const
  {
    const int64_t raw = bind_.encoders[side]->getCount();
    return *bind_.reversed ? -raw : raw;
  }

  /// Record a bridge cut and drop the previous control sum.
  void cutDrive()
  {
    for (uint8_t side = 0; side < 2; side++) {
      applied_[side] = 0;
      own_[side].reset(0.0);
    }
  }

protected:
  using S = MotionSamplerStates;

  void step(uint32_t now) override
  {
    switch (state()) {
      case ST_INIT:
        // The input is a setting: it is 0 at power-on and is not touched here, so the machine
        // that starts again after an emergency or an error has the input it had (SPD-004).
        changeMachineState(ST_SETUP, true);
        break;
      case ST_SETUP:
        operational();
        changeMachineState(stateOfInput(), true);
        break;
      case ST_IDLE:
      case S::WINDOWED:
      case S::PERIOD:
      case S::MAPPED:
        carryOutCommands();
        asked_[0].note(bind_.regulators[0]->GetSetpoint());
        asked_[1].note(bind_.regulators[1]->GetSetpoint());
        if (clock_.due(now)) {
          closeWindow();
        }
        if (!referenceInput() && *bind_.regulator_enabled) {
          drive();
        }
        break;
      default:
        fail("state with no handler", REASON_NO_HANDLER);
        break;
    }
  }

  /// While an emergency is in force the settings are still taken and the speeds still
  /// measured; nothing is driven (SPD-004, SPD-008).
  void emergencyState(uint32_t now) override
  {
    if (emergencyActive()) {
      carryOutCommands();
      asked_[0].note(bind_.regulators[0]->GetSetpoint());
      asked_[1].note(bind_.regulators[1]->GetSetpoint());
      if (clock_.due(now)) {
        closeWindow();
      }
    }
    StateMachine::emergencyState(now);
  }

  void onEnterState(uint32_t state) override
  {
    if (state == S::WINDOWED || state == S::PERIOD || state == S::MAPPED) {
      for (uint8_t side = 0; side < 2; side++) {
        own_[side].reset(0.0);
        applied_[side] = 0;
      }
    } else if (state == ST_IDLE && left_new_input_) {
      // Back to the reference after another input was in use, by command 151: its regulator
      // starts from zero again.
      bind_.reinit_regulators();
      left_new_input_ = false;
    }
    if (state == S::WINDOWED || state == S::PERIOD || state == S::MAPPED) {
      // Kept until IDLE is entered, also across the states of an emergency or an error.
      left_new_input_ = true;
    }
  }

private:
  /// \return true when the calibration may be changed: at rest (SAF-004), and not while a
  /// calibration cycle runs, which is run on one calibration from its start to its end.
  bool changeable() const
  {
    return atRest() && !bind_.calibrating();
  }

  /// \return true when both set-points are zero and no count came in the last window.
  bool atRest() const
  {
    return bind_.regulators[0]->GetSetpoint() == 0.0 && bind_.regulators[1]->GetSetpoint() == 0.0 &&
           windows_[0].speed() == 0.0 && windows_[1].speed() == 0.0;
  }

  /// Run the pending request (SAF-004, SAF-005).
  /// \return true when the input was changed or was already the one asked.
  bool change()
  {
    if (wanted_ == INPUT_PERIOD && !capture_->ready()) {
      return false;
    }
    if (!select_.request(wanted_, atRest())) {
      return false;
    }
    // While an emergency is in force the input is taken and the state waits: the machine
    // enters the state of its input when it works again.
    if (state() != ST_EMERGENCY && stateOfInput() != state()) {
      changeMachineState(stateOfInput(), true);
    }
    return true;
  }

  /// \return state of the machine in which the input in use drives.
  uint32_t stateOfInput() const
  {
    if (select_.input() == INPUT_WINDOWED) {
      return S::WINDOWED;
    }
    if (select_.input() == INPUT_PERIOD) {
      return S::PERIOD;
    }
    return select_.input() == INPUT_MAPPED ? static_cast<uint32_t>(S::MAPPED) : ST_IDLE;
  }

  /// Carry out the commands that wait: input, map, coefficient of the terrain, travel.
  void carryOutCommands()
  {
    if (pending_) {
      pending_ = false;
      const bool taken = change();
      input_choices_ += taken ? 1 : 0;
      answer(taken);
    }
    if (map_pending_) {
      map_pending_ = false;
      answerMap();
    }
    if (adapt_pending_) {
      adapt_pending_ = false;
      answerAdaptation();
    }
    if (travel_pending_) {
      travel_pending_ = false;
      answerTravel();
    }
  }

  /// Send line 1013.
  void answer(bool accepted)
  {
    char text[64];
    if (formatInputAnswer(text, sizeof(text), accepted, select_.input()) > 0) {
      Serial.println(text);
    }
  }

  /// Carry out the pending command of the map and send line 1017 (SPD-011, SPD-012).
  void answerMap()
  {
    bool accepted = map_direction_ == 0 || map_direction_ == 1;
    if (accepted && map_change_) {
      // As a change of input, a change of the map is taken only at rest (SAF-004).
      accepted = changeable() && cal_->active().map.set(
                                   map_direction_, map_wanted_[0].offset, map_wanted_[0].slope,
                                   map_wanted_[1].offset, map_wanted_[1].slope);
      if (accepted) {
        cal_->active().set_bits |= mapBit(static_cast<uint8_t>(map_direction_));
        cal_->touch();
      }
    }
    // A direction that is refused is answered with the forward map (SPD-012).
    const uint8_t shown = map_direction_ == 1 ? 1 : 0;
    char text[128];
    if (
      formatMapLine(
        text, sizeof(text), map_change_ ? 156 : 157, accepted, cal_->terrain(), shown,
        cal_->active().map) > 0) {
      Serial.println(text);
    }
  }

  /// Carry out the pending command of the adaptation and send line 1018 (SPD-014).
  void answerAdaptation()
  {
    // As the map, the coefficient of the terrain changes only at rest (SAF-004).
    const bool accepted = !adapt_change_ || (changeable() && adapt_.setTerrain(adapt_wanted_));
    sendAdaptLine(adapt_change_ ? 158 : 159, accepted);
  }

  /// Carry out the pending command 162 and send line 1018 (SPD-022).
  void answerTravel()
  {
    // As the map, a point of the travel changes only at rest (SAF-004).
    const bool accepted = changeable() && cal_->active().travel.set(
                                            travel_direction_, travel_index_,
                                            static_cast<double>(travel_parts_) * 1e-4);
    if (accepted) {
      cal_->active().set_bits |=
        travelBit(static_cast<uint8_t>(travel_direction_), static_cast<uint8_t>(travel_index_));
      cal_->touch();
    }
    sendAdaptLine(162, accepted);
  }

  /// Send line 1018.
  void sendAdaptLine(int command, bool accepted)
  {
    char text[192];
    if (
      formatAdaptLine(
        text, sizeof(text), command, accepted, cal_->terrain(), adapt_, cal_->active().travel) >
      0) {
      Serial.println(text);
    }
  }

  /// \param[in] side 0 left, 1 right.
  /// \return wanted speed of the side with the steering correction of the heading (SPD-013).
  double wanted(uint8_t side) const
  {
    return Adaptation::setpoint(
      side, bind_.regulators[0]->GetSetpoint(), bind_.regulators[1]->GetSetpoint(), bind_.steer());
  }

  /// \param[in] side 0 left, 1 right.
  /// \param[in] counts step of the count of the side in the window that closes.
  /// \return travel of one count of the side in that window, m (SPD-013): the one of the
  /// direction in which the count moved, at the last speed the side was asked.
  double metresPerCount(uint8_t side, int64_t counts) const
  {
    const double scale =
      cal_->active().travel.value(directionOf(static_cast<double>(counts)), asked_[side].size());
    return *bind_.metres_per_count * adapt_.travel(scale);
  }

  /// Close the window of both sides and, with a new input, compute the regulator.
  void closeWindow()
  {
    const int64_t now_us = esp_timer_get_time();
    const double period_s = static_cast<double>(now_us - closed_us_) * 1e-6;
    supply_.add(static_cast<double>(bind_.supply_mv()));
    for (uint8_t side = 0; side < 2; side++) {
      const int64_t counts = count(side);
      const int64_t moved = closed_us_ != 0 ? counts - closed_counts_[side] : 0;
      const double metres = metresPerCount(side, moved);
      closed_counts_[side] = counts;
      travels_[side].add(moved, metres);
      windows_[side].close(counts, now_us, metres);
      if (capture_->ready()) {
        const EdgeCapture::Reading reading = capture_->read(side);
        const int64_t sign = *bind_.reversed ? -1 : 1;
        periods_[side].close(
          sign * reading.mark_count, reading.mark_ticks, reading.mark_us, now_us, metres,
          capture_->tickHz());
        checks_[side].compare(sign * reading.count, counts);
      }
    }
    if (
      !referenceInput() && *bind_.regulator_enabled && closed_us_ != 0 &&
      (!bind_.drive_enabled || *bind_.drive_enabled)) {
      for (uint8_t side = 0; side < 2; side++) {
        // The integral gain of command 2 times its share at the set-point of the side
        // (SPD-033); the sum of the regulator is not touched.
        own_[side].setGains(
          *bind_.gains[0], *bind_.gains[1] * integralShare(wanted(side)), *bind_.gains[2]);
        own_[side].compute(wanted(side), measured(side), period_s);
      }
    }
    closed_us_ = now_us;
  }

  /// \return speed that feeds the regulator of a side in the current state.
  double measured(uint8_t side) const
  {
    return state() == S::PERIOD ? periods_[side].speed() : windows_[side].speed();
  }

  /// Apply the last outputs, with the two rules the reference applies to its own.
  void drive()
  {
    if (bind_.begin_drive && !bind_.begin_drive()) {
      return;
    }
    for (uint8_t side = 0; side < 2; side++) {
      const bool resting = bind_.regulators[side]->GetSetpoint() == 0.0 && measured(side) == 0.0;
      if (state() == S::MAPPED) {
        const double feed =
          cal_->active().map.feedForward(side, wanted(side), supplyFactor(supply_.mv()));
        applied_[side] = mappedOutput(feed, own_[side].output(), resting);
        if (resting) {
          // The next motion starts from the map alone, with no sum left over.
          own_[side].reset(0.0);
        }
      } else {
        applied_[side] = appliedOutput(own_[side].output(), bind_.threshold, resting);
      }
      bind_.drive[side](static_cast<float>(applied_[side]));
    }
    if (bind_.end_drive) {
      bind_.end_drive();
    }
  }

  MotionBindings bind_;
  const EdgeCapture * capture_;
  InputSelect select_;
  PeriodClock clock_{WINDOW_MS};
  SpeedWindow windows_[2];
  PeriodSpeed periods_[2];
  CaptureCheck checks_[2];
  Regulator own_[2];
  int32_t applied_[2] = {0, 0};
  Calibration * cal_;
  Adaptation adapt_;
  LastSpeed asked_[2];
  TravelSum travels_[2];
  int64_t closed_counts_[2] = {0, 0};
  int32_t travel_direction_ = 0;
  int32_t travel_index_ = 0;
  int32_t travel_parts_ = 0;
  bool travel_pending_ = false;
  int32_t map_direction_ = 0;
  SupplyMean supply_;
  double adapt_wanted_ = 0.0;
  bool adapt_change_ = false;
  bool adapt_pending_ = false;
  MapSide map_wanted_[2] = {{0.0, 0.0}, {0.0, 0.0}};
  bool map_change_ = false;
  bool map_pending_ = false;
  int64_t closed_us_ = 0;
  int32_t wanted_ = 0;
  bool pending_ = false;
  uint32_t input_choices_ = 0;
  bool left_new_input_ = false;
};

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_MOTION_SAMPLER_HPP_
