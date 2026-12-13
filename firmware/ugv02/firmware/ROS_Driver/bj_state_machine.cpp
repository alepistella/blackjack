// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

#include "bj_state_machine.hpp"

#include "bj_sketch_log.hpp"

namespace bj
{

namespace
{
/// The emergency flag of the sketch. Written by BridgeLink, read by every machine.
volatile bool g_emergency_active = false;
}  // namespace

void setEmergency(bool active)
{
  g_emergency_active = active;
}

bool emergencyActive()
{
  return g_emergency_active;
}

StateMachine::StateMachine(
  const char * name, uint32_t period_ms, const Transition * transitions, uint8_t transition_count)
: name_(name), period_ms_(period_ms), transitions_(transitions), transition_count_(transition_count)
{
}

void StateMachine::loopManager(uint32_t now)
{
  if (static_cast<uint32_t>(now - last_call_ms_) < period_ms_) {
    return;
  }
  last_call_ms_ = now;
  now_ms_ = now;
  // The emergency comes before the state of the machine (R21).
  if (emergencyActive() && stopsOnEmergency() && state_ != ST_EMERGENCY) {
    changeMachineState(ST_EMERGENCY, true, "emergency in force", REASON_EMERGENCY);
  }
  switch (state_) {
    case ST_EMERGENCY:
      emergencyState(now);
      break;
    case ST_ERROR:
      errorState(now);
      break;
    case ST_FAILURE:
      failureState(now);
      break;
    default:
      step(now);
      break;
  }
}

const char * StateMachine::name() const
{
  return name_;
}

uint32_t StateMachine::state() const
{
  return state_;
}

uint16_t StateMachine::stateReasonId() const
{
  return state_reason_id_;
}

uint8_t StateMachine::errorCount() const
{
  return error_count_;
}

uint32_t StateMachine::enteredStateIn() const
{
  return entered_state_in_;
}

void StateMachine::release()
{
}

bool StateMachine::transitionAllowed(uint32_t from, uint32_t to) const
{
  // Transitions that belong to every machine.
  if (to == ST_ERROR || to == ST_EMERGENCY) {
    return true;
  }
  if (from == ST_INIT) {
    return to == ST_SETUP;
  }
  if (from == ST_ERROR) {
    return to == ST_INIT || to == ST_FAILURE;
  }
  if (from == ST_FAILURE || from == ST_EMERGENCY) {
    return to == ST_INIT;
  }
  // Transitions of this machine.
  for (uint8_t i = 0; i < transition_count_; i++) {
    if (transitions_[i].from == from && transitions_[i].to == to) {
      return true;
    }
  }
  return false;
}

void StateMachine::changeMachineState(
  uint32_t new_state, bool do_actions, const char * reason, uint16_t reason_id)
{
  if (!transitionAllowed(state_, new_state)) {
    fail("transition not in the transition table", REASON_ILLEGAL_TRANSITION);
    return;
  }
  if (do_actions) {
    onExitState(state_);
  }
  state_ = new_state;
  state_reason_id_ = reason_id;
  entered_state_in_ = now_ms_;
  if (reason != nullptr) {
    logNote(name_, new_state, reason);
  }
  if (do_actions) {
    onEnterState(new_state);
  }
}

void StateMachine::callMachineState(uint32_t new_state, bool do_actions)
{
  return_state_ = state_;
  changeMachineState(new_state, do_actions);
}

void StateMachine::returnMachineState(bool do_actions)
{
  changeMachineState(return_state_, do_actions);
}

void StateMachine::onExitState(uint32_t state)
{
  (void)state;
}

void StateMachine::onEnterState(uint32_t state)
{
  (void)state;
}

bool StateMachine::stopsOnEmergency() const
{
  return true;
}

void StateMachine::emergencyState(uint32_t now)
{
  (void)now;
  if (emergencyActive()) {
    if (!emergency_released_resources_) {
      emergency_released_resources_ = true;
      release();
    }
    return;
  }
  emergency_released_resources_ = false;
  changeMachineState(ST_INIT, true, "emergency released", REASON_EMERGENCY_RELEASED);
}

ErrorPolicy StateMachine::errorPolicy(uint16_t reason_id) const
{
  if (reason_id == REASON_ILLEGAL_TRANSITION) {
    return ErrorPolicy{0, 0, 0};  // a defect of the code: no retry
  }
  return ErrorPolicy{MAX_RETRIES, RETRY_INTERVAL_MS, 0};
}

void StateMachine::fail(const char * reason, uint16_t reason_id)
{
  error_count_++;  // every pass through fail() counts
  error_reason_id_ = reason_id;
  error_handled_ = false;
  changeMachineState(ST_ERROR, true, reason, reason_id);
}

void StateMachine::operational()
{
  error_count_ = 0;
}

void StateMachine::notYetImplemented()
{
  changeMachineState(ST_IDLE, true, "NOT YET IMPLEMENTED");
}

uint32_t StateMachine::inStateFor(uint32_t now) const
{
  return now - entered_state_in_;
}

void StateMachine::errorState(uint32_t now)
{
  const ErrorPolicy policy = errorPolicy(error_reason_id_);
  if (!error_handled_) {
    error_handled_ = true;
    error_time_ms_ = now;
    release();
    if (error_count_ > policy.max_retries) {
      changeMachineState(ST_FAILURE, true, "retries exhausted", REASON_RETRIES_EXHAUSTED);
    }
    return;
  }
  if (static_cast<uint32_t>(now - error_time_ms_) >= policy.retry_interval_ms) {
    changeMachineState(ST_INIT, true, "retry", REASON_RETRY);
  }
}

void StateMachine::failureState(uint32_t now)
{
  const uint32_t restart_ms = errorPolicy(error_reason_id_).failure_restart_ms;
  // Nothing waits here: each pass compares the time spent in the state.
  if (restart_ms != 0 && inStateFor(now) >= restart_ms) {
    error_count_ = 0;
    changeMachineState(ST_INIT, true, "restart after FAILURE", REASON_RESTART_AFTER_FAILURE);
  }
}

}  // namespace bj
