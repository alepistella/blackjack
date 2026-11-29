// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

#include "uart_relay.hpp"

#include "bj_sketch_log.hpp"

namespace bj
{

UartRelay::UartRelay()
: StateMachine("UART", 1, UART_RELAY_TRANSITIONS, UART_RELAY_TRANSITION_COUNT)
{
}

LineQueue<UartRelay::QUEUE_SLOTS> & UartRelay::fromRover()
{
  return from_rover_;
}

LineQueue<UartRelay::QUEUE_SLOTS> & UartRelay::toRover()
{
  return to_rover_;
}

uint32_t UartRelay::rxLines() const
{
  return rx_lines_;
}

uint32_t UartRelay::rxBytes() const
{
  return rx_bytes_;
}

uint32_t UartRelay::txLines() const
{
  return tx_lines_;
}

uint32_t UartRelay::rxOverlong() const
{
  return rx_overlong_;
}

bool UartRelay::stopsOnEmergency() const
{
  return false;  // the stop command for the rover travels through this relay
}

void UartRelay::release()
{
  Serial1.end();
  rx_line_ = "";
  tx_line_ = "";
  tx_offset_ = 0;
}

void UartRelay::step(uint32_t now)
{
  (void)now;
  switch (state()) {
    case ST_INIT:
      release();
      changeMachineState(ST_SETUP, true);
      break;
    case ST_SETUP:
      logNote(name(), state(), "calling Serial1.begin(115200)");
      Serial1.begin(BAUD_RATE);
      rx_line_.reserve(MAX_LINE_CHARS);
      operational();
      changeMachineState(ST_IDLE, true);
      break;
    case ST_IDLE:
      if (Serial1.available() > 0) {
        changeMachineState(S::RECEIVE, true);
      } else if (tx_line_.length() > 0 || to_rover_.pop(tx_line_)) {
        changeMachineState(S::TRANSMIT, true);
      }
      break;
    case S::RECEIVE:
      receive();
      changeMachineState(ST_IDLE, true);
      break;
    case S::TRANSMIT:
      if (transmit()) {
        changeMachineState(ST_IDLE, true);
      }
      break;
    case S::BAUD_CHANGE:
    case S::LOOPBACK_TEST:
      notYetImplemented();
      break;
    default:
      fail("no code for this state", REASON_NO_HANDLER);
      break;
  }
}

void UartRelay::receive()
{
  uint8_t budget = BYTES_PER_CALL;
  while (budget > 0 && Serial1.available() > 0) {
    budget--;
    const char c = static_cast<char>(Serial1.read());
    rx_bytes_++;
    if (c == '\n') {
      if (rx_line_.length() > 0) {
        if (from_rover_.push(rx_line_)) {
          rx_lines_++;
        }
        rx_line_ = "";
      }
    } else if (c != '\r') {
      if (rx_line_.length() < MAX_LINE_CHARS) {
        rx_line_ += c;
      } else {
        rx_line_ = "";
        rx_overlong_++;
      }
    }
  }
}

bool UartRelay::transmit()
{
  int room = Serial1.availableForWrite();
  while (room > 0 && tx_offset_ < tx_line_.length()) {
    Serial1.write(static_cast<uint8_t>(tx_line_[tx_offset_]));
    tx_offset_++;
    room--;
  }
  if (tx_offset_ < tx_line_.length() || room <= 0) {
    return false;  // the rest, or the terminator, at the next call
  }
  Serial1.write(static_cast<uint8_t>('\n'));
  tx_line_ = "";
  tx_offset_ = 0;
  tx_lines_++;
  return true;
}

}  // namespace bj
