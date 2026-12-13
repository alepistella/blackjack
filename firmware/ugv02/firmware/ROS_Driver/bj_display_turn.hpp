// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Machine of the display of the driver board: phases of the start, wordmark, three screens.

#ifndef BLACKJACK_BASE_FW__BJ_DISPLAY_TURN_HPP_
#define BLACKJACK_BASE_FW__BJ_DISPLAY_TURN_HPP_

#include <Adafruit_SSD1306.h>
#include <Arduino.h>
#include <Wire.h>

#include "bj_icons.hpp"
#include "bj_logic.hpp"
#include "bj_power_monitor.hpp"
#include "bj_state_machine.hpp"
#include "bj_wordmark.hpp"

namespace bj
{

/// Machine that draws the screens and sends them in slices (DSP-001 to DSP-007); start screen.
/**
 * A screen is drawn in the picture kept by the display library, which costs
 * no transfer, and is then sent 16 bytes at a time: the address of a slice
 * in one pass, its bytes in a later one. The whole-picture call of the
 * library, which holds the loop for the 512 bytes, is not used.
 */
class DisplayTurn : public StateMachine
{
public:
  /// \param[in] display display object of the reference.
  /// \param[in] power machine of the supply monitor, for the third line of screen 1.
  /// \param[in] access_point_name pointer to the name in use, a variable of the reference.
  /// \param[in] access_point_password pointer to the password in use.
  /// \param[in] custom_lines the four custom lines of the reference.
  /// \param[in] clients function that returns the clients of the access point now.
  /// \param[in] charging function that says whether the battery is being charged (DSP-020).
  /// \param[in] battery_percent function that returns the charge left, negative when not known.
  /// \param[in] calibration calibration of the base: the terrain in use of screen 4 (DSP-021).
  /// \param[in] run_phase function that returns the phase of the calibration cycle now.
  /// \param[in] run_speed function that returns the speed of the calibration cycle, m/s.
  /// \param[in] regulator_input function that returns the input of the regulator in use.
  /// \param[in] input_choices function that returns how many commands 151 were taken.
  /// \param[in] gain function that returns a gain of the regulator: 0 P, 1 I, 2 D.
  DisplayTurn(
    Adafruit_SSD1306 * display, const PowerMonitor * power, const char ** access_point_name,
    const char ** access_point_password, String ** custom_lines, uint8_t (*clients)(),
    bool (*charging)(), int32_t (*battery_percent)(), const Calibration * calibration,
    RunPhase (*run_phase)(), double (*run_speed)(), uint8_t (*regulator_input)(),
    uint32_t (*input_choices)(), float (*gain)(uint8_t))
  : StateMachine("DISPLAY", 1, DISPLAY_TURN_TRANSITIONS, DISPLAY_TURN_TRANSITION_COUNT),
    display_(display),
    power_(power),
    name_(access_point_name),
    password_(access_point_password),
    custom_lines_{custom_lines[0], custom_lines[1], custom_lines[2], custom_lines[3]},
    clients_(clients),
    charging_(charging),
    battery_percent_(battery_percent),
    calibration_(calibration),
    run_phase_(run_phase),
    run_speed_(run_speed),
    regulator_input_(regulator_input),
    input_choices_(input_choices),
    gain_(gain)
  {
  }

  /// Ask for the custom text of the reference; the lines are already stored (DSP-007).
  void requestCustom()
  {
    turn_.custom();
    redraw_ = true;
  }

  /// Ask for the turn of the screens to start again (DSP-007).
  void requestDefault()
  {
    restart_ = true;
  }

  /// Draw the wordmark in the picture of the display. No transfer.
  void drawWordmark()
  {
    display_->clearDisplay();
    display_->drawBitmap(0, 0, WORDMARK, WORDMARK_WIDTH, WORDMARK_HEIGHT, SSD1306_WHITE);
  }

  /// Ask the display for its acknowledge until it answers (DSP-016; initialisation only).
  /**
   * An empty transfer to its address, at most START_DISPLAY_TRIES times,
   * START_DISPLAY_TRY_MS apart. The first transfer after a restart was seen
   * refused now and then (FW-OI-032); the cause is not known, so the display
   * is asked and the tries are reported, in place of a longer blind wait.
   */
  /// \param[out] answered true when the display acknowledged.
  /// \return tries made, 1 when it answered at once.
  static uint8_t waitForDisplay(bool * answered)
  {
    uint8_t tries = 0;
    *answered = false;
    for (; tries < START_DISPLAY_TRIES && !*answered; tries++) {
      if (tries > 0) {
        delay(START_DISPLAY_TRY_MS);  // start only
      }
      Wire.beginTransmission(ADDRESS);
      *answered = Wire.endTransmission() == 0;
    }
    return tries;
  }

