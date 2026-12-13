// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Machine of the calibration cycle: a leg forward and a leg backward at one speed.

#ifndef BLACKJACK_BASE_FW__BJ_CALIBRATOR_HPP_
#define BLACKJACK_BASE_FW__BJ_CALIBRATOR_HPP_

#include <Arduino.h>

#include <atomic>

#include "bj_logic.hpp"
#include "bj_state_machine.hpp"

namespace bj
{

/// What the machine needs of the base, by function: nothing is copied, no machine is held.
struct CalibratorBindings
{
  bool (*resting)();              ///< true while the rover is at rest (condition of SAF-004).
  uint8_t (*input)();             ///< input of the regulator in use, 0 to 3.
  double (*setpoint)(uint8_t);    ///< wanted speed of a side as commanded, m/s.
  double (*speed)(uint8_t);       ///< windowed speed of a side, m/s.
  double (*travel)(uint8_t);      ///< travel summed of a side, m.
  int64_t (*count)(uint8_t);      ///< count of a side.
  int32_t (*applied)(uint8_t);    ///< output applied to a side.
  int32_t (*supply_mv)();         ///< supply voltage, mV.
  void (*drive)(double, double);  ///< give the two set-points, m/s: the only write of the machine.
  void (*renew)();                ///< renew the motion time-out of the base (SAF-002).
  bool (*hold_on)();              ///< true while the heading hold is switched on.
  bool (*zero_valid)();           ///< true when the zero of the gyro is valid.
  bool (*holding)();              ///< true while the heading hold is in force.
  HoldResult (*hold_result)();    ///< what the last hold that ended was.
  /// Start a calibration leg with the accepted zero and the speed of the leg, or end it.
  void (*cycle)(bool, double, double);
  bool (*regulating)();           ///< true while the speed regulator drives the wheels.
  bool (*heading_idle)();         ///< true while the machine of the heading is in IDLE.
  double (*heading_deg)();        ///< heading of the hold in progress, degrees.
  double (*steer)();              ///< steering correction applied now, a share of the speed.
  GyroZeroBlock (*zero_block)();  ///< latest accepted rest block.
  void (*zero_restart)();         ///< drop the block of the zero in progress and begin one.
};

/// Machine that runs one calibration cycle on a command (SPD-024 to SPD-027; CMP-004).
/**
 * Asked by the owner on 2026-12-10: a leg forward and a leg backward at one
 * speed, started by the host, which repeats it as it sees fit; the base
 * learns, and says how uncertain the result is; it can be stopped at once.
 * Design and model: BJ-FST-001, chapters 18 and 19; BJ-FAD-001, 3.4.7.
 *
 * - IDLE: waits for command 163 with `cmd` 1 and checks the start.
 * - PREPARE: a rest that ends on a steady block of the gyro (5 s); the zero of that rest is
 *   kept.
 * - OUT: the leg forward. Below 0.20 m/s the set-points are given once; the stop is
 *   commanded when the mean travel of the two sides reaches the length. At
 *   0.20 m/s and above the leg begins and ends with a ramp: the set-points are
 *   raised every step by the time, over 1 s, and lowered every step by the travel
 *   left to that same place (SPD-024).
 * - REST_OUT: a rest of the same kind, then the record of the leg (line 1021) with
 *   the travel at rest and the part of it made after the stop (roll-out).
 * - BACK: the leg backward. Its stop is commanded at the travel at rest of
 *   the leg forward less the roll-out of that leg, so that the rover comes
 *   to rest on the line it started from.
 * - REST_BACK: a rest of the same kind, the record of the leg, what the cycle found of the
 *   side balance (line 1025, SPD-030), the end of the cycle.
 * - ABORT: both set-points to zero, the reason in line 1020, then IDLE.
 *
 * A table learns in a cycle only at the end of the rest that follows a
 * completed leg held by one hold from its start to its end: a leg that is
 * cut, or in which the hold was lost, teaches nothing. A dry run (field
 * `dry` 1) runs the whole cycle and learns and stores nothing.
 *
 * This is the only addition that writes a set-point, and it does so through
 * one function: once at the start and once at the end of a leg below 0.20 m/s, at every
 * step of 20 ms in the two ramps of a faster one (SPD-024). Every
 * stop of SPD-025 is looked at before the time-out of the base is renewed,
 * in every state of a cycle: a motion command of another source (told by
 * foreign(), and seen also as a set-point that is not the one given, or as
 * the regulator taken away), the keepalive of 500 ms, the input, the hold
 * switched off, the time of a leg, a rover that does not advance, a rest
 * not reached. The machine works every 20 ms.
 */
class Calibrator : public StateMachine
{
public:
  /// \param[in] bindings functions of the base.
  /// \param[in] calibration calibration of the base, shared with the other machines.
  Calibrator(const CalibratorBindings & bindings, Calibration * calibration)
  : StateMachine("CALIB", 1, CALIBRATOR_TRANSITIONS, CALIBRATOR_TRANSITION_COUNT),
    bind_(bindings),
    cal_(calibration)
  {
  }

