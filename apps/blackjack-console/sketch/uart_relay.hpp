// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Manager of the hardware UART that reaches the rover base.

#ifndef BLACKJACK_CONSOLE__UART_RELAY_HPP_
#define BLACKJACK_CONSOLE__UART_RELAY_HPP_

#include <Arduino.h>

#include "bj_line_queue.hpp"
#include "bj_state_machine.hpp"

namespace bj
{

/// State machine that owns Serial1 and relays text lines to and from it.
/**
 * Physical channel: the UART of the STM32 on the DIGITAL header, D0 receive
 * (PB11) and D1 transmit (PB10), 115200 baud, 8N1, to the UGV02 driver board.
 * Exclusive channel: this class is the only one that touches Serial1. Other
 * machines use the two queues.
 *
 * | State | Name          | Work in one call                                  |
 * |-------|---------------|---------------------------------------------------|
 * | 0     | INIT          | close the port, clear the line buffers            |
 * | 10    | SETUP         | open the port                                     |
 * | 20    | IDLE          | pick the next piece of work                       |
 * | 30    | RECEIVE       | read the waiting bytes, queue the complete lines  |
 * | 40    | TRANSMIT      | write the pending line, as much as the port takes |
 * | 50    | BAUD_CHANGE   | NOT YET IMPLEMENTED                               |
 * | 60    | LOOPBACK_TEST | NOT YET IMPLEMENTED                               |
 */
class UartRelay : public StateMachine
{
public:
  /// Number of slots of each queue.
  static constexpr uint8_t QUEUE_SLOTS = 8;

  UartRelay();

  /// \return queue of the complete lines received from the rover base.
  LineQueue<QUEUE_SLOTS> & fromRover();

  /// \return queue of the lines to send to the rover base.
  LineQueue<QUEUE_SLOTS> & toRover();

  /// \return lines received and queued.
  uint32_t rxLines() const;

  /// \return bytes read from the port, whether or not they made a line.
  uint32_t rxBytes() const;

  /// \return lines written to the port.
  uint32_t txLines() const;

  /// \return received lines discarded because longer than MAX_LINE_CHARS.
  uint32_t rxOverlong() const;

protected:
  void step(uint32_t now) override;
  void release() override;
  bool stopsOnEmergency() const override;

private:
  using S = UartRelayStates;

  static constexpr uint32_t BAUD_RATE = 115200;
  static constexpr uint16_t MAX_LINE_CHARS = 600;
  /// Bytes read in one call, so that RECEIVE stays bounded.
  static constexpr uint8_t BYTES_PER_CALL = 96;

  /// Read the waiting bytes, at most BYTES_PER_CALL, and queue complete lines.
  void receive();

  /// Write as much of the pending line as the port takes.
  /// \return true when the line and its terminator are written.
  bool transmit();

  LineQueue<QUEUE_SLOTS> from_rover_;
  LineQueue<QUEUE_SLOTS> to_rover_;
  String rx_line_;
  String tx_line_;
  uint16_t tx_offset_ = 0;
  uint32_t rx_lines_ = 0;
  uint32_t rx_bytes_ = 0;
  uint32_t tx_lines_ = 0;
  uint32_t rx_overlong_ = 0;
};

}  // namespace bj

#endif  // BLACKJACK_CONSOLE__UART_RELAY_HPP_
