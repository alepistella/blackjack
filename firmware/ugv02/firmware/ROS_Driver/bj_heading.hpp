// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Machine of the heading: zero of the gyro, heading hold with the fused heading, tables
/// that learn, record.

#ifndef BLACKJACK_BASE_FW__BJ_HEADING_HPP_
#define BLACKJACK_BASE_FW__BJ_HEADING_HPP_

#include <Arduino.h>

#include "bj_logic.hpp"
#include "bj_state_machine.hpp"

namespace bj
{

/// What the machine needs of the base, by pointer and by function: nothing is copied.
struct HeadingBindings
{
  const double * gyro_z;                  ///< rate gyro about the vertical, counts.
  bool (*resting)();                      ///< true while the rover is at rest.
  double (*setpoint)(uint8_t);            ///< wanted speed of a side, m/s.
  double (*speed)(uint8_t);               ///< measured speed of a side, m/s.
  bool (*own_input)();                    ///< true with the inputs 1, 2 and 3.
  size_t (*load)(uint8_t *, size_t);      ///< read the record; bytes read.
  bool (*save)(const uint8_t *, size_t);  ///< write the record; true when written.
  bool (*calibrating)();                  ///< true while a calibration cycle runs.
  double (*travel)(uint8_t);              ///< travel summed of a side to this moment, m.
};

/// Machine that keeps the heading of the rover with its rate gyro and its encoders (SPD-017 to
/// SPD-021, SPD-023, SPD-028, SPD-029).
/**
 * The idea is of the owner (2026-12-10): the base measures by itself how
 * much it turns, keeps the line, and finds what each side needs at each
 * speed, going forward and going backward, on the terrain in use.
 * Derivation and choice of the gains: BJ-FST-001, chapters 15, 18 and 19.
 *
 * - IDLE: the rover is at rest. After 1 s with no reading refused, the zero
 *   of the gyro is updated at every step; a reading far from the zero (the
 *   rover moved by hand) is refused. A changed calibration goes to SAVE
 *   after 2 s at rest and 2 s after the change was seen, and never during
 *   a calibration cycle.
 * - HOLD: the two set-points are equal, at least 0.04 m/s in size, the
 *   wheels do not roll against them, the hold is on, the zero is valid and
 *   the input is 1, 2 or 3. The heading is the fused one of bj::HeadingFusion:
 *   the gyro, corrected by the difference of travel between the sides when
 *   the fusion is on, the side balance of the terrain is known well enough
 *   and the set-point is 0.20 m/s or less in size, the gyro alone otherwise
 *   (decided when the hold begins). The
 *   steering correction follows the law of bj::HeadingHold. When a hold at
 *   0.045 m/s or more ends settled, the table of its direction learns. In a
 *   leg of a calibration cycle the machine teaches nothing by itself: the
 *   machine CALIB takes what the hold found when the leg is completed.
 * - FREE: the rover moves and the hold does not apply. The steering
 *   correction is the value of the table of the direction of the motion.
 * - SAVE: the record of the calibration is written to the flash, once.
 *
 * The machine works every 20 ms. It never drives the wheels: the machine of
 * the motion asks it for the steering correction. It keeps the record of
 * the whole calibration, which other machines change too: each change is
 * counted by bj::Calibration, and the machine writes when the count moves.
 */
class Heading : public StateMachine
{
public:
  /// \param[in] bindings variables and functions of the base.
  /// \param[in] calibration calibration of the base, shared with the other machines.
  Heading(const HeadingBindings & bindings, Calibration * calibration)
  : StateMachine("HEADING", 1, HEADING_TRANSITIONS, HEADING_TRANSITION_COUNT),
    bind_(bindings),
    cal_(calibration)
  {
  }