  /// A command 163 or 164 came. It is carried out and answered by the machine.
  /**
   * A stop is never replaced or lost: it is kept until it is carried out,
   * and a start that waits when it comes, or that comes before it is
   * carried out, is refused. While the machine does not work (start,
   * emergency, error) nothing is kept: a start is refused at once with
   * result 27, so that it is never carried out later.
   */
  /// \param[in] command 163 or 164.
  /// \param[in] cmd field `cmd` of command 163: 1 start, 0 stop. While a cycle runs every
  /// other value, a missing or a malformed field included, is a stop: a host that means to
  /// stop and writes the field wrong still stops.
  /// \param[in] point field `i`: point of the tables, 0 to 5.
  /// \param[in] length_mm field `mm`: length of a leg; -1 when not given; any other value
  /// below zero is a field outside its limits.
  /// \param[in] dry field `dry`: 1 for a cycle that learns and stores nothing.
  void request(int command, int32_t cmd, int32_t point, int32_t length_mm, int32_t dry = 0)
  {
    alive_ms_ = millis();  // every command 163 or 164 is the keepalive of the cycle
    const bool stop = command == 163 && (cmd == 0 || (cmd != 1 && running()));
    if (!working()) {
      const bool start = command == 163 && !stop;
      answerWith(command, !start, start ? static_cast<uint8_t>(CAL_EMERGENCY) : result_);
      return;
    }
    if (command == 164) {
      read_ = true;
    } else if (stop) {
      if (start_) {
        start_ = false;  // a start that was not yet carried out: the stop wins
        answerWith(163, false, CAL_STOPPED);
      }
      stop_ = true;
    } else if (stop_ || start_) {
      // A stop is being carried out, or a start already waits in this step: one answer each.
      answerWith(163, false, CAL_BUSY);
    } else {
      start_ = true;
      start_cmd_ = cmd;
      start_point_ = point;
      start_mm_ = length_mm;
      start_dry_ = dry;
    }
  }

  /// A command that is not of the cycle was read: a command of the reference that a cycle
  /// does not let through, one of those that have a hook line of their own, or a command of
  /// Blackjack that did not come from the loop. During a cycle it ends the cycle, whatever
  /// it asks; a start read in the same step of the machine is refused (SPD-024, SPD-025).
  /// Outside a cycle the mark lasts until the next step of the machine in IDLE.
  void foreign()
  {
    foreign_ = true;
  }

  /// Timestamp of radio admission: even at idle, odd during a cycle and its settling.
  uint32_t radioStamp() const
  {
    return radio_stamp_.load();
  }

  /// Keep an admitted direct command and a calibration start mutually exclusive.
  bool tryRadioCommand(uint32_t stamp)
  {
    if (radio_busy_.exchange(true)) {
      return false;
    }
    if ((stamp & 1u) != 0u || radioStamp() != stamp) {
      finishRadioCommand();
      return false;
    }
    return true;
  }

  void finishRadioCommand()
  {
    radio_busy_ = false;
  }

  /// Asked by the loop command handler before a command is carried out (SPD-025).
  /// While a cycle runs, a command of the reference that a cycle does not let through
  /// (cycleLets) is taken: it ends the cycle and is not carried out. After a cycle that was
  /// cut such a command is taken, and not carried out, while the end is being settled
  /// (settle()): the state ABORT and the roll-out are still the cycle for this purpose, so
  /// that a command that holds the loop is not carried out while the output of the leg is
  /// still on the motors or the wheels still turn.
  /// \param[in] command field T of the command.
  /// \return true when the command is not to be carried out.
  bool takes(int command)
  {
    if ((command >= 150 && command <= 166) || cycleLets(command)) {
      return false;  // ours, or let through
    }
    if (running() || active_) {
      foreign_ = true;  // active_: also in the one pass between an error and its release
      return true;
    }
    // A gate check does not settle the end. The loop does so on its own clock.
    return ending_;
  }

