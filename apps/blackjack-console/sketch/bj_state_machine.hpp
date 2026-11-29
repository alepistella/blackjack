// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Base class of every Blackjack state machine on the microcontroller.

#ifndef BLACKJACK_CONSOLE__BJ_STATE_MACHINE_HPP_
#define BLACKJACK_CONSOLE__BJ_STATE_MACHINE_HPP_

#include <Arduino.h>

#include "bj_states.hpp"

namespace bj
{

/// How a machine recovers from an error. The approach is one, the numbers vary.
struct ErrorPolicy
{
  /// Attempts to restart from INIT before FAILURE.
  uint8_t max_retries;
  /// Wait in ERROR before each attempt, in milliseconds.
  uint32_t retry_interval_ms;
  /// Time in FAILURE before INIT, in milliseconds. 0: the machine stays in FAILURE.
  uint32_t failure_restart_ms;
};

/// Raise or release the emergency of the sketch (R21).
/// \param[in] active true while the emergency is in force.
void setEmergency(bool active);

/// \return true while the emergency is in force.
bool emergencyActive();

/// Base class of the state machines of the sketch.
/**
 * Same rules, same state numbers and same error handling as the Python base
 * class `blackjack_base/core/bj_state_machine.py` (ARCHITECTURE.md, R1 to R22):
 *
 * - loop() is the ticker: it calls loopManager() of every machine at every pass;
 * - a state does one bounded piece of work and returns, it never waits;
 * - the state changes in changeMachineState() only, and only along the
 *   transitions that the machine declares;
 * - the emergency comes before the state: while it is in force a machine
 *   that stops on emergency does its emergency action;
 * - an error counts, releases the resources, waits and restarts from INIT;
 *   after the retries of its policy the machine goes to FAILURE.
 */
class StateMachine
{
public:
  /// \param[in] name name of the machine in the log, a string literal.
  /// \param[in] period_ms period at which step() is called, in milliseconds.
  /// \param[in] transitions transitions that the machine may make, from bj_states.hpp.
  /// \param[in] transition_count number of entries of transitions.
  StateMachine(
    const char * name, uint32_t period_ms, const Transition * transitions,
    uint8_t transition_count);

  virtual ~StateMachine() = default;

  /// Run the machine once, when it is due.
  /**
   * Called at every pass of loop(). The emergency is looked at first, then
   * the error states, then the state of the machine.
   *
   * \param[in] now value of millis() for this pass.
   */
  void loopManager(uint32_t now);

  /// \return name of the machine.
  const char * name() const;

  /// \return current state number.
  uint32_t state() const;

  /// \return reason given with the last state change, one of REASON_...
  uint16_t stateReasonId() const;

  /// \return errors counted since the machine was last operational.
  uint8_t errorCount() const;

  /// \return value of millis() at which the current state was entered (R19).
  uint32_t enteredStateIn() const;

protected:
  /// Do the work of the current state: one bounded piece, then return.
  /// \param[in] now value of millis() for this pass.
  virtual void step(uint32_t now) = 0;

  /// Free the resources at once. Called on entry to ERROR.
  virtual void release();

  /// Change the state of the machine. No other code may do it (R18, R20, R22).
  /**
   * Three things, in this order: onExitState(current state), the new state
   * is stored, onEnterState(new state). A change that is not among the
   * transitions of the machine is not made: the machine goes to ERROR with
   * REASON_ILLEGAL_TRANSITION.
   *
   * \param[in] new_state state to go to.
   * \param[in] do_actions when false, the exit and enter actions are skipped.
   * \param[in] reason text for the log, or nullptr for no log line.
   * \param[in] reason_id one of REASON_..., kept for stateReasonId().
   */
  void changeMachineState(
    uint32_t new_state, bool do_actions, const char * reason = nullptr,
    uint16_t reason_id = REASON_NONE);

  /// Go to a state that serves several states, remembering where to return.
  /// \param[in] new_state state to go to; it leaves with returnMachineState().
  /// \param[in] do_actions when false, the exit and enter actions are skipped.
  void callMachineState(uint32_t new_state, bool do_actions);

  /// Go back to the state that made the last callMachineState().
  /// \param[in] do_actions when false, the exit and enter actions are skipped.
  void returnMachineState(bool do_actions);

  /// Action on leaving a state. It must return at once. Default: none.
  /// \param[in] state state being left.
  virtual void onExitState(uint32_t state);

  /// Action on entering a state. It must return at once. Default: none.
  /// \param[in] state state being entered.
  virtual void onEnterState(uint32_t state);

  /// \return false for a machine that others need during an emergency.
  virtual bool stopsOnEmergency() const;

  /// Work of the EMERGENCY state.
  /**
   * Default emergency action: the resources are freed once; when the
   * emergency is released the machine restarts from INIT.
   *
   * \param[in] now value of millis() for this pass.
   */
  virtual void emergencyState(uint32_t now);

  /// Recovery policy for an error.
  /// \param[in] reason_id reason of the error.
  /// \return the policy; the default one unless the machine provides its own.
  virtual ErrorPolicy errorPolicy(uint16_t reason_id) const;

  /// Count an error and go to ERROR.
  /// \param[in] reason text for the log.
  /// \param[in] reason_id one of the error reasons.
  void fail(const char * reason, uint16_t reason_id = REASON_ERROR_UNSPECIFIED);

  /// Clear the error count. Call when IDLE is reached after INIT and SETUP.
  void operational();

  /// Handle a state that is declared and not yet implemented: back to IDLE.
  void notYetImplemented();

  /// \param[in] now value of millis() for this pass.
  /// \return milliseconds spent in the current state.
  uint32_t inStateFor(uint32_t now) const;

private:
  /// \return true when the machine may go from one state to another.
  bool transitionAllowed(uint32_t from, uint32_t to) const;

  /// Work of the ERROR state: release, then retry from INIT or stop in FAILURE.
  void errorState(uint32_t now);

  /// Work of the FAILURE state: restart from INIT when the policy has a restart time.
  void failureState(uint32_t now);

  const char * name_;
  uint32_t period_ms_;
  const Transition * transitions_;
  uint8_t transition_count_;
  uint32_t state_ = ST_INIT;
  uint32_t return_state_ = ST_IDLE;
  /// Rule R19: value of millis() at which the current state was entered.
  /// Set by changeMachineState() and by nothing else.
  uint32_t entered_state_in_ = 0;
  uint32_t last_call_ms_ = 0;
  uint32_t now_ms_ = 0;
  uint32_t error_time_ms_ = 0;
  uint16_t state_reason_id_ = REASON_NONE;
  uint16_t error_reason_id_ = REASON_NONE;
  uint8_t error_count_ = 0;
  bool error_handled_ = false;
  bool emergency_released_resources_ = false;
};

}  // namespace bj

#endif  // BLACKJACK_CONSOLE__BJ_STATE_MACHINE_HPP_
