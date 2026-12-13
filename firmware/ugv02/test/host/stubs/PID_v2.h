// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in of the regulator library: the set-point the test sets.

#ifndef BLACKJACK_BASE_FW__TEST__HOST__STUBS__PID_V2_H_
#define BLACKJACK_BASE_FW__TEST__HOST__STUBS__PID_V2_H_

class PID_v2
{
public:
  double setpoint = 0.0;
  double GetSetpoint() const
  {
    return setpoint;
  }
};

#endif  // BLACKJACK_BASE_FW__TEST__HOST__STUBS__PID_V2_H_