  /// The end of a cycle that was cut is settled, and the commands of the reference are
  /// carried out again, when the rover has been at rest with no output applied to either
  /// side, without a break, for CAL_END_QUIET_MS. The rest alone is not enough: it looks at
  /// the speed of the last window, which is still zero in the first window of a leg and
  /// with the wheels blocked, while the output of the leg is on the motors. After
  /// CAL_REST_LIMIT_MS the end is settled whatever the rover does: a rover that never reads
  /// as at rest must not lose the commands of the reference for ever. Called by the loop
  /// only, in every pass: by the step of the machine while it works, and by bjLoop() also
  /// while it does not. A time that is behind the one of a stamp counts as no time passed.
  /// \param[in] now time of the loop, ms.
  void settle(uint32_t now)
  {
    if (!ending_) {
      return;
    }
    if (!end_stamped_) {
      end_stamped_ = true;
      end_ms_ = now;
      quiet_ = false;
    }
    const bool still = bind_.resting() && bind_.applied(0) == 0 && bind_.applied(1) == 0;
    if (!still) {
      quiet_ = false;
    } else if (!quiet_) {
      quiet_ = true;
      quiet_ms_ = now;
    }
    if (
      (quiet_ && since(now, quiet_ms_) >= CAL_END_QUIET_MS) ||
      since(now, end_ms_) >= CAL_REST_LIMIT_MS) {
      ending_ = false;
      radio_stamp_++;
    }
  }

  /// \return true while commands of the reference are not carried out: a cycle runs, or one
  /// that was cut is not settled yet (field `tk` of line 1020).
  bool taking() const
  {
    return running() || active_ || ending_;
  }

  /// \return true while a cycle runs.
  bool running() const
  {
    return cycleState(state());
  }

  /// \return phase of the cycle for the display; RUN_NONE when no cycle runs.
  RunPhase runPhase() const
  {
    if (state() == S::OUT) {
      return RUN_OUT;
    }
    if (state() == S::BACK) {
      return RUN_BACK;
    }
    return running() ? RUN_REST : RUN_NONE;
  }

  /// \return speed of the cycle in progress or of the last one, m/s.
  double runSpeed() const
  {
    return ADAPT_SPEEDS[point_];
  }

protected:
  using S = CalibratorStates;

  void step(uint32_t now) override
  {
    settle(now);
    switch (state()) {
      case ST_INIT:
        forget();
        changeMachineState(ST_SETUP, true);
        break;
      case ST_SETUP:
        if (announce_) {
          // A cycle was cut by an emergency or an error: said now that the machine works again.
          announce_ = false;
          answer(0, true);
        }
        operational();
        changeMachineState(ST_IDLE, true);
        break;
      case ST_IDLE: {
        // The mark is read and cleared, in one operation, before the start is looked at: one
        // raised after this line (from another task) stays for the next step, where it ends
        // the cycle, and none is lost between the reading and the clearing.
        const bool marked = foreign_.exchange(false);
        if (stop_) {
          stop_ = false;
          answer(163, true);  // nothing runs: a stop is always taken
        }
        if (start_) {
          start_ = false;
          startCycle(now, marked);
        }
        if (read_) {
          read_ = false;
          answer(164, true);
        }
        break;
      }
      case S::PREPARE:
      case S::OUT:
      case S::REST_OUT:
      case S::BACK:
      case S::REST_BACK:
        if (stop_) {
          stop_ = false;
          start_ = false;
          answerWith(163, true, CAL_STOPPED);
          abort(CAL_STOPPED);
          break;
        }
        if (start_) {
          start_ = false;
          answerWith(163, false, CAL_BUSY);
        }
        if (read_) {
          read_ = false;
          answer(164, true);
        }
        if (foreign_) {
          abort(CAL_FOREIGN);  // at once, as a stop by command, not at the next step of 20 ms
          break;
        }
        if (state() != S::OUT && state() != S::BACK) {
          observeRest(now);
          if (!rested_ && inStateFor(now) >= CAL_REST_LIMIT_MS) {
            abort(CAL_NO_REST);
            break;
          }
        }
        if (clock_.due(now)) {
          work(now);
        }
        break;
      case S::ABORT:
        changeMachineState(ST_IDLE, true);
        answer(0, true);
        break;
      default:
        fail("state with no handler", REASON_NO_HANDLER);
        break;
    }
  }