  /// A command 160, 161, 165 or 166 came. It is answered by the machine.
  /// \param[in] command 160, 161, 165 or 166.
  /// \param[in] value field `cmd` of command 160 (0 hold off, 1 hold on, 2 factory tables of
  /// the correction and no side balance, 3 factory calibration of the terrain in use, 4 of the
  /// five terrains, 5 fused heading off, 6 fused heading on, 7 the side balances given by
  /// the host in use, 8 not in use, 9 the ones given written in place of the stored ones),
  /// or field `ter` of command 165.
  /// \param[in] forward field `bf` of command 160 with 7: side balance going forward, parts
  /// per hundred thousand; BALANCE_FIELD_NONE when it is not there.
  /// \param[in] backward field `bb`, the same going backward.
  void request(
    int command, int32_t value, int32_t forward = BALANCE_FIELD_NONE,
    int32_t backward = BALANCE_FIELD_NONE)
  {
    if (command == 160) {
      // A slot of its own: a reading or a choice of the terrain read in the same step does
      // not take the place of the hold switched off (of two commands 160 the last wins).
      hold_value_ = value;
      hold_given_[0] = forward;
      hold_given_[1] = backward;
      hold_pending_ = true;
      return;
    }
    if (command == 161 || command == 166) {
      // A place for each reading too: a reading is answered also when a choice of the
      // terrain or the other reading is read in the same pass (SPD-021).
      read_pending_[command == 161 ? 0 : 1] = true;
      return;
    }
    command_ = command;
    command_value_ = value;
    pending_ = true;
  }

  /// \return steering correction for the set-points of now, a share of the speed (SPD-018).
  double steer() const
  {
    if (state() == S::HOLD && zeroValid()) {
      return hold_.correction();
    }
    if (!bind_.own_input()) {
      return 0.0;  // the reference drives: nothing of this machine is applied
    }
    const double left = bind_.setpoint(0);
    const double right = bind_.setpoint(1);
    if (left == 0.0 && right == 0.0) {
      return 0.0;
    }
    const double mean = 0.5 * (left + right);
    return cal_->active().trim[directionOf(mean)].value(mean);
  }

  /// \return true while the hold is switched on (command 160).
  bool holdOn() const
  {
    return hold_on_;
  }

  /// \return true while the fused heading is switched on (command 160, SPD-029).
  bool fuseOn() const
  {
    return fuse_on_;
  }

  /// \return true when the encoders are used in the hold in progress, or were to the end of
  /// the last one.
  bool fused() const
  {
    return fusion_.encoders();
  }

  /// \return field `fz`: 1 the encoders used in the hold in progress or in the last one, 2 used
  /// and then dropped in it, 0 not used.
  uint8_t fusedState() const
  {
    return fusion_.dropped() ? 2 : (fusion_.used() ? 1 : 0);
  }

  /// \return true when the zero of the gyro is valid.
  bool zeroValid() const
  {
    return zero_.valid() && gyroFresh();
  }

  /// Called once per decoded gyro field, even when its values are unchanged.
  void gyroFrame(uint32_t now)
  {
    gyro_gap_ = gyro_gap_ || (gyro_seen_ && now - gyro_ms_ > GYRO_MAX_AGE_MS);
    gyro_seen_ = true;
    gyro_ms_ = now;
  }

  void invalidateGyro(uint32_t now)
  {
    gyro_seen_ = false;
    gyro_gap_ = false;
    zero_.invalidate();
    zero_block_.valid = false;
    quiet_since_ms_ = now;
  }

  bool gyroFresh() const
  {
    return gyro_seen_ && !gyro_gap_ && millis() - gyro_ms_ <= GYRO_MAX_AGE_MS;
  }

  GyroZeroBlock zeroBlock() const
  {
    return zero_block_;
  }

  /// \return zero of the gyro, counts.
  double zero() const
  {
    return zero_.value();
  }

  /// The block of rest readings in progress is dropped and a new one begins: asked by the
  /// machine CALIB at the start of a cycle, so that the block of its first rest is wholly
  /// inside that rest (SPD-024).
  void restartBlock()
  {
    zero_.unwatch();
  }

