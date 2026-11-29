// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

#include "bridge_link.hpp"

#include <Arduino_RouterBridge.h>

#include "bj_sketch_log.hpp"

namespace bj
{

BridgeLink::BridgeLink(UartRelay & uart, MatrixShow & show)
: StateMachine("BRIDGE", 1, BRIDGE_LINK_TRANSITIONS, BRIDGE_LINK_TRANSITION_COUNT),
  uart_(uart),
  show_(show)
{
}

void BridgeLink::onUartTx(const String & line)
{
  requests_.push(line);  // the gate decides in the main loop
  linux_line_received_ = true;
  show_.noteLinuxSeen();
}

void BridgeLink::onMcuCommand(const String & text)
{
  commands_.push(text);
  linux_line_received_ = true;
  show_.noteLinuxSeen();
}

bool BridgeLink::stopsOnEmergency() const
{
  return false;  // the emergency itself, and its release, arrive through this link
}

void BridgeLink::watch(uint32_t now)
{
  gate_.poll(now);
  if (gate_.watchdogTripped() != was_tripped_) {
    was_tripped_ = gate_.watchdogTripped();
    logNote(
      "BRIDGE", state(),
      was_tripped_ ? "watchdog tripped: no alive from Linux, zero speed to the base" :
      "watchdog closed: alive from Linux");
    status_due_ = true;
  }
}

void BridgeLink::guardBase(uint32_t now)
{
  // When the queue is full the zero speed is asked again at the next pass.
  if (gate_.zeroSpeedDue(now) && uart_.toRover().push(SafetyGate::ZERO_SPEED_LINE)) {
    gate_.zeroSpeedQueued(now);
  }
}

void BridgeLink::step(uint32_t now)
{
  watch(now);
  switch (state()) {
    case ST_INIT:
      status_due_ = true;
      changeMachineState(ST_SETUP, true);
      break;
    case ST_SETUP:
      changeMachineState(S::WAIT_FOR_LINUX, true);
      break;
    case S::WAIT_FOR_LINUX:
      // Precondition: Linux listens. A line sent before that would be lost.
      // The base is guarded meanwhile: zero speed does not wait for Linux.
      guardBase(now);
      if (linux_line_received_) {
        operational();
        changeMachineState(ST_IDLE, true);
      }
      break;
    case ST_IDLE:
      if (gate_.zeroSpeedDue(now)) {
        changeMachineState(S::GUARD_BASE, true);
      } else if (!commands_.empty()) {
        changeMachineState(S::RUN_COMMAND, true);  // alive and the stop latch come first
      } else if (!requests_.empty()) {
        changeMachineState(S::FILTER_LINE, true);
      } else if (!uart_.fromRover().empty()) {
        changeMachineState(S::FORWARD_TO_LINUX, true);
      } else if (!sketchLog().empty()) {
        changeMachineState(S::SEND_LOG, true);
      } else if (status_due_ || static_cast<uint32_t>(now - last_status_ms_) >= STATUS_PERIOD_MS) {
        changeMachineState(S::SEND_STATUS, true);
      }
      break;
    case S::GUARD_BASE:
      guardBase(now);
      changeMachineState(ST_IDLE, true);
      break;
    case S::FILTER_LINE: {
      String line;
      if (requests_.pop(line)) {
        char limited[SafetyGate::LINE_CHARS];
        switch (gate_.filter(line.c_str(), now, limited, sizeof(limited))) {
          case SafetyGate::Verdict::RELAY:
            uart_.toRover().push(line);
            break;
          case SafetyGate::Verdict::REWRITTEN:
            uart_.toRover().push(limited);
            break;
          case SafetyGate::Verdict::DISCARD:
            break;  // counted by the gate, reported in the status
        }
      }
      changeMachineState(ST_IDLE, true);
      break;
    }
    case S::FORWARD_TO_LINUX: {
      String line;
      if (uart_.fromRover().pop(line)) {
        Bridge.notify("bj_uart_rx", line);
        show_.noteActivity();
      }
      changeMachineState(ST_IDLE, true);
      break;
    }
    case S::RUN_COMMAND: {
      String text;
      if (commands_.pop(text) && runCommand(text, now)) {
        status_due_ = true;
      }
      changeMachineState(ST_IDLE, true);
      break;
    }
    case S::SEND_STATUS:
      Bridge.notify("bj_mcu_status", statusLine(now));
      last_status_ms_ = now;
      status_due_ = false;
      changeMachineState(ST_IDLE, true);
      break;
    case S::SEND_LOG: {
      String line;
      if (sketchLog().pop(line)) {
        Bridge.notify("bj_mcu_status", line);  // log lines travel on the status method
      }
      changeMachineState(ST_IDLE, true);
      break;
    }
    case S::BRIDGE_RECOVERY:
      notYetImplemented();
      break;
    default:
      fail("no code for this state", REASON_NO_HANDLER);
      break;
  }
}

bool BridgeLink::runCommand(String text, uint32_t now)
{
  text.trim();
  if (text == "alive") {
    gate_.alive(now);  // five times a second: no status line for it
    return false;
  }
  bool accepted = true;
  if (text.startsWith("anim ")) {
    accepted = show_.setAnimation(text.substring(5));
  } else if (text.startsWith("bright ")) {
    accepted = show_.setBrightness(static_cast<int>(text.substring(7).toInt()));
  } else if (text == "emergency on") {
    logNote("BRIDGE", state(), "stop latch set by Linux");
    gate_.setEmergency(true);
    setEmergency(true);
  } else if (text == "emergency off") {
    logNote("BRIDGE", state(), "stop latch released by Linux");
    gate_.setEmergency(false);
    setEmergency(false);
  } else if (text != "ping") {
    accepted = false;
  }
  if (!accepted) {
    rejected_++;
  }
  return true;
}

String BridgeLink::statusLine(uint32_t now) const
{
  String status = "{\"fw\":\"";
  status += FIRMWARE_VERSION;
  status += "\",\"up\":";
  status += String(now / 1000);
  status += ",\"anim\":\"";
  status += show_.animation();
  status += "\",\"bright\":";
  status += String(show_.brightness());
  status += ",\"rx\":";
  status += String(uart_.rxLines());
  status += ",\"rxb\":";
  status += String(uart_.rxBytes());
  status += ",\"tx\":";
  status += String(uart_.txLines());
  status += ",\"rxdrop\":";
  status += String(uart_.fromRover().dropped() + uart_.rxOverlong());
  status += ",\"txdrop\":";
  status += String(uart_.toRover().dropped() + requests_.dropped());
  status += ",\"em\":";
  status += gate_.emergency() ? "1" : "0";
  status += ",\"wd\":";
  status += gate_.watchdogTripped() ? "1" : "0";
  status += ",\"wdtrips\":";
  status += String(gate_.watchdogTrips());
  status += ",\"notrel\":";
  status += String(gate_.linesNotRelayed());
  status += ",\"limited\":";
  status += String(gate_.linesLimited());
  status += ",\"mto\":";
  status += String(gate_.motionTimeouts());
  status += ",\"rejected\":";
  status += String(rejected_);
  status += ",\"uart\":";
  status += String(uart_.state());
  status += ",\"matrix\":";
  status += String(show_.state());
  status += ",\"bridge\":";
  status += String(state());
  status += "}";
  return status;
}

}  // namespace bj