  void onEnterState(uint32_t state) override
  {
    if (state == S::OUT || state == S::BACK) {
      // A leg begins: the set-points are given here and nowhere else.
      direction_ = state == S::OUT ? 0 : 1;
      const double speed = direction_ == 0 ? ADAPT_SPEEDS[point_] : -ADAPT_SPEEDS[point_];
      leg_started_ms_ = millis();
      for (uint8_t side = 0; side < 2; side++) {
        start_travel_[side] = bind_.travel(side);
        start_count_[side] = bind_.count(side);
      }
      leg_travel_m_ = 0.0;
      hold_begin_m_ = -1.0;
      limit_from_m_ = -1.0;
      ramping_ = false;
      before_ = cal_->active().trim[direction_].value(speed);
      hold_serial_ = bind_.hold_result().serial;
      sums_.begin();
      bind_.cycle(true, zero_before_, speed);
      // A leg at 0.20 m/s or more begins with a ramp (SPD-024): its first set-point is the
      // least speed of a hold; a slower leg is given its speed at once.
      rising_ = rampDistance(ADAPT_SPEEDS[point_]) > 0.0;
      const double first_size = riseSetpoint(ADAPT_SPEEDS[point_], 0);
      const double first = direction_ == 0 ? first_size : -first_size;
      give(first);
      // The base must hold what was given (it keeps set-points in single precision): a base
      // that scales its set-points (speed rate) would teach the wrong point (SPD-025).
      not_taken_ = fabs(given_[0] - first) > CAL_SPEED_TOLERANCE ||
                   fabs(given_[1] - first) > CAL_SPEED_TOLERANCE;
    } else if (state == S::REST_OUT || state == S::REST_BACK) {
      // The travel of a leg was reached: set-points to zero, once. What the rover still
      // travels until it rests is its roll-out.
      leg_ms_ = static_cast<uint32_t>(millis() - leg_started_ms_);
      stop_travel_m_ = leg_travel_m_;
      give(0.0);
      resting_since_ms_ = 0;
      rested_ = false;
    } else if (state == S::PREPARE) {
      bind_.zero_restart();  // the block of this rest begins with it
      resting_since_ms_ = 0;
      rested_ = false;
      not_taken_ = false;
      given_[0] = bind_.setpoint(0);
      given_[1] = bind_.setpoint(1);
    } else if (state == S::ABORT) {
      stopWheels();
    }
  }

  /// Emergency or error of the machine: the wheels are stopped at once if a cycle runs. What
  /// waited is dropped when the machine starts again (INIT), and nothing is kept meanwhile.
  void release() override
  {
    if (active_) {
      stopWheels();
      result_ = CAL_EMERGENCY;
      announce_ = true;
    }
  }

private:
  /// \return time from a stamp to now, ms, across the wrap of the counter; 0 when now is
  /// behind the stamp (more than half the range away).
  static uint32_t since(uint32_t now, uint32_t stamp)
  {
    const uint32_t passed = now - stamp;
    return passed > 0x7FFFFFFFu ? 0u : passed;
  }

  static bool cycleState(uint32_t state)
  {
    return state == S::PREPARE || state == S::OUT || state == S::REST_OUT || state == S::BACK ||
           state == S::REST_BACK;
  }

  /// \return true while the machine takes commands: IDLE, a cycle, or its end.
  bool working() const
  {
    return state() == ST_IDLE || state() == S::ABORT || cycleState(state());
  }

  /// Nothing that waited is carried out later.
  void forget()
  {
    start_ = false;
    stop_ = false;
    read_ = false;
    foreign_ = false;
  }

  /// End a cycle that is cut: set-points to zero. The leg in progress teaches nothing: a
  /// table learns in a cycle only in sendLeg(), which a cut leg never reaches.
  void stopWheels()
  {
    bind_.cycle(false, 0.0, 0.0);
    give(0.0);
    // Publish the end before clearing active. The radio stamp stays locked until settle().
    end_stamped_ = false;
    ending_ = true;  // until the end is settled: settle()
    active_ = false;
  }

  /// Give both sides one set-point, and keep what the base then says they are (SPD-025).
  /// \param[in] speed set-point of both sides, m/s.
  void give(double speed)
  {
    bind_.drive(speed, speed);
    given_[0] = bind_.setpoint(0);
    given_[1] = bind_.setpoint(1);
  }

  /// Give both sides one set-point of a ramp of a leg. As for the first set-point of the leg,
  /// the base must hold what was given: when it does not, the cycle ends with the result of
  /// a set-point not taken (SPD-025).
  /// \param[in] speed set-point of both sides, m/s.
  void giveInRamp(double speed)
  {
    give(speed);
    if (
      fabs(given_[0] - speed) > CAL_SPEED_TOLERANCE ||
      fabs(given_[1] - speed) > CAL_SPEED_TOLERANCE) {
      not_taken_ = true;
    }
  }