  /// \return steady blocks of rest readings taken since power-on (SPD-017, SPD-024).
  uint32_t zeroBlocks() const
  {
    return zero_.blocks();
  }

  /// \return heading of the hold in progress or of the last one, degrees.
  double headingDeg() const
  {
    return hold_.headingDeg();
  }

  /// \param[in] direction 0 forward, 1 backward.
  /// \param[in] index point of the table, 0 to 5.
  /// \return point of the table of the steering correction of the terrain in use.
  double tablePoint(uint8_t direction, uint8_t index) const
  {
    return cal_->active().trim[direction].point(index);
  }

  /// \return travel of the hold in progress or of the last one, m.
  double holdDistance() const
  {
    return hold_.distance();
  }

  /// \return true while the side balances given by the host are in use (SPD-031).
  bool balancesGiven() const
  {
    return given_on_;
  }

  /// \return side balance the fused heading uses in the hold in progress, or used in the
  /// last one; 0 when the encoders were not used.
  double holdBalance() const
  {
    return fusion_.balance();
  }

  /// \return integral term of the hold in progress or of the last one.
  double holdIntegral() const
  {
    return hold_.integral();
  }

  /// \return true when the calibration in use is the one in the flash.
  bool saved() const
  {
    return saved_ && cal_->revision() == seen_revision_;
  }

  /// A leg of a calibration cycle begins or ends (SPD-019, SPD-025): in a leg the holds
  /// teach nothing by themselves. The machine CALIB takes what a hold found, with the rule
  /// of the cycle, only when its leg was completed: a leg that is cut teaches nothing.
  /// \param[in] on true while a leg of a cycle runs.
  /// \param[in] zero mean of its accepted rest block when on is true.
  /// \param[in] leg_speed speed of the leg with its sign, m/s, when on is true; zero when
  /// the cycle does not say it (SPD-018).
  void setCycle(bool on, double zero, double leg_speed = 0.0)
  {
    cycle_ = on;
    cycle_zero_ = zero;
    // As the base carries a set-point, in single precision: the set-point of the leg at its
    // speed is then never larger in size than this.
    leg_speed_ = on ? static_cast<double>(static_cast<float>(leg_speed)) : 0.0;
    if (on) {
      of_cycle_ = true;  // the hold in progress, if any, is of a leg too
    }
  }

  /// \return factor of the gains of the hold in progress or of the last one (SPD-018).
  double holdGainFactor() const
  {
    return hold_.factor();
  }

  /// \return what the last hold that ended was (SPD-026).
  HoldResult lastHold() const
  {
    return last_;
  }

protected:
  using S = HeadingStates;

  void step(uint32_t now) override
  {
    if (!gyroFresh()) {
      zero_.invalidate();
      zero_block_.valid = false;
      quiet_since_ms_ = now;
      gyro_gap_ = false;
    }
    if (state() == ST_IDLE && !bind_.resting()) {
      zero_.unwatch();
    }
    switch (state()) {
      case ST_INIT:
        changeMachineState(ST_SETUP, true);
        break;
      case ST_SETUP:
        loadCalibration();
        operational();
        changeMachineState(ST_IDLE, true);
        break;
      case ST_IDLE:
      case S::HOLD:
      case S::FREE:
        if (hold_pending_) {
          hold_pending_ = false;
          const int other = command_;
          const int32_t other_value = command_value_;
          command_ = 160;
          command_value_ = hold_value_;
          command_given_[0] = hold_given_[0];
          command_given_[1] = hold_given_[1];
          answer(carryOut());
          command_ = other;
          command_value_ = other_value;
        }
        if (pending_) {
          pending_ = false;
          answer(carryOut());
        }
        answerReadings();
        if (clock_.due(now)) {
          const double elapsed =
            static_cast<double>(static_cast<uint32_t>(now - stepped_ms_)) * 1e-3;
          stepped_ms_ = now;
          work(now, elapsed > HOLD_STEP_MAX_S ? HOLD_STEP_MAX_S : elapsed);
        }
        break;
      case S::SAVE:
        writeCalibration();
        changeMachineState(ST_IDLE, true);
        break;
      default:
        fail("state with no handler", REASON_NO_HANDLER);
        break;
    }
  }

