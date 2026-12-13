// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in of the pin driver: levels the test sets.

#ifndef BLACKJACK_BASE_FW__TEST__HOST__STUBS__DRIVER__GPIO_H_
#define BLACKJACK_BASE_FW__TEST__HOST__STUBS__DRIVER__GPIO_H_

typedef int gpio_num_t;

inline int & stubPinLevel(int pin)
{
  static int levels[64] = {};
  return levels[pin];
}

inline int gpio_get_level(gpio_num_t pin)
{
  return stubPinLevel(pin);
}

#endif  // BLACKJACK_BASE_FW__TEST__HOST__STUBS__DRIVER__GPIO_H_