  /// A start in IDLE is checked (SPD-024) and answered.
  /// \param[in] now time, ms.
  /// \param[in] marked true when a command not of the cycle was read since the last step.
  void startCycle(uint32_t now, bool marked)
  {
    const int32_t length = start_mm_ == -1 ? CAL_LEG_DEFAULT_MM : start_mm_;
    uint8_t refusal = CAL_NONE;
    if (
      start_cmd_ != 1 || start_point_ < 0 || start_point_ >= ADAPT_POINTS ||
      length < CAL_LEG_MIN_MM || length > CAL_LEG_MAX_MM || start_dry_ < 0 || start_dry_ > 1) {
      refusal = CAL_BAD_FIELD;
    } else if (marked) {
      refusal = CAL_FOREIGN;  // a command not of the cycle in this same step
    } else if (ending_) {
      refusal = CAL_NOT_AT_REST;
    }
    if (refusal != CAL_NONE) {
      answerWith(163, false, refusal);
      return;
    }
    if (!tryRadioCommand(radioStamp())) {
      answerWith(163, false, CAL_FOREIGN);
      return;
    }
    if (!bind_.resting()) {
      refusal = CAL_NOT_AT_REST;
    } else if (bind_.input() != INPUT_MAPPED || !bind_.regulating()) {
      refusal = CAL_INPUT;
    } else if (!bind_.hold_on() || !bind_.zero_valid()) {
      refusal = CAL_NO_HOLD;
    } else if (!bind_.heading_idle()) {
      refusal = CAL_NOT_READY;
    }
    if (foreign_) {
      refusal = CAL_FOREIGN;
    }
    if (refusal == CAL_NONE) {
      radio_stamp_++;
      if (foreign_) {
        radio_stamp_++;
        refusal = CAL_FOREIGN;
      }
    }
    finishRadioCommand();
    if (refusal != CAL_NONE) {
      answerWith(163, false, refusal);
      return;
    }
    point_ = static_cast<uint8_t>(start_point_);
    length_m_ = static_cast<double>(length) * 1e-3;
    dry_ = start_dry_ == 1;
    terrain_ = cal_->terrain();
    direction_ = 0;
    leg_travel_m_ = 0.0;
    result_ = CAL_RUNNING;
    active_ = true;
    turn_valid_[0] = turn_valid_[1] = false;
    turn_gates_[0] = turn_gates_[1] = 0;
    alive_ms_ = now;
    changeMachineState(S::PREPARE, true);
    observeRest(now);
    answer(163, true);
  }

  /// End the cycle before its time, with its reason.
  void abort(uint8_t reason)
  {
    result_ = reason;
    changeMachineState(S::ABORT, true);
  }

  /// \param[in] side 0 left, 1 right.
  /// \return travel of a side in the leg now, in the direction of the leg, m.
  double sideTravel(uint8_t side) const
  {
    return (direction_ == 0 ? 1.0 : -1.0) * (bind_.travel(side) - start_travel_[side]);
  }

  /// \return travel of the leg now: the mean of the two sides, in the direction of the leg, m.
  double legTravel() const
  {
    return 0.5 * (sideTravel(0) + sideTravel(1));
  }

  /// Every stop of SPD-025, in every state of a cycle.
  /// \return reason to end the cycle now, or CAL_NONE.
  uint8_t stopReason(uint32_t now) const
  {
    if (
      foreign_ || !bind_.regulating() || bind_.setpoint(0) != given_[0] ||
      bind_.setpoint(1) != given_[1]) {
      return CAL_FOREIGN;
    }
    if (static_cast<uint32_t>(now - alive_ms_) >= CAL_KEEPALIVE_MS) {
      return CAL_KEEPALIVE;
    }
    if (bind_.input() != INPUT_MAPPED) {
      return CAL_INPUT_CHANGED;
    }
    if (!bind_.hold_on()) {
      return CAL_HOLD_LOST;
    }
    if (state() == S::OUT || state() == S::BACK) {
      if (!bind_.zero_valid()) {
        return CAL_HOLD_LOST;
      }
      const double speed = ADAPT_SPEEDS[point_];
      const uint32_t lasted = static_cast<uint32_t>(now - leg_started_ms_);
      if (not_taken_) {
        return CAL_SPEED;
      }
      if (lasted > legTimeLimitMs(length_m_, speed)) {
        return CAL_LEG_TIME;
      }
      if (legStalled(sideTravel(0), speed, lasted) || legStalled(sideTravel(1), speed, lasted)) {
        return CAL_STALL;  // each side by itself: one blocked side turns the rover on it
      }
      if (speed >= HOLD_SPEED_MIN) {
        if (lasted >= CAL_HOLD_WAIT_MS && !bind_.holding()) {
          return CAL_HOLD_LOST;
        }
        if (bind_.holding() && fabs(bind_.heading_deg()) > CAL_HEADING_MAX_DEG) {
          return CAL_HEADING;  // the rover has left its line: the hold cannot bring it back
        }
        if (limit_from_m_ >= 0.0 && legTravel() - limit_from_m_ > CAL_LIMIT_M) {
          return CAL_LIMIT;
        }
      }
    }
    return CAL_NONE;
  }

