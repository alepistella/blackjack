// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Machine of the diagnostics: recording of the events of the capture, with a keepalive.

#ifndef BLACKJACK_BASE_FW__BJ_DIAGNOSTICS_HPP_
#define BLACKJACK_BASE_FW__BJ_DIAGNOSTICS_HPP_

#include <Arduino.h>

#include "bj_edge_capture.hpp"
#include "bj_logic.hpp"
#include "bj_sketch_log.hpp"
#include "bj_state_machine.hpp"
#include "esp_timer.h"

namespace bj
{

/// Machine of the diagnostics (BJ-FRS-001, DIA-004 to DIA-009; BJ-FAD-001, 3.3).
/**
 * IDLE is normal operation. A host starts a recording with command 154 and
 * must go on sending 154 or 155: with no command for DIAG_KEEPALIVE_MS the
 * machine frees its memory and is IDLE again. No state writes a set-point,
 * the motion time-out or the input of the regulator.
 */
class Diagnostics : public StateMachine
{
public:
  /// \param[in] capture machine of the capture unit, which holds the store.
  /// \param[in] tx_room function that gives the free bytes of the transmit buffer.
  /// \param[in] take function that gives memory, or nullptr when there is none.
  /// \param[in] give function that takes the memory back.
  Diagnostics(EdgeCapture * capture, int (*tx_room)(), void * (*take)(size_t), void (*give)(void *))
  : StateMachine("DIAG", 1, DIAGNOSTICS_TRANSITIONS, DIAGNOSTICS_TRANSITION_COUNT),
    capture_(capture),
    tx_room_(tx_room),
    take_(take),
    give_(give)
  {
  }

  /// A command of the diagnostics arrived. It is carried out and answered by the machine.
  /**
   * The commands wait in a queue and are served one per pass, in their
   * order: several can come in one pass of the loop. With the queue full
   * the command is dropped.
   */
  /// \param[in] command 154 or 155.
  /// \param[in] argument field cmd of command 154.
  /// \param[in] extra field ms of command 154, the period of a dump; negative when not given.
  void request(int command, int32_t argument, int32_t extra = -1)
  {
    if (queued_ >= DIAG_QUEUE) {
      return;
    }
    Request & slot = queue_[(first_ + queued_) % DIAG_QUEUE];
    slot.command = command;
    slot.argument = argument;
    slot.extra = extra;
    queued_ = static_cast<uint8_t>(queued_ + 1);
  }

  /// The time of the pass that just ended. Counted only in TIMING (DIA-010).
  /// \param[in] pass_us time of the pass, microseconds; zero when not known yet.
  void passTime(uint32_t pass_us)
  {
    if (state() == S::TIMING && pass_us > 0) {
      passes_.add(pass_us);
    }
  }

protected:
  using S = DiagnosticsStates;

  void step(uint32_t now) override
  {
    switch (state()) {
      case ST_INIT:
        changeMachineState(ST_SETUP, true);
        break;
      case ST_SETUP:
        operational();
        changeMachineState(ST_IDLE, true);
        break;
      case ST_IDLE:
        serve(now);
        break;
      case S::RECORDING:
        if (serve(now) || lostHost(now)) {
          break;
        }
        if (capture_->traceFull()) {
          changeMachineState(S::HOLDING, true);
        }
        break;
      case S::HOLDING:
        if (!serve(now)) {
          lostHost(now);
        }
        break;
      case S::DUMPING:
        if (serve(now) || lostHost(now)) {
          break;
        }
        sendLine(now);
        break;
      case S::TIMING:
        if (!serve(now)) {
          lostHost(now);
        }
        break;
      default:
        fail("state with no handler", REASON_NO_HANDLER);
        break;
    }
  }

  void onEnterState(uint32_t state) override
  {
    if (state == S::RECORDING) {
      capture_->traceBegin();
    } else if (state == S::TIMING) {
      passes_.reset();
    } else if (state == S::DUMPING) {
      next_ = 0;
      line_sent_ = false;
      write_max_us_ = 0;
    } else if (state == ST_IDLE) {
      freeMemory();
    }
  }

  void onExitState(uint32_t state) override
  {
    if (state == S::RECORDING) {
      capture_->traceEnd();
    }
  }

  void release() override
  {
    freeMemory();
  }