  /// While an emergency is in force (the base latched, SAF-007) the record of the flash is
  /// still read, once, and the two readings are still answered: commands 161 and 166
  /// (SPD-020, SPD-021; FW-D-079). Nothing is changed, written or driven; a command 160 or
  /// 165 is refused at once.
  void emergencyState(uint32_t now) override
  {
    if (emergencyActive()) {
      loadCalibration();
      // A command that would change something is refused at once and not kept: carried out
      // at the release it would change the calibration long after it was asked.
      if (hold_pending_) {
        hold_pending_ = false;
        const int other = command_;
        command_ = 160;
        answer(false);
        command_ = other;
      }
      if (pending_) {
        pending_ = false;
        answer(false);
      }
      answerReadings();
    }
    StateMachine::emergencyState(now);
  }

  void onEnterState(uint32_t state) override
  {
    if (state == S::HOLD) {
      beginHold();
    } else if (state == ST_IDLE) {
      quiet_since_ms_ = millis();
    }
  }

private:
  /// \return true when every condition of the hold is met (SPD-018).
  bool holdApplies() const
  {
    const double left = bind_.setpoint(0);
    // Wheels that still roll against the command (a reversal) would turn the law around.
    const bool with_command = bind_.speed(0) * left >= 0.0 && bind_.speed(1) * left >= 0.0;
    return hold_on_ && zeroValid() && bind_.own_input() && holdSpeed(left) &&
           left == bind_.setpoint(1) && with_command;
  }

  /// \param[in] setpoint set-point of the two sides now, m/s.
  /// \return true when it is the ramp at the end of a leg of a calibration cycle (SPD-024):
  /// in a leg, of the sign of the hold and smaller in size than the set-point the hold began
  /// with. The hold then goes on with what it has (SPD-018): ended and begun again at every
  /// step of the ramp it would start from the table each time.
  bool rampOfLeg(double setpoint) const
  {
    return cycle_ && setpoint * hold_speed_ > 0.0 && fabs(setpoint) < fabs(hold_speed_);
  }