  /// One step of 20 ms of a cycle: the stops first, then the time-out, then the work.
  void work(uint32_t now)
  {
    const uint8_t reason = stopReason(now);
    if (reason != CAL_NONE) {
      abort(reason);
      return;
    }
    bind_.renew();  // no stop and the keepalive met: the time-out of the base is renewed
    if (state() == S::OUT || state() == S::BACK) {
      leg();
    } else {
      rest(now);
    }
  }

  /// A step of a leg: its sums, and the stop at its travel.
  void leg()
  {
    leg_travel_m_ = legTravel();
    if (hold_begin_m_ < 0.0 && bind_.holding()) {
      hold_begin_m_ = leg_travel_m_;  // where the hold of this leg began, on the same travel
    }
    // Where the steering correction reached its limit, if it is there now.
    if (bind_.holding() && fabs(bind_.steer()) >= STEER_MAX) {
      if (limit_from_m_ < 0.0) {
        limit_from_m_ = leg_travel_m_;
      }
    } else {
      limit_from_m_ = -1.0;
    }
    // The means of the record are of the part of the leg at its speed: the steps of its
    // two ramps are not in them (SPD-026).
    if (!rising_ && !ramping_) {
      sums_.add(
        leg_travel_m_, bind_.speed(0), bind_.speed(1), static_cast<double>(bind_.applied(0)),
        static_cast<double>(bind_.applied(1)), static_cast<double>(bind_.supply_mv()));
    }
    // Backward the stop is commanded at the travel at which the leg forward was stopped (its
    // travel at rest less its roll-out): the rover then rests where it started, if it rolls
    // out backward as it did forward.
    // Forward the length is counted from where the hold came in force, when that is within
    // the first 0.05 m: the hold then covers the whole length (SPD-024, SPD-026).
    const double late =
      (hold_begin_m_ > 0.0 && hold_begin_m_ <= CAL_HOLD_LATE_M) ? hold_begin_m_ : 0.0;
    const double target = direction_ == 0 ? length_m_ + late : out_stop_m_;
    const double speed = ADAPT_SPEEDS[point_];
    if (rising_) {
      // The ramp at the start of a leg at 0.20 m/s or more (SPD-024; FW-D-077): the two
      // set-points are given again, at the speed times the time since the leg began over the
      // time of the ramp, until that time has passed. With the least length of a leg the
      // place of the ramp at the end is not reached before.
      const uint32_t since = static_cast<uint32_t>(millis() - leg_started_ms_);
      const double value = riseSetpoint(speed, since);
      giveInRamp(direction_ == 0 ? value : -value);
      rising_ = since < CAL_RAMP_MS;
    } else if (ramping_) {
      // The ramp at the end of a leg at 0.20 m/s or more (SPD-024; FW-D-078): the two
      // set-points are given again by the travel left to the place of the stop, down to the
      // least speed of a hold; at that place the rest gives zero, as for any leg.
      const double value = brakeSetpoint(speed, target - leg_travel_m_);
      if (value <= 0.0) {
        changeMachineState(direction_ == 0 ? S::REST_OUT : S::REST_BACK, true);
      } else {
        giveInRamp(direction_ == 0 ? value : -value);
      }
    } else if (rampDistance(speed) > 0.0 && leg_travel_m_ >= target - rampDistance(speed)) {
      // The ramp begins in this step, half the speed times its time before the place of the
      // stop.
      ramping_ = true;
      const double value = brakeSetpoint(speed, target - leg_travel_m_);
      giveInRamp(direction_ == 0 ? value : -value);
    } else if (leg_travel_m_ >= target) {
      changeMachineState(direction_ == 0 ? S::REST_OUT : S::REST_BACK, true);
    }
  }

  /// Keep the start of continuous rest with loop-pass resolution.
  void observeRest(uint32_t now)
  {
    if (!bind_.resting()) {
      rested_ = false;
    } else if (!rested_) {
      rested_ = true;
      resting_since_ms_ = now;
      blocks_at_rest_ = bind_.zero_block().number;
    }
  }

  /// Accept the first whole steady gyro block completed in this rest (SPD-024).
  void rest(uint32_t now)
  {
    if (!rested_) {
      return;
    }
    const GyroZeroBlock block = bind_.zero_block();
    if (foreign_) {
      abort(CAL_FOREIGN);
      return;
    }
    const bool timely =
      static_cast<uint32_t>(block.completed_ms - resting_since_ms_) <= CAL_ZERO_LIMIT_MS;
    if (block.number == blocks_at_rest_ || !block.valid || !timely || !bind_.zero_valid()) {
      if (static_cast<uint32_t>(now - resting_since_ms_) >= CAL_ZERO_LIMIT_MS) {
        abort(CAL_NO_HOLD);
      }
      return;
    }
    if (state() == S::PREPARE) {
      zero_before_ = block.mean;
      changeMachineState(S::OUT, true);
    } else if (state() == S::REST_OUT) {
      sendLeg(block.mean);
      out_stop_m_ = stop_travel_m_;
      zero_before_ = block.mean;  // the zero of this rest, for the leg backward
      changeMachineState(S::BACK, true);
    } else {
      sendLeg(block.mean);
      sendBalance();
      bind_.cycle(false, 0.0, 0.0);
      active_ = false;
      result_ = CAL_DONE;
      cycles_++;
      changeMachineState(ST_IDLE, true);
      radio_stamp_++;
      answer(0, true);
    }
  }