  /// Send the whole picture with the call of the display library (initialisation only).
  /** The library leaves the bus at 100 kHz: it is set to its clock again (DSP-017). */
  void sendWhole()
  {
    display_->display();
    Wire.setClock(I2C_BUS_HZ);
  }

  /// Draw the start screen in the picture of the display (DSP-008, DSP-010, DSP-013). No transfer.
  /// \param[in] view phase, outcome and times of the start.
  /// \param[in] now time now, ms, same clock as the view.
  void drawStartScreen(const StartView & view, uint32_t now)
  {
    display_->clearDisplay();
    display_->drawFastHLine(0, 1, WORDMARK_WIDTH, SSD1306_WHITE);
    for (uint8_t tick = 0; tick <= START_PHASES; tick++) {
      display_->drawFastVLine(startRulerTick(tick), 1, 3, SSD1306_WHITE);
    }
    for (uint8_t index = 0; index < START_PHASES; index++) {
      drawStartSegment(index, startSegmentState(index, view), now);
    }
    char text[START_TEXT_MAX + 1];
    display_->setTextSize(1);
    display_->setTextColor(SSD1306_WHITE);
    startHeadline(text, sizeof(text), view.phase);
    display_->setCursor(0, 16);
    display_->print(text);
    if (startDetail(text, sizeof(text), view.phase, view.outcome) > 0) {
      display_->setCursor(0, 24);
      display_->print(text);
    }
    const int length = startSecondsText(text, sizeof(text), startPhaseSeconds(view, now));
    display_->setCursor(static_cast<int16_t>(WORDMARK_WIDTH - 6 * length), 24);
    display_->print(text);
  }

protected:
  using S = DisplayTurnStates;

  /// Draw one segment of the bar of the start screen (DSP-010).
  /// \param[in] index segment, 0 to START_PHASES - 1.
  /// \param[in] state how it is drawn.
  /// \param[in] now time now, ms: moves the inner row and the blink.
  void drawStartSegment(uint8_t index, StartSegment state, uint32_t now)
  {
    const uint8_t last = START_SEGMENT_ROWS - 1;
    const uint8_t inner = START_SEGMENT_WIDTH - 2;
    for (uint8_t row = 0; row <= last; row++) {
      const int16_t left = startSegmentRowLeft(index, row);
      const int16_t top = static_cast<int16_t>(START_SEGMENT_TOP + row);
      const bool edge = row == 0 || row == last;
      if (state == SEGMENT_COMING) {
        if (row == 0) {
          display_->drawFastHLine(left, top, 3, SSD1306_WHITE);
        } else if (row == last) {
          display_->drawFastHLine(static_cast<int16_t>(left + 3), top, 3, SSD1306_WHITE);
        }
        continue;
      }
      const bool filled = state == SEGMENT_WHOLE || (state == SEGMENT_FAULT && startBlinkOn(now)) ||
                          (state == SEGMENT_CURRENT && row == startMovingRow(now));
      if (edge || filled) {
        display_->drawFastHLine(left, top, START_SEGMENT_WIDTH, SSD1306_WHITE);
      } else {
        display_->drawFastHLine(left, top, 1, SSD1306_WHITE);
        display_->drawFastHLine(static_cast<int16_t>(left + 1 + inner), top, 1, SSD1306_WHITE);
      }
    }
  }

  void step(uint32_t now) override
  {
    switch (state()) {
      case ST_INIT:
        changeMachineState(ST_SETUP, true);
        break;
      case ST_SETUP:
        operational();
        changeMachineState(ST_IDLE, true);
        break;
      case ST_IDLE:
        if (restart_) {
          restart_ = false;
          turn_.restart(now);
        }
        cycleScreen(now);
        chosenTerrain(now);
        changedDrive();
        if (turn_.poll(now) || turn_.takeRedraw() || redraw_) {
          redraw_ = false;
          changeMachineState(S::COMPOSE, true);
        }
        break;
      case S::COMPOSE:
        compose(now);
        slice_ = 0;
        changeMachineState(S::SEND_ADDRESS, true);
        break;
      case S::SEND_ADDRESS: {
        if (!BusTurn::take()) {
          break;
        }
        uint8_t page = 0;
        uint8_t column = 0;
        sliceAddress(slice_, &page, &column);
        Wire.beginTransmission(ADDRESS);
        Wire.write(static_cast<uint8_t>(0x00));  // commands follow
        Wire.write(static_cast<uint8_t>(0x22));  // page address: first, last
        Wire.write(page);
        Wire.write(page);
        Wire.write(static_cast<uint8_t>(0x21));  // column address: first, last
        Wire.write(column);
        Wire.write(static_cast<uint8_t>(column + DISPLAY_SLICE_BYTES - 1));
        if (Wire.endTransmission() != 0) {
          fail("address of a slice not sent", REASON_IO_ERROR);
          break;
        }
        changeMachineState(S::SEND_DATA, true);
        break;
      }
      case S::SEND_DATA: {
        if (!BusTurn::take()) {
          break;
        }
        uint8_t page = 0;
        uint8_t column = 0;
        sliceAddress(slice_, &page, &column);
        Wire.beginTransmission(ADDRESS);
        Wire.write(static_cast<uint8_t>(0x40));  // picture bytes follow
        Wire.write(display_->getBuffer() + page * WORDMARK_WIDTH + column, DISPLAY_SLICE_BYTES);
        if (Wire.endTransmission() != 0) {
          fail("bytes of a slice not sent", REASON_IO_ERROR);
          break;
        }
        slice_++;
        changeMachineState(slice_ < DISPLAY_SLICES ? S::SEND_ADDRESS : ST_IDLE, true);
        break;
      }
      default:
        fail("state with no handler", REASON_NO_HANDLER);
        break;
    }
  }