  /// One step of 20 ms in IDLE, HOLD or FREE.
  void work(uint32_t now, double seconds)
  {
    if (cal_->revision() != seen_revision_) {
      // The calibration was changed, here or by another machine: it is written at rest, 2 s
      // after the change was seen (SPD-020).
      seen_revision_ = cal_->revision();
      changed_ms_ = now;
      unsaved_ = true;
      saved_ = false;
    }
    const bool resting = bind_.resting();
    const uint32_t blocks_before = zero_.blocks();
    // Every reading at rest goes to the blocks from which a wrong zero is found again; a
    // rover that moves ends the block in progress (SPD-017).
    if (resting && state() == ST_IDLE && gyroFresh()) {
      zero_.watch(*bind_.gyro_z);
      if (zero_.blocks() != blocks_before) {
        zero_block_ = GyroZeroBlock{zero_.blocks(), now, zero_.value(), true};
      }
    } else {
      zero_.unwatch();
    }
    switch (state()) {
      case ST_IDLE:
        if (!resting) {
          changeMachineState(holdApplies() ? S::HOLD : S::FREE, true);
        } else if (
          unsaved_ && !bind_.calibrating() && inStateFor(now) >= TRIM_SAVE_REST_MS &&
          static_cast<uint32_t>(now - changed_ms_) >= TRIM_SAVE_REST_MS) {
          // Not during a calibration cycle: its rests are for the zero of the gyro.
          changeMachineState(S::SAVE, true);
        } else if (!gyroFresh() || zero_.blocks() != blocks_before) {
          // A steady block was taken in this step: the zero is its mean, and the reading that
          // completed it, which is in that mean, is not added to it again (SPD-017).
        } else if (zero_.far(*bind_.gyro_z)) {
          quiet_since_ms_ = now;  // moved by hand: 1 s of quiet is asked again
        } else if (static_cast<uint32_t>(now - quiet_since_ms_) >= GYRO_ZERO_SETTLE_MS) {
          zero_.add(*bind_.gyro_z);
        }
        break;
      case S::HOLD:
        if (resting) {
          endHold();
          changeMachineState(ST_IDLE, true);
        } else if (!holdApplies()) {
          endHold();
          changeMachineState(S::FREE, true);
        } else if (bind_.setpoint(0) != hold_speed_ && !rampOfLeg(bind_.setpoint(0))) {
          // Another speed is asked: the hold ends for the old one and begins for the new.
          endHold();
          beginHold();
        } else {
          const double metres = 0.5 * (fabs(bind_.speed(0)) + fabs(bind_.speed(1))) * seconds;
          const double travel[2] = {bind_.travel(0), bind_.travel(1)};
          const double turn = fusion_.step(
            gyroRate(*bind_.gyro_z, hold_zero_), seconds, travel[0] - travel_[0],
            travel[1] - travel_[1]);
          travel_[0] = travel[0];
          travel_[1] = travel[1];
          hold_.turn(turn, metres, hold_speed_ < 0.0 ? -1 : 1);
        }
        break;
      default:  // FREE
        if (resting) {
          changeMachineState(ST_IDLE, true);
        } else if (holdApplies()) {
          changeMachineState(S::HOLD, true);
        }
        break;
    }
  }

  /// A hold begins at the set-point of now, from the table of its direction (SPD-018).
  void beginHold()
  {
    // In a leg of a cycle that gave its speed the hold is the hold of that speed, whatever
    // the set-point of the ramp at which it begins (SPD-018, SPD-024).
    const double asked = bind_.setpoint(0);
    hold_speed_ =
      (cycle_ && asked * leg_speed_ > 0.0 && fabs(asked) <= fabs(leg_speed_)) ? leg_speed_ : asked;
    hold_zero_ = cycle_ ? cycle_zero_ : zero_.value();
    hold_start_ = cal_->active().trim[directionOf(hold_speed_)].value(hold_speed_);
    hold_.begin(hold_start_, hold_speed_);
    // The encoders are used when the fusion is on, the side balance of the terrain is known
    // well enough and the speed is one at which they are the better sensor: decided here,
    // for the whole hold (SPD-029).
    // With side balances given by the host (SPD-031) the one of the direction of the hold is
    // used, whatever the base has found.
    fusion_.begin(
      fuse_on_ && (given_on_ || cal_->active().balanceUsable(directionOf(hold_speed_))) &&
        fuseSpeed(hold_speed_),
      given_on_ ? given_[directionOf(hold_speed_)]
                : cal_->active().balance[directionOf(hold_speed_)]);
    travel_[0] = bind_.travel(0);
    travel_[1] = bind_.travel(1);
    of_cycle_ = cycle_;
  }

