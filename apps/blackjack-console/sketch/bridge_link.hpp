// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Manager of the Router Bridge on the microcontroller side.

#ifndef BLACKJACK_CONSOLE__BRIDGE_LINK_HPP_
#define BLACKJACK_CONSOLE__BRIDGE_LINK_HPP_

#include <Arduino.h>

#include "bj_line_queue.hpp"
#include "bj_state_machine.hpp"
#include "matrix_show.hpp"
#include "safety_gate.hpp"
#include "uart_relay.hpp"

namespace bj
{

/// Version of the sketch, reported to Linux in every status line.
constexpr char FIRMWARE_VERSION[] = "0.6.2";

/// State machine that owns the Router Bridge on the microcontroller side.
/**
 * Exclusive channel: this class is the only one that sends on the Bridge.
 * The handlers called by the Bridge run in another thread and only queue the
 * text they receive.
 *
 * Every line that Linux asks to send to the rover base passes through the
 * safety gate (safety_gate.hpp) in the main loop: the gate holds the stop
 * latch, the watchdog on the alive message, the allow-list and the hard
 * limits, and tells when this machine has to send zero speed by itself.
 *
 * Methods on the Bridge:
 *
 * | Method                | Direction        | Content                                     |
 * |-----------------------|------------------|---------------------------------------------|
 * | `bj_uart_tx(line)`    | Linux to rover   | one text line for the rover base            |
 * | `bj_uart_rx(line)`    | rover to Linux   | one text line from the rover base           |
 * | `bj_mcu_cmd(text)`    | Linux to sketch  | `anim <name>`, `bright <0..7>`, `ping`,     |
 * |                       |                  | `alive`, `emergency on`, `emergency off`    |
 * | `bj_mcu_status(json)` | sketch to Linux  | status every 0.4 s, and stored log lines    |
 *
 * | State | Name             | Work in one call                         |
 * |-------|------------------|------------------------------------------|
 * | 0     | INIT             | ask for a status line                    |
 * | 10    | SETUP            | nothing: handlers are set in setup()     |
 * | 15    | WAIT_FOR_LINUX   | precondition: a line arrived from Linux; |
 * |       |                  | zero speed to the base when the gate asks |
 * | 20    | IDLE             | pick the next piece of work              |
 * | 25    | GUARD_BASE       | queue the zero speed the gate asks       |
 * | 30    | FORWARD_TO_LINUX | send one rover line to Linux             |
 * | 35    | FILTER_LINE      | pass one line from Linux through the gate |
 * | 40    | RUN_COMMAND      | execute one command received from Linux  |
 * | 50    | SEND_STATUS      | send the status line                     |
 * | 55    | SEND_LOG         | send one stored log line, once Linux is up |
 * | 60    | BRIDGE_RECOVERY  | NOT YET IMPLEMENTED                      |
 */
class BridgeLink : public StateMachine
{
public:
  /// \param[in] uart relay whose queues carry the rover lines.
  /// \param[in] show LED matrix machine that executes the display commands.
  BridgeLink(UartRelay & uart, MatrixShow & show);

  /// Handler of `bj_uart_tx`. Bridge thread: it only queues the line.
  /// \param[in] line text line for the rover base.
  void onUartTx(const String & line);

  /// Handler of `bj_mcu_cmd`. Bridge thread: it only queues the command.
  /// \param[in] text command for this sketch.
  void onMcuCommand(const String & text);

protected:
  void step(uint32_t now) override;
  bool stopsOnEmergency() const override;

private:
  using S = BridgeLinkStates;

  static constexpr uint8_t COMMAND_SLOTS = 8;
  /// Shorter than the 1.0 s after which Linux takes the stop latch as unknown.
  static constexpr uint32_t STATUS_PERIOD_MS = 400;

  /// Execute one command received from Linux; count it when it is not valid.
  /// \param[in] text the command.
  /// \param[in] now value of millis() for this pass.
  /// \return true when the command changed what the status line tells.
  bool runCommand(String text, uint32_t now);

  /// Update the watchdog of the gate and log its trips and recoveries.
  /// \param[in] now value of millis() for this pass.
  void watch(uint32_t now);

  /// Queue the zero speed line for the base when the gate asks for it.
  /// \param[in] now value of millis() for this pass.
  void guardBase(uint32_t now);

  /// Build the status line, a JSON object.
  /// \param[in] now value of millis() for this pass.
  String statusLine(uint32_t now) const;

  UartRelay & uart_;
  MatrixShow & show_;
  SafetyGate gate_;
  /// Lines that Linux asks to send to the base, before the gate.
  LineQueue<UartRelay::QUEUE_SLOTS> requests_;
  LineQueue<COMMAND_SLOTS> commands_;
  bool was_tripped_ = true;
  uint32_t last_status_ms_ = 0;
  uint32_t rejected_ = 0;
  /// Input, set by the Bridge thread at the first line from Linux and read by
  /// the state WAIT_FOR_LINUX only. Whether Linux listens is told by the state.
  volatile bool linux_line_received_ = false;
  bool status_due_ = true;
};

}  // namespace bj

#endif  // BLACKJACK_CONSOLE__BRIDGE_LINK_HPP_