  /// After the retries are exhausted the display is tried again every 10 s.
  /** The base stays in use for hours: a fault that passes must not stop the machine for good. */
  ErrorPolicy errorPolicy(uint16_t reason_id) const override
  {
    ErrorPolicy policy = StateMachine::errorPolicy(reason_id);
    policy.failure_restart_ms = 10000;
    return policy;
  }

  /// The display goes on during an emergency.
  bool stopsOnEmergency() const override
  {
    return false;
  }

private:
  static constexpr uint8_t ADDRESS = 0x3C;

  /// Draw the screen to show in the picture of the display. No transfer.
  void compose(uint32_t now)
  {
    char text[32];
    display_->clearDisplay();
    display_->setTextSize(1);
    display_->setTextColor(SSD1306_WHITE);
    switch (turn_.screen()) {
      case ScreenTurn::SCREEN_1:
        drawValueScreen(ICON_SYSTEM, FW_NAME);
        formatUptime(text, sizeof(text), now);
        printLine(SCREEN_LINE_1_TOP, text);
        formatBatteryPercent(text, sizeof(text), battery_percent_());
        printLine(SCREEN_LINE_2_TOP, text);
        drawBolt();
        break;
      case ScreenTurn::SCREEN_2:
        drawValueScreen(ICON_POWER, "POWER");
        formatBattery(text, sizeof(text), power_->meter().mv());
        printLine(SCREEN_LINE_1_TOP, text);
        formatEnergy(text, sizeof(text), power_->meter().mwh());
        printLine(SCREEN_LINE_2_TOP, text);
        drawBolt();
        break;
      case ScreenTurn::SCREEN_3: {
        drawValueScreen(ICON_WIFI, "WIFI");
        const int length = formatClients(text, sizeof(text), clients_());
        display_->setCursor(static_cast<int16_t>(WORDMARK_WIDTH - 6 * length), SCREEN_TITLE_TOP);
        display_->print(text);
        formatAccessPoint(text, sizeof(text), *name_);
        printLine(SCREEN_LINE_1_TOP, text);
        formatKey(text, sizeof(text), *password_);
        printLine(SCREEN_LINE_2_TOP, text);
        break;
      }
      case ScreenTurn::SCREEN_4: {
        // How the base drives, read when the screen is drawn (DSP-021): with input 0 the
        // screen RAW, with the others the terrain in use and the number of the input.
        const uint8_t terrain = calibration_->terrain();
        shown_input_ = regulator_input_();
        for (uint8_t index = 0; index < 3; index++) {
          shown_gains_[index] = gain_(index);
        }
        if (shown_input_ == INPUT_REFERENCE) {
          drawValueScreen(ICON_RAW, "RAW");
          formatRawTravel(text, sizeof(text), terrain);
          printLine(SCREEN_LINE_1_TOP, text);
        } else {
          drawValueScreen(TERRAIN_ICONS[terrain], terrainName(terrain), SCREEN_MODE_RULE);
          text[0] = static_cast<char>('0' + shown_input_);
          text[1] = '\0';
          display_->setTextSize(2);
          display_->setCursor(SCREEN_MODE_LEFT, SCREEN_TITLE_TOP);
          display_->print(text);
          display_->setTextSize(1);
          formatTerrainCal(text, sizeof(text), calibration_->active());
          printLine(SCREEN_LINE_1_TOP, text);
        }
        if (run_phase_() != RUN_NONE) {
          formatTerrainRun(text, sizeof(text), run_speed_(), run_phase_());
        } else {
          formatGains(text, sizeof(text), shown_gains_[0], shown_gains_[1], shown_gains_[2]);
        }
        printLine(SCREEN_LINE_2_TOP, text);
        break;
      }
      case ScreenTurn::CUSTOM:
        display_->setCursor(0, 0);
        for (uint8_t line = 0; line < 4; line++) {
          display_->println(*custom_lines_[line]);
        }
        break;
      case ScreenTurn::WORDMARK_AT_START:
      case ScreenTurn::SCREEN_5:
      default:
        drawWordmark();
        break;
    }
  }