  /// A hold ends: in ordinary driving the table of its direction learns (SPD-019).
  /**
   * Fast enough and settled, and a change of 0.001 or more. In a leg of a
   * calibration cycle nothing is learned here: what the hold found is kept
   * in the result, with whether the rule of the cycle would take it (0.5 m
   * or more, the integral term not at its limit).
   */
  void endHold()
  {
    const uint8_t direction = directionOf(hold_speed_);
    const bool fast = fabs(hold_speed_) >= LEARN_SPEED_MIN;
    bool learned = false;
    // A hold that began in a leg of a cycle teaches nothing here, also when the cycle was cut
    // before the hold ended (the rover still rolls when the machine CALIB says so).
    if (!cycle_ && !of_cycle_ && fast && zeroValid() && hold_.converged()) {
      learned = cal_->active().trim[direction].learn(hold_speed_, hold_.integral());
      if (learned) {
        cal_->touch();
      }
    }
    last_.serial++;
    last_.direction = direction;
    last_.speed = fabs(hold_speed_);
    last_.before = hold_start_;
    last_.integral = hold_.integral();
    last_.distance = hold_.distance();
    last_.rms_deg = hold_.rmsDeg();
    last_.shift_m = hold_.shiftM();
    last_.taught = fast && hold_.taught();
    last_.learned = learned;
    last_.heading_deg = hold_.headingDeg();
    last_.gyro_deg = fusion_.gyroDeg();
    last_.seconds = fusion_.seconds();
    last_.travel_m[0] = fusion_.travelM(0);
    last_.travel_m[1] = fusion_.travelM(1);
    last_.bias_dps = fusion_.biasDps();
    last_.gates = fusion_.gates();
    last_.fused = fusion_.used();
    last_.dropped = fusion_.dropped();
  }

  /// Read the record of the flash, once; factory values when it is not good (SPD-020).
  /**
   * SETUP comes again after an emergency or an error: the calibration in
   * use then stays, so that what was learned and not yet written is not
   * lost. A record of an earlier form is taken and counted as a change, so
   * that it is written again in the form of now at the first rest.
   */
  void loadCalibration()
  {
    if (loaded_) {
      return;
    }
    loaded_ = true;
    const size_t count = bind_.load(record_, sizeof(record_));
    const RecordKind kind = decodeCalibration(record_, count, cal_);
    if (kind == RECORD_NONE) {
      *cal_ = Calibration();
    }
    saved_ = kind == RECORD_FULL;
    seen_revision_ = cal_->revision();
    if (kind == RECORD_OLD || kind == RECORD_BEFORE) {
      cal_->touch();  // written again in the form of now at the first rest
    }
  }

  /// Write the record to the flash, once; a refused write is not tried again by itself.
  void writeCalibration()
  {
    encodeCalibration(*cal_, record_);
    seen_revision_ = cal_->revision();
    saved_ = bind_.save(record_, sizeof(record_));
    unsaved_ = false;
  }

  /// Answer the readings that are waiting, 161 then 166, after what was carried out in this
  /// pass: they say the calibration as it is now (SPD-021).
  void answerReadings()
  {
    for (uint8_t reading = 0; reading < 2; reading++) {
      if (read_pending_[reading]) {
        read_pending_[reading] = false;
        const int other = command_;
        command_ = reading == 0 ? 161 : 166;
        answer(true);
        command_ = other;
      }
    }
  }

  /// Carry out the pending command 160 or 165 (SPD-021, SPD-023).
  /// \return true when it was taken.
  bool carryOut()
  {
    // What changes the calibration is taken at rest only, and never during a cycle.
    const bool quiet = bind_.resting() && state() == ST_IDLE && !bind_.calibrating();
    if (command_ == 165) {
      return quiet && cal_->choose(command_value_);
    }
    if (command_value_ == 0 || command_value_ == 1) {
      hold_on_ = (command_value_ == 1);
      return true;
    }
    if (command_value_ == 5 || command_value_ == 6) {
      // A setting, taken at any time: the hold in progress goes on as it began (SPD-029).
      fuse_on_ = (command_value_ == 6);
      return true;
    }
    if (command_value_ == 7) {
      // A setting too, kept until the next power-on (SPD-031): both fields or nothing.
      double forward = 0.0;
      double backward = 0.0;
      if (
        !balanceOfField(command_given_[0], &forward) ||
        !balanceOfField(command_given_[1], &backward)) {
        return false;
      }
      given_[0] = forward;
      given_[1] = backward;
      given_on_ = true;
      return true;
    }
    if (command_value_ == 8) {
      given_on_ = false;
      return true;
    }
    if (command_value_ == 9) {
      // The balances given are written in place of the stored ones of the terrain in use, as
      // balances of the least number of legs that is used, so that the legs of later cycles
      // move them (SPD-032). Only while they are given, at rest and outside a cycle.
      if (!quiet || !given_on_) {
        return false;
      }
      TerrainProfile & profile = cal_->active();
      for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
        profile.balance[direction] = given_[direction];
        profile.balance_legs[direction] = BALANCE_FAR_LEGS;
        profile.balance_quality[direction] = balanceLegsQuality(BALANCE_FAR_LEGS);
      }
      cal_->touch();
      cal_->balanceCommand();
      return true;
    }
    if (!quiet || command_value_ < 2 || command_value_ > 4) {
      return false;
    }
    if (command_value_ == 2) {
      cal_->active().factoryTrim();
    } else if (command_value_ == 3) {
      cal_->active().factory();
    } else {
      cal_->factoryAll();
    }
    cal_->touch();
    cal_->balanceCommand();
    return true;
  }