  /// Send the record of the leg that ended (line 1021) and store its uncertainty (SPD-026).
  void sendLeg(double zero_after)
  {
    leg_travel_m_ = legTravel();  // at rest: the roll-out is in it
    const HoldResult hold = bind_.hold_result();
    // One hold, from the start of the leg to its end: a leg in which the hold was lost and
    // taken again is not the leg of the model, and teaches nothing. The travel of the hold
    // is taken on the travel of the leg itself, from where the hold was first seen in force
    // to where the set-points went to zero (the hold ends there: the roll-out is not part
    // of it). It must be 0.9 of the travel of the leg to that same place and long enough
    // for the bound of the uncertainty, so that a leg that teaches always has an uncertainty.
    const double hold_m = hold_begin_m_ < 0.0 ? 0.0 : stop_travel_m_ - hold_begin_m_;
    const bool one_hold = hold.serial == hold_serial_ + 1 && hold.direction == direction_ &&
                          hold_m >= CAL_HOLD_SHARE * stop_travel_m_ && hold_m >= UNCERTAINTY_MIN_M;
    LegRecord record = {};
    record.terrain = terrain_;
    record.point = point_;
    record.direction = direction_;
    for (uint8_t side = 0; side < 2; side++) {
      const int64_t moved = bind_.count(side) - start_count_[side];
      record.counts[side] = moved < 0 ? -moved : moved;
      record.speed[side] = sums_.speed(side);
      record.output[side] = sums_.output(side);
    }
    record.travel_m = leg_travel_m_;
    record.rollout_m = leg_travel_m_ - stop_travel_m_;
    record.duration_ms = leg_ms_;
    record.supply_mv = sums_.supplyMv();
    record.zero_shift = zero_after - zero_before_;
    record.quality = QUALITY_NONE;
    // What the hold of this leg saw of the turn of the rover, for the side balance (SPD-030):
    // the heading of the gyro alone is taken with the mean of the zero of the two rests, so
    // that a zero that moved steadily across the leg costs nothing.
    turn_valid_[direction_] = one_hold && ADAPT_SPEEDS[point_] >= HOLD_SPEED_MIN;
    if (turn_valid_[direction_]) {
      const double gyro_deg =
        hold.gyro_deg - 0.5 * record.zero_shift / GYRO_COUNTS_PER_DPS * hold.seconds;
      turn_[direction_] =
        LegTurn{gyro_deg / DEG_PER_RAD, hold.travel_m[0], hold.travel_m[1], hold.seconds};
      turn_gates_[direction_] = hold.gates;
      record.heading_deg = hold.heading_deg;
      record.gyro_deg = hold.gyro_deg;
      record.bias_dps = hold.bias_dps;
      record.gates = hold.gates;
      record.fused = hold.dropped ? 2 : (hold.fused ? 1 : 0);
    }
    if (ADAPT_SPEEDS[point_] < HOLD_SPEED_MIN) {
      record.learned = LEG_NO_HOLD;  // below 0.04 m/s there is no hold
    } else if (!one_hold) {
      record.learned = LEG_NOTHING;
    } else {
      record.integral = hold.integral;
      record.change = hold.integral - before_;
      record.rms_deg = hold.rms_deg;
      record.shift_m = hold.shift_m;
      // A hold in which the encoders were dropped steered for a time on a heading that was
      // then judged wrong: its integral term teaches nothing.
      const bool taught = hold.taught && !hold.dropped;
      record.learned = dry_ ? LEG_DRY_RUN : (taught ? LEG_LEARNED : LEG_NOTHING);
      if (taught && !dry_) {
        // The rule of the cycle (SPD-019): the point takes the integral term of the leg.
        TerrainProfile & profile = cal_->profile(terrain_);
        profile.trim[direction_].learn(ADAPT_SPEEDS[point_], hold.integral, true);
        record.quality =
          uncertainty(record.change, record.zero_shift, ADAPT_SPEEDS[point_], hold_m);
        profile.quality[direction_][point_] = record.quality;
        cal_->touch();
      }
    }
    char text[400];
    if (formatLegLine(text, sizeof(text), record) > 0) {
      Serial.println(text);
    }
  }

