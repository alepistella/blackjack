// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Blackjack Console sketch for the microcontroller of the Arduino VENTUNO Q.
/**
 * Composition root: it creates the three machines, and loop() is their
 * ticker. Our own code never waits: there is no delay() in this sketch.
 *
 * | Machine    | File            | Physical thing                           |
 * |------------|-----------------|------------------------------------------|
 * | UartRelay  | uart_relay.hpp  | UART on D0 (RX) and D1 (TX), rover base  |
 * | MatrixShow | matrix_show.hpp | 8 x 13 LED matrix                        |
 * | BridgeLink | bridge_link.hpp | Router Bridge to Linux                   |
 *
 * Wiring to the UGV02 driver board, three wires, 3.3 V logic: D1 (TX) to the
 * receive pin of the driver board, D0 (RX) to its transmit pin, GND to GND.
 * No supply wire.
 */

#include <Arduino_RouterBridge.h>

#include "bj_sketch_log.hpp"
#include "bridge_link.hpp"
#include "matrix_show.hpp"
#include "uart_relay.hpp"

namespace
{
bj::UartRelay g_uart_relay;
bj::MatrixShow g_matrix_show;
bj::BridgeLink g_bridge_link(g_uart_relay, g_matrix_show);
}  // namespace

/// Bridge handler: a line from Linux for the rover base.
void onUartTx(String line)
{
  g_bridge_link.onUartTx(line);
}

/// Bridge handler: a command from Linux for this sketch.
void onMcuCommand(String text)
{
  g_bridge_link.onMcuCommand(text);
}

void setup()
{
  // Library calls that wait are allowed (D-109) and are logged before the
  // call. The line is stamped now and reaches Linux once the Bridge is up.
  // If Bridge.begin() never returns no line arrives, and the Linux side
  // reports the missing status of the microcontroller instead.
  bj::logNote("MAIN", 0, "calling Bridge.begin(), library call that waits for the router");
  Bridge.begin();
  bj::logNote("MAIN", 0, "Bridge.begin() returned, registering the handlers");
  Bridge.provide("bj_uart_tx", onUartTx);
  Bridge.provide("bj_mcu_cmd", onMcuCommand);
}

void loop()
{
  const uint32_t now = millis();
  g_uart_relay.loopManager(now);
  g_bridge_link.loopManager(now);
  g_matrix_show.loopManager(now);
}