  /// Send line 1019, or line 1022 for the commands of the terrain.
  void answer(bool accepted)
  {
    char text[416];
    int written = 0;
    if (command_ == 165 || command_ == 166) {
      written = formatTerrainLine(text, sizeof(text), command_, accepted, *cal_, saved());
    } else {
      const uint8_t direction = state() == S::HOLD ? directionOf(hold_speed_) : last_.direction;
      written = formatHeadingLine(
        text, sizeof(text), command_, accepted, state(), hold_on_, zeroValid(), zero_.value(),
        cal_->terrain(), direction, hold_.headingDeg(), steer(), cal_->active().trim[0],
        cal_->active().trim[1], saved(), fuse_on_, fusedState(), fusion_.biasDps(), fusion_.gates(),
        &cal_->active(), given_on_, given_[0], given_[1]);
    }
    if (written > 0) {
      Serial.println(text);
    }
  }

  GyroZeroBlock zero_block_;
  uint32_t gyro_ms_ = 0;
  bool gyro_seen_ = false;
  bool gyro_gap_ = false;
  double hold_zero_ = 0.0;
  double cycle_zero_ = 0.0;
  HeadingBindings bind_;
  Calibration * cal_;
  PeriodClock clock_{HEADING_STEP_MS};
  GyroZero zero_;
  HeadingHold hold_;
  HeadingFusion fusion_;
  double travel_[2] = {0.0, 0.0};
  HoldResult last_ = {};
  uint8_t record_[CALIBRATION_RECORD_BYTES] = {};
  double hold_speed_ = 0.0;
  double leg_speed_ = 0.0;
  double hold_start_ = 0.0;
  uint32_t stepped_ms_ = 0;
  uint32_t quiet_since_ms_ = 0;
  uint32_t changed_ms_ = 0;
  uint32_t seen_revision_ = 0;
  bool loaded_ = false;
  int command_ = 0;
  int32_t command_value_ = 0;
  int32_t hold_value_ = 0;
  bool pending_ = false;
  bool hold_pending_ = false;
  bool read_pending_[2] = {false, false};  ///< commands 161 and 166 waiting for their answer.
  bool hold_on_ = true;
  bool fuse_on_ = true;
  bool given_on_ = false;                  ///< side balances given by the host in use (SPD-031).
  double given_[DIRECTIONS] = {0.0, 0.0};  ///< those balances, forward and backward.
  int32_t hold_given_[DIRECTIONS] = {BALANCE_FIELD_NONE, BALANCE_FIELD_NONE};
  int32_t command_given_[DIRECTIONS] = {BALANCE_FIELD_NONE, BALANCE_FIELD_NONE};
  bool unsaved_ = false;
  bool saved_ = false;
  bool cycle_ = false;
  bool of_cycle_ = false;
};

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_HEADING_HPP_