  /// The diagnostics are of use also during an emergency.
  bool stopsOnEmergency() const override
  {
    return false;
  }

private:
  /// Carry out the oldest command of the queue, if any, and answer it.
  /// \return true when a command was served in this pass.
  bool serve(uint32_t now)
  {
    if (queued_ == 0) {
      return false;
    }
    const int command = queue_[first_].command;
    const int32_t argument = queue_[first_].argument;
    const int32_t extra = queue_[first_].extra;
    first_ = static_cast<uint8_t>((first_ + 1) % DIAG_QUEUE);
    queued_ = static_cast<uint8_t>(queued_ - 1);
    keepalive_.renew(now);
    bool accepted = false;
    if (command == 155) {
      accepted = true;
    } else if (argument == 0) {
      accepted = true;
      if (state() != ST_IDLE) {
        changeMachineState(ST_IDLE, true);
      }
    } else if (argument == 1) {
      if (state() == ST_IDLE) {
        accepted = takeMemory();
      } else {
        accepted = state() == S::HOLDING;
      }
      if (accepted) {
        changeMachineState(S::RECORDING, true);
      }
    } else if (argument == 2 && state() == S::RECORDING) {
      accepted = true;
      changeMachineState(S::HOLDING, true);
    } else if (argument == 4 && (state() == ST_IDLE || state() == S::TIMING)) {
      accepted = true;
      if (state() == ST_IDLE) {
        changeMachineState(S::TIMING, true);
      } else {
        passes_.reset();
      }
    } else if (argument == 5 && state() == S::TIMING) {
      accepted = true;
      sendPassTimes();
    } else if (argument == 3 && state() == S::HOLDING) {
      accepted = true;
      period_ms_ = dumpPeriod(extra);
      changeMachineState(S::DUMPING, true);
    }
    answer(command, accepted);
    return true;
  }

  /// \return true when the keepalive was lost and the machine went to IDLE (DIA-008).
  bool lostHost(uint32_t now)
  {
    if (!keepalive_.expired(now)) {
      return false;
    }
    logNote(name(), state(), "no command of the host: back to normal operation");
    changeMachineState(ST_IDLE, true, nullptr, REASON_TIMEOUT);
    return true;
  }

  /// Send the next line 1015 when its time has come and the port reports room; after the
  /// last, HOLDING. The time of the write is measured (FW-OI-028).
  void sendLine(uint32_t now)
  {
    char text[256];
    const int length = formatTraceLine(text, sizeof(text), capture_->trace(), next_);
    if (length <= 0) {
      changeMachineState(S::HOLDING, true);
      answer(3, length == 0);
      return;
    }
    if (line_sent_ && static_cast<uint32_t>(now - line_ms_) < period_ms_) {
      return;
    }
    if (tx_room_() < length + 2 + DIAG_TX_MARGIN) {
      return;
    }
    const int64_t before_us = esp_timer_get_time();
    Serial.println(text);
    const int64_t took_us = esp_timer_get_time() - before_us;
    if (took_us > static_cast<int64_t>(write_max_us_)) {
      write_max_us_ = static_cast<uint32_t>(took_us);
    }
    line_sent_ = true;
    line_ms_ = now;
    next_ = static_cast<uint16_t>(next_ + TRACE_EVENTS_PER_LINE);
  }

  /// Send line 1016.
  void sendPassTimes()
  {
    static char text[800];
    if (formatPassTimes(text, sizeof(text), passes_) > 0) {
      Serial.println(text);
    }
  }

  /// Send line 1014.
  void answer(int command, bool accepted)
  {
    char text[128];
    if (
      formatDiagAnswer(
        text, sizeof(text), command, accepted, state(), capture_->traceSize(),
        capture_->traceLost(), tx_room_(), write_max_us_) > 0) {
      Serial.println(text);
    }
  }

  /// Take the memory of the events on leaving IDLE (DIA-009).
  bool takeMemory()
  {
    if (memory_ == nullptr) {
      memory_ = static_cast<TraceEvent *>(take_(sizeof(TraceEvent) * TRACE_CAPACITY));
    }
    if (memory_ == nullptr) {
      return false;
    }
    capture_->traceAttach(memory_, TRACE_CAPACITY);
    return true;
  }

  /// Free the memory of the events on entering IDLE (DIA-009).
  void freeMemory()
  {
    capture_->traceDetach();
    if (memory_ != nullptr) {
      give_(memory_);
      memory_ = nullptr;
    }
  }

  EdgeCapture * capture_;
  int (*tx_room_)();
  void * (*take_)(size_t);
  void (*give_)(void *);
  TraceEvent * memory_ = nullptr;
  KeepAlive keepalive_;
  PassHistogram passes_;
  /// One command that waits to be served.
  struct Request
  {
    int command;
    int32_t argument;
    int32_t extra;
  };
  Request queue_[DIAG_QUEUE] = {};
  uint32_t period_ms_ = DIAG_LINE_MS;
  uint32_t line_ms_ = 0;
  uint32_t write_max_us_ = 0;
  uint16_t next_ = 0;
  uint8_t first_ = 0;
  uint8_t queued_ = 0;
  bool line_sent_ = false;
};

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_DIAGNOSTICS_HPP_
