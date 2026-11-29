// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

#include "matrix_show.hpp"

#include <stdlib.h>
#include <string.h>

#include "bj_sketch_log.hpp"

namespace bj
{

namespace
{

/// Ordered dithering thresholds (Bayer 8 x 8), 0 to 63, one per LED position.
const uint8_t DITHER_THRESHOLD[8][8] = {
  {0, 32, 8, 40, 2, 34, 10, 42},  {48, 16, 56, 24, 50, 18, 58, 26},
  {12, 44, 4, 36, 14, 46, 6, 38}, {60, 28, 52, 20, 62, 30, 54, 22},
  {3, 35, 11, 43, 1, 33, 9, 41},  {51, 19, 59, 27, 49, 17, 57, 25},
  {15, 47, 7, 39, 13, 45, 5, 37}, {63, 31, 55, 23, 61, 29, 53, 21},
};

}  // namespace

MatrixShow::MatrixShow()
: StateMachine("MATRIX", CALL_PERIOD_MS, MATRIX_SHOW_TRANSITIONS, MATRIX_SHOW_TRANSITION_COUNT)
{
}

bool MatrixShow::setAnimation(const String & name)
{
  static const char * const KNOWN[] = {"off", "solid", "scan", "pulse", "rain", "radar", "link"};
  for (const char * known : KNOWN) {
    if (name == known) {
      animation_ = name;
      tick_ = 0;
      return true;
    }
  }
  return false;
}

bool MatrixShow::setBrightness(int level)
{
  if (level < 0 || level > MAX_BRIGHTNESS) {
    return false;
  }
  brightness_ = static_cast<uint8_t>(level);
  return true;
}

const String & MatrixShow::animation() const
{
  return animation_;
}

uint8_t MatrixShow::brightness() const
{
  return brightness_;
}

void MatrixShow::noteLinuxSeen()
{
  linux_seen_ = true;
}

void MatrixShow::noteActivity()
{
  activity_++;
}

void MatrixShow::release()
{
  memset(frame_, 0, sizeof(frame_));
  if (started_) {
    matrix_.draw(frame_);
  }
}

void MatrixShow::step(uint32_t now)
{
  switch (state()) {
    case ST_INIT:
      memset(frame_, 0, sizeof(frame_));
      memset(drop_, 0, sizeof(drop_));
      tick_ = 0;
      changeMachineState(ST_SETUP, true);
      break;
    case ST_SETUP:
      if (!started_) {  // the driver is started once; INIT after an emergency comes back here
        logNote(name(), state(), "calling matrix.begin(), library call that may wait");
        matrix_.begin();
        logNote(name(), state(), "matrix.begin() returned");
        matrix_.setGrayscaleBits(3);
        started_ = true;
      }
      operational();
      changeMachineState(S::WAIT_FOR_LINUX, true);
      break;
    case S::WAIT_FOR_LINUX:
      if (linux_seen_) {
        changeMachineState(ST_IDLE, true);
      }
      break;
    case ST_IDLE:
      if (static_cast<uint32_t>(now - last_frame_ms_) + RENDER_LEAD_MS >= framePeriodMs()) {
        changeMachineState(S::RENDER, true);
      }
      break;
    case S::RENDER:
      // The next frame is due one period after this one was due, so that the
      // periods do not grow by the time of a call (BJ-SRS-MCU-004). After a
      // long gap (start, emergency, change of animation) the count restarts.
      last_frame_ms_ = static_cast<uint32_t>(now - last_frame_ms_) >= 2U * framePeriodMs() ?
        now : last_frame_ms_ + framePeriodMs();
      render(now);
      matrix_.draw(frame_);
      tick_++;
      changeMachineState(ST_IDLE, true);
      break;
    case S::TEXT_SCROLL:
    case S::BOOT_LOGO_REPLAY:
    case S::FRAME_FROM_LINUX:
      notYetImplemented();
      break;
    default:
      fail("no code for this state", REASON_NO_HANDLER);
      break;
  }
}

void MatrixShow::onEnterState(uint32_t state)
{
  if (state == ST_EMERGENCY) {
    emergency_drawn_ = false;  // the first pass in EMERGENCY draws at once
  }
}

void MatrixShow::emergencyState(uint32_t now)
{
  if (!emergencyActive()) {
    StateMachine::emergencyState(now);  // released: restart from INIT
    return;
  }
  if (!started_) {
    return;
  }
  // Emergency action: the whole matrix blinks, so that the emergency is seen on the robot.
  const bool lit = ((now / EMERGENCY_BLINK_MS) % 2U) == 0U;
  if (lit != emergency_lit_ || !emergency_drawn_) {
    emergency_lit_ = lit;
    emergency_drawn_ = true;
    memset(frame_, lit ? MAX_BRIGHTNESS : 0, sizeof(frame_));
    matrix_.draw(frame_);
  }
}

void MatrixShow::put(int8_t row, int8_t col, uint8_t level)
{
  if (row < 0 || row >= ROWS || col < 0 || col >= COLS) {
    return;
  }
  frame_[row * COLS + col] = level > brightness_ ? brightness_ : level;
}

uint32_t MatrixShow::framePeriodMs() const
{
  return animation_ == "pulse" ? PULSE_FRAME_PERIOD_MS : FRAME_PERIOD_MS;
}

void MatrixShow::render(uint32_t now)
{
  memset(frame_, 0, sizeof(frame_));
  if (animation_ == "solid") {
    memset(frame_, brightness_, sizeof(frame_));
  } else if (animation_ == "scan") {
    renderScan();
  } else if (animation_ == "pulse") {
    renderPulse(now);
  } else if (animation_ == "rain") {
    renderRain();
  } else if (animation_ == "radar") {
    renderRadar();
  } else if (animation_ == "link") {
    renderLink();
  }
}

void MatrixShow::renderScan()
{
  const int8_t span = static_cast<int8_t>((COLS - 1) * 2);
  const int8_t position = static_cast<int8_t>(tick_ % span);
  const bool forward = position < COLS;
  const int8_t head = forward ? position : static_cast<int8_t>(span - position);
  const int8_t direction = forward ? 1 : -1;
  for (int8_t tail = 0; tail < TAIL_LENGTH; tail++) {
    const uint8_t level = static_cast<uint8_t>(brightness_ >> tail);
    for (int8_t row = 0; row < ROWS; row++) {
      put(row, static_cast<int8_t>(head - direction * tail), level);
    }
  }
}

void MatrixShow::renderPulse(uint32_t now)
{
  // Position in the breath as a triangle, 0 to 1024 and back.
  const uint32_t half = PULSE_PERIOD_MS / 2U;
  const uint32_t phase = now % PULSE_PERIOD_MS;
  const uint32_t triangle = ((phase < half ? phase : PULSE_PERIOD_MS - phase) * 1024U) / half;
  // Smooth start and end of each half breath: 3 t^2 - 2 t^3, still 0 to 1024.
  const uint32_t eased = (triangle * triangle * (3072U - 2U * triangle)) >> 20;
  // Share of the brightness to show, PULSE_FLOOR_PERCENT to 100 %, as 0 to 1024.
  const uint32_t floor_share = (PULSE_FLOOR_PERCENT * 1024U) / 100U;
  const uint32_t share = floor_share + (((1024U - floor_share) * eased) >> 10);
  // Level to show in 64ths of a driver level: whole part and fraction.
  const uint32_t level_64ths = (static_cast<uint32_t>(brightness_) * 64U * share) >> 10;
  const uint8_t whole = static_cast<uint8_t>(level_64ths >> 6);
  const uint8_t fraction = static_cast<uint8_t>(level_64ths & 63U);
  for (int8_t row = 0; row < ROWS; row++) {
    for (int8_t col = 0; col < COLS; col++) {
      const bool one_more = fraction > DITHER_THRESHOLD[row & 7][col & 7];
      put(row, col, static_cast<uint8_t>(whole + (one_more ? 1 : 0)));
    }
  }
}

void MatrixShow::renderRain()
{
  for (int8_t col = 0; col < COLS; col++) {
    if (drop_[col] == 0 && random(0, 12) == 0) {
      drop_[col] = 1;  // a new drop starts above the first row
    }
    if (drop_[col] == 0) {
      continue;
    }
    const int8_t head_row = static_cast<int8_t>(drop_[col] - 1);
    for (int8_t tail = 0; tail < TAIL_LENGTH; tail++) {
      put(static_cast<int8_t>(head_row - tail), col, static_cast<uint8_t>(brightness_ >> tail));
    }
    if ((tick_ & 1U) == 0U) {
      drop_[col]++;  // one row every two frames
    }
    if (drop_[col] > ROWS + TAIL_LENGTH) {
      drop_[col] = 0;
    }
  }
}

void MatrixShow::renderRadar()
{
  const int16_t radius = static_cast<int16_t>(tick_ % 9);
  for (int8_t row = 0; row < ROWS; row++) {
    for (int8_t col = 0; col < COLS; col++) {
      // Distance from the centre in half LEDs, so that the centre falls between LEDs.
      const int16_t row_offset = static_cast<int16_t>(2 * row - (ROWS - 1));
      const int16_t col_offset = static_cast<int16_t>(2 * col - (COLS - 1));
      const int16_t distance = static_cast<int16_t>((abs(row_offset) + abs(col_offset)) / 2);
      if (distance == radius) {
        put(row, col, brightness_);
      } else if (distance + 1 == radius) {
        put(row, col, static_cast<uint8_t>(brightness_ >> 2));
      }
    }
  }
}

void MatrixShow::renderLink()
{
  const uint32_t lines = activity_ - last_activity_;
  last_activity_ = activity_;
  const uint32_t target = lines > 12 ? 12 : lines;
  link_level_ = static_cast<uint8_t>((link_level_ * 3 + target) / 4);  // smoothed
  for (int8_t row = 2; row < 6; row++) {
    for (int8_t col = 0; col <= static_cast<int8_t>(link_level_) && col < COLS; col++) {
      put(row, col, brightness_);
    }
  }
  put(0, static_cast<int8_t>(tick_ % COLS), static_cast<uint8_t>(brightness_ >> 1));
}

}  // namespace bj
