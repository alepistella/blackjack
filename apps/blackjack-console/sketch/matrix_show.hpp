// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Animations of the LED matrix of the VENTUNO Q.

#ifndef BLACKJACK_CONSOLE__MATRIX_SHOW_HPP_
#define BLACKJACK_CONSOLE__MATRIX_SHOW_HPP_

#include <Arduino.h>
#include <Arduino_LED_Matrix.h>

#include "bj_state_machine.hpp"

namespace bj
{

/// State machine of the 8 x 13 blue LED matrix, with a set of animations.
/**
 * A frame is 104 brightness values, 0 to 7, row by row. Nothing is drawn
 * until Linux has sent the first command, so that the boot logo of the board
 * is left alone. One frame is computed and drawn in one call.
 *
 * The driver has 8 levels only. Animation pulse needs the levels in between:
 * it gets them by ordered dithering, that is a part of the LEDs is drawn one
 * level higher, and the part grows with the fraction to show.
 *
 * Animations: off, solid, scan, pulse, rain, radar, link.
 *
 * | State | Name             | Work in one call                           |
 * |-------|------------------|--------------------------------------------|
 * | 0     | INIT             | blank frame, animation counters to zero    |
 * | 10    | SETUP            | start the matrix driver, 3-bit grey scale  |
 * | 15    | WAIT_FOR_LINUX   | precondition: a command arrived from Linux |
 * | 20    | IDLE             | wait for the next frame time               |
 * | 30    | RENDER           | compute and draw one frame                 |
 * | 40    | TEXT_SCROLL      | NOT YET IMPLEMENTED                        |
 * | 50    | BOOT_LOGO_REPLAY | NOT YET IMPLEMENTED                        |
 * | 60    | FRAME_FROM_LINUX | NOT YET IMPLEMENTED                        |
 * | 9000  | EMERGENCY        | the whole matrix blinks until the release  |
 */
class MatrixShow : public StateMachine
{
public:
  /// Highest brightness level of one LED.
  static constexpr uint8_t MAX_BRIGHTNESS = 7;

  MatrixShow();

  /// Choose the animation.
  /// \param[in] name one of off, solid, scan, pulse, rain, radar, link.
  /// \return false when the name is not known; the animation does not change.
  bool setAnimation(const String & name);

  /// Choose the brightness.
  /// \param[in] level 0 to MAX_BRIGHTNESS.
  /// \return false when the level is out of range; the brightness does not change.
  bool setBrightness(int level);

  /// \return name of the current animation.
  const String & animation() const;

  /// \return current brightness, 0 to MAX_BRIGHTNESS.
  uint8_t brightness() const;

  /// Record that Linux has sent a command. Called from the Bridge thread.
  void noteLinuxSeen();

  /// Record one line relayed between Linux and the rover, for animation link.
  void noteActivity();

protected:
  void step(uint32_t now) override;
  void release() override;
  void emergencyState(uint32_t now) override;
  void onEnterState(uint32_t state) override;

private:
  using S = MatrixShowStates;

  static constexpr int8_t ROWS = 8;
  static constexpr int8_t COLS = 13;
  static constexpr uint32_t FRAME_PERIOD_MS = 60;
  /// Frame period of animation pulse, shorter so that the fade has no visible steps.
  static constexpr uint32_t PULSE_FRAME_PERIOD_MS = 20;
  /// Period at which the machine is called, in milliseconds.
  static constexpr uint32_t CALL_PERIOD_MS = 10;
  /// Time before a frame is due at which the machine leaves IDLE, in milliseconds.
  /// The frame is drawn in the call after the change of state, one call period
  /// later: without this lead every frame period would be one call period longer
  /// (30 ms in place of 20 ms for pulse, found by the test of BJ-SRS-MCU-004).
  static constexpr uint32_t RENDER_LEAD_MS = CALL_PERIOD_MS;
  /// Length of one breath of animation pulse, in milliseconds.
  static constexpr uint32_t PULSE_PERIOD_MS = 3000;
  /// Lowest point of animation pulse, in percent of the chosen brightness.
  static constexpr uint32_t PULSE_FLOOR_PERCENT = 40;
  /// Half period of the blink shown during an emergency, in milliseconds.
  static constexpr uint32_t EMERGENCY_BLINK_MS = 250;
  /// Length of the fading tail of scan and rain, in LEDs.
  static constexpr int8_t TAIL_LENGTH = 4;

  /// Set one LED of the frame; positions outside the matrix are ignored.
  void put(int8_t row, int8_t col, uint8_t level);

  /// \return time between two frames of the current animation, in milliseconds.
  uint32_t framePeriodMs() const;

  /// Compute the frame of the current animation.
  /// \param[in] now time of the frame, in milliseconds.
  void render(uint32_t now);

  /// A bar that sweeps left and right with a fading tail.
  void renderScan();

  /// The whole matrix breathing between PULSE_FLOOR_PERCENT and 100 % of the brightness.
  /// \param[in] now time of the frame, in milliseconds.
  void renderPulse(uint32_t now);

  /// Drops that fall, one per column, with a fading tail.
  void renderRain();

  /// A ring that grows from the centre.
  void renderRadar();

  /// A bar whose width follows the traffic on the UART.
  void renderLink();

  Arduino_LED_Matrix matrix_;
  uint8_t frame_[ROWS * COLS] = {};
  uint8_t drop_[COLS] = {};
  String animation_ = "off";
  uint8_t brightness_ = 5;
  volatile bool linux_seen_ = false;
  uint32_t activity_ = 0;
  uint32_t last_activity_ = 0;
  uint32_t tick_ = 0;
  uint32_t last_frame_ms_ = 0;
  uint8_t link_level_ = 0;
  bool started_ = false;
  /// What the matrix shows in an emergency: a copy of what was drawn, not a mode.
  bool emergency_lit_ = false;
  bool emergency_drawn_ = false;
};

}  // namespace bj

#endif  // BLACKJACK_CONSOLE__MATRIX_SHOW_HPP_
