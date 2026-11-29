// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in for the Router Bridge library: it records, a test reads.

#ifndef BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_ROUTERBRIDGE_H_
#define BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_ROUTERBRIDGE_H_

#include <map>
#include <string>
#include <utility>
#include <vector>

#include "Arduino.h"

class HostBridge
{
public:
  using Handler = void (*)(String);

  void begin() {begun = true;}
  void provide(const char * method, Handler handler) {handlers[method] = handler;}
  void notify(const char * method, const String & text)
  {
    sent.push_back({method, text.c_str()});
  }

  /// Linux calls a method of the sketch.
  void call(const char * method, const char * text) {handlers.at(method)(String(text));}

  bool begun = false;
  std::map<std::string, Handler> handlers;
  std::vector<std::pair<std::string, std::string>> sent;  ///< method and text, in order
};

extern HostBridge Bridge;

#endif  // BLACKJACK_CONSOLE__TEST__HOST__ARDUINO_ROUTERBRIDGE_H_
