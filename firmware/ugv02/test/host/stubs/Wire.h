// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in of the I2C bus: a supply monitor at 0x42 and a display at 0x3C.

#ifndef BLACKJACK_BASE_FW__TEST__HOST__STUBS__WIRE_H_
#define BLACKJACK_BASE_FW__TEST__HOST__STUBS__WIRE_H_

#include <vector>

#include "Arduino.h"

/// One finished transfer, as the test sees it.
struct StubTransfer
{
  uint8_t address;
  std::vector<uint8_t> written;
  uint8_t bytes_read;
};

/// Bus that records every transfer and answers for the supply monitor.
class StubWire
{
public:
  uint16_t monitor_registers[3] = {0, 0, 0};
  bool monitor_present = true;
  bool display_present = true;
  /// Transfers that the display refuses before it answers (DSP-016).
  int display_refusals = 0;
  /// Transfers to the display that were refused.
  int display_refused = 0;
  uint32_t clock_hz = 100000;
  std::vector<StubTransfer> transfers;

  void beginTransmission(uint8_t address)
  {
    address_ = address;
    pending_.clear();
  }
  size_t write(uint8_t value)
  {
    pending_.push_back(value);
    return 1;
  }
  size_t write(const uint8_t * data, size_t length)
  {
    pending_.insert(pending_.end(), data, data + length);
    return length;
  }
  uint8_t endTransmission(bool stop = true)
  {
    if (address_ == 0x3C && display_present && display_refusals > 0) {
      display_refusals--;
      display_refused++;
      return 2;
    }
    if (!present(address_)) {
      display_refused += address_ == 0x3C ? 1 : 0;
      return 2;
    }
    if (address_ == 0x42 && !pending_.empty()) {
      pointer_ = pending_[0];
      if (pending_.size() == 3 && pointer_ < 3) {
        monitor_registers[pointer_] = static_cast<uint16_t>((pending_[1] << 8) | pending_[2]);
      }
    }
    if (stop) {
      transfers.push_back({address_, pending_, 0});
    } else {
      held_ = pending_;
    }
    return 0;
  }
  uint8_t requestFrom(uint8_t address, uint8_t count)
  {
    if (!present(address) || pointer_ > 2) {
      return 0;
    }
    reply_[0] = static_cast<uint8_t>(monitor_registers[pointer_] >> 8);
    reply_[1] = static_cast<uint8_t>(monitor_registers[pointer_] & 0xFF);
    reply_index_ = 0;
    transfers.push_back({address, held_, count});
    return count;
  }
  int read()
  {
    return reply_index_ < 2 ? reply_[reply_index_++] : -1;
  }
  uint32_t getClock() const
  {
    return clock_hz;
  }
  void setClock(uint32_t hz)
  {
    clock_hz = hz;
  }

private:
  bool present(uint8_t address) const
  {
    return (address == 0x42 && monitor_present) || (address == 0x3C && display_present);
  }

  uint8_t address_ = 0;
  uint8_t pointer_ = 0;
  uint8_t reply_[2] = {0, 0};
  uint8_t reply_index_ = 2;
  std::vector<uint8_t> pending_;
  std::vector<uint8_t> held_;
};

inline StubWire Wire;

#endif  // BLACKJACK_BASE_FW__TEST__HOST__STUBS__WIRE_H_