  /// A cycle was completed: find the side balance of each direction from its leg, take it
  /// into the stored one and send line 1025 (SPD-030). A leg counts when it was covered by
  /// one hold. What refuses a leg before it is looked at, and in which order, is in
  /// bj::legRefused; what a far leg does is in bj::learnLegBalance. The leg held back for a
  /// direction is remembered here, for the terrain of the cycle that found it.
  void sendBalance()
  {
    TerrainProfile & profile = cal_->profile(terrain_);
    // A far leg is remembered for its terrain and for the stored balance it was far from:
    // after a command that took the balances away or wrote them it is forgotten, also when
    // the command put the same values back (SPD-030).
    if (far_terrain_ != terrain_ || far_commands_ != cal_->balanceCommands()) {
      far_[0].held = far_[1].held = false;
      far_terrain_ = terrain_;
      far_commands_ = cal_->balanceCommands();
    }
    BalanceResult result[DIRECTIONS] = {BALANCE_NOTHING, BALANCE_NOTHING};
    double found[DIRECTIONS] = {0.0, 0.0};
    bool stored = false;
    for (uint8_t direction = 0; direction < DIRECTIONS; direction++) {
      if (!turn_valid_[direction] || !legBalance(turn_[direction], &found[direction])) {
        continue;
      }
      if (!legRefused(
            turn_gates_[direction], found[direction], dry_, ADAPT_SPEEDS[point_],
            &result[direction])) {
        result[direction] =
          learnLegBalance(&profile, direction, found[direction], &far_[direction]);
        stored = stored || balanceStored(result[direction]);
      }
    }
    if (stored) {
      cal_->touch();
    }
    char text[224];
    if (
      formatBalanceLine(
        text, sizeof(text), terrain_, point_, result[0], found[0], result[1], found[1], profile) >
      0) {
      Serial.println(text);
    }
  }

  /// Send line 1020 with the result in force.
  void answer(int command, bool accepted)
  {
    answerWith(command, accepted, result_);
  }

  /// Send line 1020 with a result.
  void answerWith(int command, bool accepted, uint8_t result)
  {
    char text[128];
    if (
      formatCalLine(
        text, sizeof(text), command, accepted, state(), terrain_, point_, direction_, result,
        cycles_, static_cast<int32_t>(lround(leg_travel_m_ * 1000.0)), taking()) > 0) {
      Serial.println(text);
    }
  }

  CalibratorBindings bind_;
  Calibration * cal_;
  PeriodClock clock_{CAL_STEP_MS};
  LegSums sums_;
  LegTurn turn_[2] = {};
  bool turn_valid_[2] = {false, false};
  uint32_t turn_gates_[2] = {0, 0};
  BalanceFar far_[2] = {};
  uint32_t far_commands_ = 0;
  uint8_t far_terrain_ = 0;
  bool ramping_ = false;
  bool rising_ = false;
  double start_travel_[2] = {0.0, 0.0};
  int64_t start_count_[2] = {0, 0};
  double length_m_ = 0.0;
  double out_stop_m_ = 0.0;
  double hold_begin_m_ = -1.0;
  double limit_from_m_ = -1.0;
  double leg_travel_m_ = 0.0;
  double stop_travel_m_ = 0.0;
  double given_[2] = {0.0, 0.0};
  double before_ = 0.0;
  double zero_before_ = 0.0;
  uint32_t alive_ms_ = 0;
  uint32_t leg_started_ms_ = 0;
  uint32_t leg_ms_ = 0;
  uint32_t resting_since_ms_ = 0;
  uint32_t blocks_at_rest_ = 0;
  uint32_t hold_serial_ = 0;
  uint32_t cycles_ = 0;
  int32_t start_cmd_ = 0;
  int32_t start_point_ = 0;
  int32_t start_mm_ = 0;
  int32_t start_dry_ = 0;
  uint8_t point_ = 0;
  uint8_t terrain_ = 0;
  uint8_t direction_ = 0;
  uint8_t result_ = CAL_NONE;
  bool start_ = false;
  bool stop_ = false;
  bool read_ = false;
  // Written by the loop and read, the first also raised, by the task of the radio.
  std::atomic<uint32_t> radio_stamp_{0};
  std::atomic<bool> radio_busy_{false};
  std::atomic<bool> foreign_{false};
  std::atomic<bool> ending_{false};
  bool end_stamped_ = false;
  bool quiet_ = false;
  uint32_t end_ms_ = 0;
  uint32_t quiet_ms_ = 0;
  bool not_taken_ = false;
  bool dry_ = false;
  bool rested_ = false;
  std::atomic<bool> active_{false};  // read by the task of the radio too
  bool announce_ = false;
};

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_CALIBRATOR_HPP_