  /// Draw what the screens with values share: icon, title and rule (DSP-018). No transfer.
  /// \param[in] icon bitmap of the icon.
  /// \param[in] title title of the screen.
  /// \param[in] rule length of the rule in pixels: to the right edge unless said.
  void drawValueScreen(
    const uint8_t * icon, const char * title, uint8_t rule = WORDMARK_WIDTH - SCREEN_TEXT_LEFT)
  {
    display_->drawBitmap(0, 0, icon, ICON_SIZE, ICON_SIZE, SSD1306_WHITE);
    display_->setCursor(SCREEN_TEXT_LEFT, SCREEN_TITLE_TOP);
    display_->print(title);
    display_->drawFastHLine(SCREEN_TEXT_LEFT, SCREEN_RULE_ROW, rule, SSD1306_WHITE);
  }

  /// While the battery is charged: the bolt at the right, beside the two lines (DSP-020).
  void drawBolt()
  {
    if (charging_()) {
      display_->drawBitmap(
        BOLT_LEFT, SCREEN_LINE_1_TOP, BOLT, BOLT_WIDTH, BOLT_HEIGHT, SSD1306_WHITE);
    }
  }

  /// Print one line of a screen with values beside the icon.
  void printLine(uint8_t top, const char * text)
  {
    display_->setCursor(SCREEN_TEXT_LEFT, top);
    display_->print(text);
  }

  /// While a calibration cycle runs screen 4 is shown and stays, and it is drawn again at
  /// every change of phase, the end of the cycle included (DSP-021). The custom text of the
  /// reference is not taken away.
  void cycleScreen(uint32_t now)
  {
    const RunPhase phase = run_phase_();
    if (phase != RUN_NONE) {
      turn_.show(ScreenTurn::SCREEN_4, now);  // drawn by the change of phase below
      turn_.hold(now);
    }
    if (phase != shown_phase_) {
      shown_phase_ = phase;
      if (turn_.screen() == ScreenTurn::SCREEN_4) {
        redraw_ = true;
      }
    }
  }

  /// A terrain chosen by the host (command 165) or an input taken (command 151) is shown
  /// at once on screen 4, for the 5 s of a screen from the choice, also when screen 4 is
  /// the one shown. The custom text of the reference is not taken away, and the choice
  /// made under it is not shown later (DSP-021).
  void chosenTerrain(uint32_t now)
  {
    const uint32_t choices = calibration_->choices() + input_choices_();
    if (choices == shown_choices_) {
      return;
    }
    shown_choices_ = choices;
    turn_.show(ScreenTurn::SCREEN_4, now);
    if (turn_.screen() == ScreenTurn::SCREEN_4) {
      turn_.hold(now);
      redraw_ = true;
    }
  }

  /// While screen 4 is shown, a gain that changed (command 2 has no answer and no count) and
  /// an input that is no longer the one drawn are drawn; its 5 s go on (DSP-021).
  void changedDrive()
  {
    if (turn_.screen() != ScreenTurn::SCREEN_4) {
      return;
    }
    bool changed = regulator_input_() != shown_input_;
    for (uint8_t index = 0; index < 3; index++) {
      changed = changed || gain_(index) != shown_gains_[index];
    }
    redraw_ = redraw_ || changed;
  }

  Adafruit_SSD1306 * display_;
  const PowerMonitor * power_;
  const char ** name_;
  const char ** password_;
  String * custom_lines_[4];
  uint8_t (*clients_)();
  bool (*charging_)();
  int32_t (*battery_percent_)();
  const Calibration * calibration_;
  RunPhase (*run_phase_)();
  double (*run_speed_)();
  uint8_t (*regulator_input_)();
  uint32_t (*input_choices_)();
  float (*gain_)(uint8_t);
  uint8_t shown_input_ = INPUT_REFERENCE;
  float shown_gains_[3] = {0.0f, 0.0f, 0.0f};
  ScreenTurn turn_;
  RunPhase shown_phase_ = RUN_NONE;
  uint8_t slice_ = 0;
  bool redraw_ = false;
  uint32_t shown_choices_ = 0;
  bool restart_ = false;
};

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_DISPLAY_TURN_HPP_
