#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Compile the emergency code of the sketch against stand-ins and check it (FT-H35).

The functions are cut from the files of the sketch as they are: the head of
the command handler and the whole serialCtrl of uart_ctrl.h, the bridge
writers of movtion_module.h and the emergency, wheel command and UART
dispatch functions of bj_blackjack.hpp. The stand-ins are the pins, the PWM,
the JSON document, the String, the serial port and the clock; the regulator
of the reference, the radio functions, the mission scope and the commands
past the wheel commands in the handler are stand-ins too. The place of the
boot latch in setup is checked in the text of ROS_Driver.ino. No board and
no port is used.

Usage: emergency_glue.py            (from any folder; CXX selects the compiler)
"""

import os
from pathlib import Path
import re
import subprocess
import tempfile

PRELUDE = r"""
#include <atomic>
#include <cinttypes>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <map>
#include <string>
#include <tuple>
#include <vector>

#include "bj_logic.hpp"

// ---- pins and PWM: a model of one side of the bridge for each motor ----
enum { LOW = 0, HIGH = 1 };
enum { AIN1 = 21, AIN2 = 17, BIN1 = 22, BIN2 = 23, PWMA = 25, PWMB = 26 };
static const uint16_t MAX_PWM = 255;
static bool SET_MOTOR_DIR = false;
static int freq = 100000;
static std::map<int, int> pin_level;
static std::map<int, uint32_t> duty;
static uint32_t settled_us = 0;       // waits made since the last PWM write
static uint32_t worst_drive = 0;      // highest duty seen while a direction input was high
static uint32_t unsettled_drives = 0; // direction raised before a new PWM value was taken
static std::map<int, bool> pwm_fresh; // a PWM value written and not yet taken by the bridge

static void lookAtBridge()
{
  const bool a = pin_level[AIN1] != pin_level[AIN2];
  const bool b = pin_level[BIN1] != pin_level[BIN2];
  if (a) {
    worst_drive = std::max(worst_drive, duty[PWMA]);
    unsettled_drives += pwm_fresh[PWMA] ? 1u : 0u;
  }
  if (b) {
    worst_drive = std::max(worst_drive, duty[PWMB]);
    unsettled_drives += pwm_fresh[PWMB] ? 1u : 0u;
  }
}

static bool driven()
{
  return (pin_level[AIN1] != pin_level[AIN2] && duty[PWMA] != 0) ||
         (pin_level[BIN1] != pin_level[BIN2] && duty[PWMB] != 0);
}

static bool cutState()
{
  return pin_level[AIN1] == LOW && pin_level[AIN2] == LOW && pin_level[BIN1] == LOW &&
         pin_level[BIN2] == LOW && duty[PWMA] == MAX_PWM && duty[PWMB] == MAX_PWM;
}

static unsigned bridge_writes = 0;    // every write of a direction or PWM input
static void digitalWrite(int pin, int level)
{
  bridge_writes++;
  pin_level[pin] = level;
  lookAtBridge();
}

static bool fail_zero_write = false;
static bool ledcWrite(int pin, uint32_t value)
{
  bridge_writes++;
  if (fail_zero_write && value == 0) { return false; }
  // In the model the bridge keeps the old value until a wait of one period or a later call.
  const bool direction = pin == PWMA ? pin_level[AIN1] != pin_level[AIN2]
                                     : pin_level[BIN1] != pin_level[BIN2];
  if (direction) {
    worst_drive = std::max(worst_drive, duty[pin]);
  }
  pwm_fresh[pin] = duty[pin] > value && !direction;
  duty[pin] = value;
  lookAtBridge();
  return true;
}

static void (*during_settle)() = nullptr;
static void delayMicroseconds(uint32_t us)
{
  settled_us += us;
  if (during_settle != nullptr) {
    during_settle();
  }
  if (us >= 10) {  // one period at 100 kHz
    pwm_fresh[PWMA] = false;
    pwm_fresh[PWMB] = false;
  }
}

// ---- the rest of the sketch the functions under test call ----
static uint32_t now_ms = 0;
static uint32_t millis() { return now_ms; }
static std::vector<std::string> serial_lines;
struct String
{
  std::string text;
  String & operator+=(char c) { text += c; return *this; }
  String & operator=(const char * other) { text = other; return *this; }
  const char * c_str() const { return text.c_str(); }
  size_t length() const { return text.size(); }
};
static std::string serial_rx;
static struct
{
  void println(const char * text) { serial_lines.push_back(text); }
  void print(const char *) {}
  void print(const String &) {}
  int available() { return static_cast<int>(serial_rx.size()); }
  char read()
  {
    const char c = serial_rx.front();
    serial_rx.erase(0, 1);
    return c;
  }
} Serial;
static int InfoPrint = 1;
static bool uartCmdEcho = false;
static uint32_t next_random = 4242;
static uint32_t esp_random() { return next_random++; }

struct Field
{
  bool present = false;
  double value = 0.0;
  template<typename T> T as() const { return present ? static_cast<T>(value) : T(); }
  template<typename T> bool is() const;
  operator float() const { return static_cast<float>(value); }
};
template<> bool Field::is<float>() const { return present; }
template<> bool Field::is<uint32_t>() const
{
  return present && value >= 0.0 && value <= 4294967295.0 && value == std::floor(value);
}
struct Document
{
  std::map<std::string, Field> fields;
  Field operator[](const char * key) const
  {
    const auto found = fields.find(key);
    return found == fields.end() ? Field() : found->second;
  }
  void clear() { fields.clear(); }
};
struct DeserializationError
{
  enum Code { Ok, InvalidInput };
  Code code;
  DeserializationError(Code c) : code(c) {}
  bool operator==(Code c) const { return code == c; }
  bool operator!=(Code c) const { return code != c; }
};
// One object, as the commands used here: its numbers are kept; a value that is text, an
// object or an array is passed over; a line that is an array or text holds no field. What
// follows the first value is not read. Blanks are passed over before it only.
static const char * skipText(const char * p)
{
  const char quote = *p++;
  for (; *p != '\0'; p++) {
    if (*p == '\\' && p[1] != '\0') {
      p++;
    } else if (*p == quote) {
      return p + 1;
    }
  }
  return nullptr;
}
static const char * skipValue(const char * p)
{
  if (*p == '"' || *p == '\'') { return skipText(p); }
  if (*p == '{' || *p == '[') {
    const char close = *p == '{' ? '}' : ']';
    if (*++p == close) { return p + 1; }
    while (true) {
      if (close == '}') {
        if (*p != '"' && *p != '\'') { return nullptr; }
        p = skipText(p);
        if (p == nullptr || *p++ != ':') { return nullptr; }
      }
      p = skipValue(p);
      if (p == nullptr) { return nullptr; }
      if (*p == close) { return p + 1; }
      if (*p++ != ',') { return nullptr; }
    }
  }
  char * after = nullptr;
  strtod(p, &after);
  return after == p || after[-1] == '.' ? nullptr : after;
}
static DeserializationError deserializeJson(Document & doc, const char * text)
{
  doc.clear();
  const char * p = text;
  for (; *p == ' ' || *p == '\t' || *p == '\r' || *p == '\n'; p++) {
  }
  if (*p != '{') {
    return skipValue(p) != nullptr ? DeserializationError::Ok : DeserializationError::InvalidInput;
  }
  p++;
  while (true) {
    if (*p++ != '"') { return DeserializationError::InvalidInput; }
    const char * end = strchr(p, '"');
    if (end == nullptr) { return DeserializationError::InvalidInput; }
    const std::string key(p, end);
    p = end + 1;
    if (*p++ != ':') { return DeserializationError::InvalidInput; }
    const char * after = skipValue(p);
    if (after == nullptr) { return DeserializationError::InvalidInput; }
    if (*p != '"' && *p != '\'' && *p != '{' && *p != '[') {
      doc.fields[key] = Field{true, strtod(p, nullptr)};
    }
    p = after;
    if (*p == '}') { return DeserializationError::Ok; }
    if (*p++ != ',') { return DeserializationError::InvalidInput; }
  }
}
template<size_t Capacity>
using StaticJsonDocument = Document;
static DeserializationError deserializeJson(Document & doc, const char * text, size_t size)
{
  return deserializeJson(doc, std::string(text, size).c_str());
}
static Document jsonCmdReceive;
static Document & bjCommandDocument() { return jsonCmdReceive; }

enum { CMD_EMERGENCY_STOP = 0, CMD_SPEED_CTRL = 1, CMD_PWM_INPUT = 11, CMD_ROS_CTRL = 13 };
static const double TRACK_WIDTH = 0.172;
static bool usePIDCompute = true;
static bool heartbeatStopFlag = false;
static double outputA = 0, outputB = 0, setpointA = 0, setpointB = 0;
static int goal_calls = 0;
static void (*during_goal)() = nullptr;
static void setGoalSpeed(float left, float right)
{
  usePIDCompute = true;
  setpointA = left;
  setpointB = right;
  goal_calls++;
  if (during_goal != nullptr) { during_goal(); }
}
static void rosCtrl(float x, float z)
{
  setGoalSpeed(x - z * TRACK_WIDTH / 2.0, x + z * TRACK_WIDTH / 2.0);
}
static struct { unsigned calls = 0; void renew(uint32_t) { calls++; } } bjHeartBeat;
static void bjMotionCommand() {}
static void emergencyStopProcessing() {}
static int reference_stops = 0;
static void bjReferenceStop(int) { reference_stops++; }
static uint32_t bj_uart_arm_key_seen();
static uint32_t key_in_handler = 0;
static bool bjCycleTakes(int)
{
  key_in_handler = bj_uart_arm_key_seen();
  return false;
}
static std::vector<int> other_commands;
static void bjHandleCommand(int command) { other_commands.push_back(command); }
static bool bjDeferRadioLoopCommand(int) { return false; }
static bool bjRadioMaintenanceBlocked(int) { return false; }
static void getLeftSpeed() {}
static void getRightSpeed() {}

namespace bj
{
static bool emergency_flag = false;
static void setEmergency(bool active) { emergency_flag = active; }
static bool wheel_drive_enabled = false;
static MotionEmergency motion_emergency;
static RadioWheelOrder radio_wheel_order;
static void reinitRegulators() {}
static int64_t counts[2] = {0, 0};
static struct
{
  int64_t count(uint8_t side) const { return counts[side]; }
  void cutDrive() {}
} motion;
static struct { uint32_t radioStamp() const { return 0; } } calibrator;
static bool beginWheelOutput();
static void finishWheelWrite();
}  // namespace bj

static std::atomic<bool> bj_radio_servo_stop{false};
static bool bj_from_radio = false;
static std::atomic<uint32_t> bj_radio_cut_stamp{0};
static bool bj_mission_active = false;
static uint32_t bj_mission_cut_stamp = 0;
static bool bj_emergency_bridge_off = false;
static uint32_t bj_uart_arm_key = 0;
static uint32_t bj_uart_arm_key_seen() { return bj_uart_arm_key; }
static bool bj_emergency_answered = false;
static std::atomic<bool> bj_bridge_pwm_stale{false};
static uint32_t bj_loop_wheel_stamp = 0;
void bjReferenceWheelCommand(int command_type, float left, float right);
void bjDispatchUartCommand();
void bjDispatchUartLine(const char * bytes, size_t length);
void bjUartOverflow();
void jsonCmdReceiveHandler();
"""

PID = r"""
// The regulator of the reference, reduced to what reaches the bridge.
void LeftPidControllerCompute()
{
  if (!usePIDCompute) { return; }
  outputA = setpointA * 100.0;
  leftCtrl(outputA);
}
void RightPidControllerCompute()
{
  if (!usePIDCompute) { return; }
  outputB = setpointB * 100.0;
  rightCtrl(outputB);
}
"""

MAIN = r"""
static int checks = 0, failed = 0;
#define CHECK(condition) \
  do { \
    checks++; \
    if (!(condition)) { \
      failed++; \
      std::cout << "FAILED line " << __LINE__ << ": " #condition "\n"; \
    } \
  } while (0)

// The bytes of a line go through serialCtrl of the sketch.
static void uart(const char * text)
{
  serial_rx += text;
  serial_rx += '\n';
  serialCtrl();
  jsonCmdReceive.clear();
}

// HTTP, a mission step and a radio command taken by the loop reach the handler with no key.
static const uint32_t FRESH = 0xFFFFFFFFu;
static void other(const char * text, bool radio, uint32_t ticket = FRESH)
{
  if (deserializeJson(jsonCmdReceive, text) != DeserializationError::Ok) { return; }
  bj_from_radio = radio;
  bj_loop_wheel_stamp = ticket == FRESH ? bj::radio_wheel_order.stamp() : ticket;
  jsonCmdReceiveHandler();
  bj_from_radio = false;
  jsonCmdReceive.clear();
}

static void loopPass(uint32_t ms = 2)
{
  now_ms += ms;
  bj::motion_emergency.observe(now_ms, bj::motion.count(0), bj::motion.count(1));
  bjRadioWheelStops();
  bjReferenceDrivePass();
}

static std::string last() { return serial_lines.empty() ? "" : serial_lines.back(); }
static std::string answer(int cmd, int ok, int st, uint32_t key)
{
  char text[96];
  snprintf(text, sizeof(text), "{\"T\":1023,\"cmd\":%d,\"ok\":%d,\"st\":%d,\"key\":%" PRIu32 "}",
           cmd, ok, st, key);
  return text;
}
static void keyedZero(char * text, size_t size, uint32_t key)
{
  snprintf(text, size, "{\"T\":1,\"L\":0.0,\"R\":0.0,\"arm\":%" PRIu32 "}", key);
}
static void radioStopDuringStart()
{
  bj::radio_wheel_order.postStop(bj::RADIO_WHEEL_SWITCH | bj::RADIO_CUT_OUTPUT);
}

int main()
{
  // Boot: latched, the bridge in its cut state, nothing driven.
  bjMotionEmergencyBoot();
  CHECK(bj::motion_emergency.latched() && !bj::motion_emergency.canDrive() && cutState());
  CHECK(bj::emergency_flag);
  for (int pass = 0; pass < 50; pass++) { loopPass(); }
  CHECK(cutState() && worst_drive == 0);

  // No key: no source starts, on any of the three wheel commands.
  size_t lines = serial_lines.size();
  uart("{\"T\":13,\"X\":0.2,\"Z\":0.0}");
  CHECK(last() == answer(13, 0, 1, 0) && serial_lines.size() == lines + 1);
  uart("{\"T\":1,\"L\":0.2,\"R\":0.2}");
  uart("{\"T\":11,\"L\":120,\"R\":120}");
  CHECK(serial_lines.size() == lines + 1);  // refusals with no key: one line per second
  other("{\"T\":1,\"L\":0.2,\"R\":0.2}", false);
  other("{\"T\":11,\"L\":120,\"R\":120}", true);
  other("{\"T\":13,\"X\":0.2,\"Z\":0.0,\"arm\":4242}", false);
  for (int pass = 0; pass < 50; pass++) { loopPass(); }
  CHECK(cutState() && worst_drive == 0 && goal_calls == 0 && !bj::wheel_drive_enabled);
  now_ms += 1000;
  uart("{\"T\":1,\"L\":0.2,\"R\":0.2}");
  CHECK(serial_lines.size() == lines + 2 && last() == answer(1, 0, 1, 0));

  // The emergency commands are of the UART only.
  other("{\"T\":168}", false);
  other("{\"T\":168}", true);
  other("{\"T\":167}", true);
  CHECK(serial_lines.size() == lines + 2 && bj::motion_emergency.latched());
  CHECK(other_commands.empty());  // dropped at the head of the handler, not past it

  // Rearm: refused while a count changed in the last 500 ms, then a key; the bridge stays cut.
  bj::counts[1] = 3;
  loopPass();
  now_ms += 400;
  uart("{\"T\":168}");
  CHECK(last() == answer(168, 0, 1, 0));
  now_ms += 100;
  uart("{\"T\":168}");
  const uint32_t key = next_random - 1;
  CHECK(last() == answer(168, 1, 2, key) && key != 0);
  CHECK(!bj::motion_emergency.latched() && !bj::motion_emergency.canDrive() && cutState());
  CHECK(!bj::emergency_flag);
  for (int pass = 0; pass < 50; pass++) { loopPass(); }
  CHECK(cutState() && worst_drive == 0);

  // A key on a UART command that is not a wheel command is not read: the commands that
  // command carries out (a mission it plays) do not see it.
  char text[96];
  snprintf(text, sizeof(text), "{\"T\":999,\"arm\":%" PRIu32 "}", key);
  key_in_handler = 1;
  uart(text);
  CHECK(key_in_handler == 0 && other_commands.size() == 1 && other_commands[0] == 999);

  // The key through another source, no key, a wrong key: no start, and the key stays good.
  snprintf(text, sizeof(text), "{\"T\":1,\"L\":0.0,\"R\":0.0,\"arm\":%" PRIu32 "}", key);
  other(text, false);
  other(text, true);
  lines = serial_lines.size();
  uart("{\"T\":1,\"L\":0.2,\"R\":0.2}");
  CHECK(last() == answer(1, 0, 2, 0));
  uart("{\"T\":1,\"L\":0.0,\"R\":0.0,\"arm\":7}");
  CHECK(last() == answer(1, 0, 2, 0) && serial_lines.size() == lines + 2);
  uart("{\"T\":1,\"L\":9.0,\"R\":0.0,\"arm\":7}");  // not a valid demand: answered too
  CHECK(serial_lines.size() == lines + 3);
  // The right key with a demand that is not valid: no start, and the key is not left in
  // the hands of the next command of another source.
  snprintf(text, sizeof(text), "{\"T\":1,\"L\":9.0,\"R\":0.0,\"arm\":%" PRIu32 "}", key);
  uart(text);
  other("{\"T\":1,\"L\":0.0,\"R\":0.0}", false);
  other("{\"T\":1,\"L\":0.0,\"R\":0.0}", true);
  CHECK(!bj::motion_emergency.canDrive() && serial_lines.size() == lines + 4);
  snprintf(text, sizeof(text), "{\"T\":1,\"L\":0.0,\"R\":0.0,\"arm\":%" PRIu32 "}", key);
  for (int pass = 0; pass < 20; pass++) { loopPass(); }
  CHECK(cutState() && worst_drive == 0 && goal_calls == 0);

  // The keyed zero on the UART starts: the PWM goes to zero and is taken by the bridge
  // before a direction input rises, so no pulse of the cut is inherited.
  const uint32_t before_start = bj::radio_wheel_order.stamp();
  uart(text);
  CHECK(last() == answer(1, 1, 0, 0) && bj::motion_emergency.canDrive());
  // A radio wheel command taken before the start cannot be carried out after it.
  other("{\"T\":1,\"L\":0.4,\"R\":0.4}", true, before_start);
  CHECK(setpointA == 0.0);
  for (int pass = 0; pass < 20; pass++) { loopPass(); }
  CHECK(worst_drive == 0 && unsettled_drives == 0 && settled_us >= 30);
  CHECK(pin_level[AIN1] != pin_level[AIN2] && duty[PWMA] == 0);  // the reference at zero

  // The same key again is discarded and says so; an ordinary command then drives.
  lines = serial_lines.size();
  snprintf(text, sizeof(text), "{\"T\":1,\"L\":0.5,\"R\":0.5,\"arm\":%" PRIu32 "}", key);
  uart(text);
  CHECK(last() == answer(1, 0, 0, 0) && serial_lines.size() == lines + 1 && setpointA == 0.0);
  uart("{\"T\":1,\"L\":0.2,\"R\":0.2}");
  CHECK(serial_lines.size() == lines + 1);
  loopPass();
  CHECK(driven() && worst_drive == 20 && unsettled_drives == 0);
  other("{\"T\":1,\"L\":0.3,\"R\":0.3}", true);  // after the start the other sources drive
  loopPass();
  CHECK(worst_drive == 30);
  now_ms += 2000;
  uart("{\"T\":1,\"L\":0.3,\"R\":0.3}");
  CHECK(serial_lines.size() == lines + 1);  // a released base says nothing of its driving

  // A stop in the released state leaves the PWM as it was; the next wheel write puts it to
  // zero and lets the bridge take it before a direction input rises, as at a start.
  uart("{\"T\":11,\"L\":255,\"R\":255}");
  CHECK(driven() && duty[PWMA] == 255);
  bj::radio_wheel_order.postStop(bj::RADIO_WHEEL_SWITCH | bj::RADIO_CUT_OUTPUT);
  loopPass();
  CHECK(!driven() && bj::motion_emergency.canDrive());
  worst_drive = 0;
  uart("{\"T\":11,\"L\":10,\"R\":-10}");
  CHECK(driven() && worst_drive == 10 && unsettled_drives == 0);
  uart("{\"T\":11,\"L\":255,\"R\":255}");
  bj::radio_wheel_order.postStop(bj::RADIO_WHEEL_SWITCH | bj::RADIO_CUT_OUTPUT);
  loopPass();
  worst_drive = 0;
  uart("{\"T\":1,\"L\":0.1,\"R\":0.1}");
  loopPass();
  CHECK(driven() && worst_drive == 10 && unsettled_drives == 0);
  uart("{\"T\":1,\"L\":0.3,\"R\":0.3}");
  loopPass();

  // A stop that only lowers the direction inputs and leaves the drive on (command 115 of
  // the UART), with a lower set-point given by the machine CALIB and not by a command: the
  // drive pass itself lets the PWM go to zero first. In passes with no stop nothing waits.
  uart("{\"T\":1,\"L\":1.0,\"R\":1.0}");
  loopPass();
  bj::radio_wheel_order.postStop(bj::RADIO_WHEEL_SWITCH);
  bjRadioWheelStops();
  CHECK(!driven() && duty[PWMA] == 100 && bj::wheel_drive_enabled);
  setpointA = setpointB = 0.1;
  worst_drive = 0;
  loopPass();
  CHECK(driven() && worst_drive == 10 && unsettled_drives == 0);
  const uint32_t waited = settled_us;
  for (int pass = 0; pass < 20; pass++) { loopPass(); }
  CHECK(settled_us == waited);
  uart("{\"T\":1,\"L\":0.3,\"R\":0.3}");
  loopPass();

  // Stop: latched at once, cut, and nothing starts again, from any source, with the old key.
  const uint32_t cuts = bj_radio_cut_stamp.load();
  uart("{\"T\":167}");
  CHECK(last() == answer(167, 1, 1, 0) && cutState() && !driven());
  CHECK(bj::emergency_flag && setpointA == 0.0 && !bj::wheel_drive_enabled);
  CHECK(bj_radio_cut_stamp.load() != cuts);  // a mission that was playing ends
  worst_drive = 0;
  uart(text);
  uart("{\"T\":13,\"X\":0.2,\"Z\":0.0}");
  other("{\"T\":1,\"L\":0.2,\"R\":0.2}", true);
  other("{\"T\":11,\"L\":120,\"R\":120}", false);
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  CHECK(cutState() && worst_drive == 0);

  // A rearm asked while the stop could not yet be applied to the bridge is refused.
  CHECK(bj::radio_wheel_order.tryCommand(bj::radio_wheel_order.stamp()));
  uart("{\"T\":167}");
  now_ms += 600;
  uart("{\"T\":168}");
  CHECK(last() == answer(168, 0, 1, 0));
  bj::radio_wheel_order.release();
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  CHECK(cutState());

  // A stop before the key is used cancels it.
  uart("{\"T\":168}");
  const uint32_t second = next_random - 1;
  CHECK(last() == answer(168, 1, 2, second));
  uart("{\"T\":167}");
  snprintf(text, sizeof(text), "{\"T\":11,\"L\":40,\"R\":-40,\"arm\":%" PRIu32 "}", second);
  uart(text);
  CHECK(last() == answer(11, 0, 1, 0) && cutState());

  // A keyed start with the output given directly: never more than what was asked.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  const uint32_t third = next_random - 1;
  snprintf(text, sizeof(text), "{\"T\":11,\"L\":40,\"R\":-40,\"arm\":%" PRIu32 "}", third);
  worst_drive = 0;
  uart(text);
  CHECK(last() == answer(11, 1, 0, 0) && driven());
  CHECK(worst_drive == 40 && unsettled_drives == 0);

  // A radio stop that arrives while the start is carried out: the answer still says that
  // the latch is released.
  uart("{\"T\":167}");
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  const uint32_t fourth = next_random - 1;
  snprintf(text, sizeof(text), "{\"T\":1,\"L\":0.0,\"R\":0.0,\"arm\":%" PRIu32 "}", fourth);
  during_goal = radioStopDuringStart;
  uart(text);
  during_goal = nullptr;
  CHECK(last() == answer(1, 1, 0, 0) && bj::motion_emergency.canDrive());

  // A stop after an incomplete line is taken; any other command there is not.
  for (int pass = 0; pass < 5; pass++) { loopPass(); }
  uart("{\"T\":1,\"L\":0.1,\"R\":0.1}");
  CHECK(!bj::motion_emergency.latched() && setpointA == static_cast<float>(0.1));
  const int goals = goal_calls;
  uart("{\"T\":1,\"L\":0.{\"T\":1,\"L\":0.4,\"R\":0.4}");
  CHECK(goal_calls == goals && !bj::motion_emergency.latched());
  uart("{\"T\":1,\"L\":0.{\"T\":167}");
  CHECK(bj::motion_emergency.latched() && last() == answer(167, 1, 1, 0) && cutState());

  // A stop that follows a whole command with the newline lost between them is taken, and
  // that command is not carried out; two joined ordinary commands are both dropped.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  keyedZero(text, sizeof(text), next_random - 1);
  uart(text);
  CHECK(bj::motion_emergency.canDrive());
  uart("{\"T\":1,\"L\":0.2,\"R\":0.2}{\"T\":1,\"L\":0.9,\"R\":0.9}");
  CHECK(setpointA == 0.0 && !bj::motion_emergency.latched());
  uart("{\"T\":1,\"L\":0.5,\"R\":0.5}{\"T\":167}");
  CHECK(bj::motion_emergency.latched() && setpointA == 0.0 && last() == answer(167, 1, 1, 0));
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  keyedZero(text, sizeof(text), next_random - 1);
  uart(text);
  uart("{\"T\":1,\"L\":0.5,\"R\":0.5}x{\"T\":167}");
  CHECK(bj::motion_emergency.latched() && setpointA == 0.0 && cutState());

  // A later object or stray byte cannot hide a complete standalone stop.
  const char * damaged_stops[] = {
    "{\"T\":1,\"L\":0.5,\"R\":0.5}{\"T\":167}{\"T\":1,\"L\":0.8,\"R\":0.8}",
    "{\"T\":1,\"L\":0.5,\"R\":0.5}{\"T\":167}{",
    "{\"T\":1,\"L\":0.{\"T\":167}{",
    "{\"T\":167}{\"T\":168}",
  };
  for (const char * line : damaged_stops) {
    for (int pass = 0; pass < 300; pass++) { loopPass(); }
    uart("{\"T\":168}");
    keyedZero(text, sizeof(text), next_random - 1);
    uart(text);
    CHECK(bj::motion_emergency.canDrive());
    const size_t replies = serial_lines.size();
    uart(line);
    CHECK(bj::motion_emergency.latched() && setpointA == 0.0 && cutState());
    CHECK(serial_lines.size() == replies + 1 && last() == answer(167, 1, 1, 0));
    // Keep later cases independent even against the previous firmware.
    uart("{\"T\":167}");
  }

  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  keyedZero(text, sizeof(text), next_random - 1);
  uart(text);
  uart("{\"T\":1,\"L\":0.3,\"R\":0.3,\"meta\":{\"T\":167}}");
  CHECK(bj::motion_emergency.canDrive() && !bj::motion_emergency.latched());
#ifdef FT_H35_REAL_JSON
  CHECK(setpointA == static_cast<float>(0.3));
#endif
  uart("{\"T\":1,\"L\":0.4,\"R\":0.4,\"meta\":\"escaped quote \\\" {\"}");
  CHECK(!bj::motion_emergency.latched());
#ifdef FT_H35_REAL_JSON
  CHECK(setpointA == static_cast<float>(0.4));
#endif
  uart("{\"T\":167}");

  // FW-D-061. In a damaged line a whole stop is taken wherever it begins: after a cut
  // inside a key, a text, an array or a nested object, after a colon, after a stray quote
  // or bracket, between two cuts, and when a stray byte follows a whole command.
  const char * recovered_stops[] = {
    "{\"T\":1,\"L{\"T\":167}",
    "{\"T\":1,\"L\":0.5,\"R\":0.5,\"n\":\"ab{\"T\":167}",
    "\"{\"T\":167}",
    "'{\"T\":167}",
    "[{\"T\":167}",
    "{\"T\":1,\"x\":[1,{\"T\":167}",
    "{\"T\":1,\"m\":{\"a\":1,{\"T\":167}",
    "{\"T\":1,\"L\":{\"T\":167}",
    "{\"T\":1,\"L{\"T\":167}{\"T\":1,\"L\":0.1,\"R\":0.1}",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}{\"T\":1,\"x\":\"a{\"T\":167}",
    "{\"T\":1,\"L\":0.8,\"R\":0.8,\"m\":{\"T\":167}}\"",
    "x{\"T\":1,\"L\":0.8,\"R\":0.8,\"m\":{\"T\":167}}",
    // FW-D-062: after a whole first command nothing is whole. A stop among the bytes
    // that follow it is taken, whatever quotes and brackets stand around it.
    "{\"T\":1,\"L\":0.8,\"R\":0.8}{\"a\":{\"b\":1{\"T\":167}}}",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}{\"a\":[1{\"T\":167}]}",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}[1{\"T\":167}]",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}\"{\"T\":167}{\"T\":1,\"L",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}\"{\"T\":167}\"",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}'{\"T\":167}'",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}[{\"T\":167}]",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}{\"T\":1,\"L\":0.9,\"R\":0.9,\"m\":{\"T\":167}}",
    "{\"T\":1,\"L\":0.8,\"R\":0.8}{\"a\":1{\"T\":167}}",
    // Brackets that pair up by count on a line that does not parse.
    "{\"T\":1,\"x\":[1}{\"T\":167}]",
    "{\"T\":1}x{\"T\":167}",
  };
  for (const char * line : recovered_stops) {
    for (int pass = 0; pass < 300; pass++) { loopPass(); }
    uart("{\"T\":168}");
    keyedZero(text, sizeof(text), next_random - 1);
    uart(text);
    CHECK(bj::motion_emergency.canDrive());
    const size_t replies = serial_lines.size();
    uart(line);
    CHECK(bj::motion_emergency.latched() && setpointA == 0.0 && cutState());
    CHECK(serial_lines.size() == replies + 1 && last() == answer(167, 1, 1, 0));
    uart("{\"T\":167}");
  }

  // The same through a NUL byte: the second search too goes by the length of the line.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  keyedZero(text, sizeof(text), next_random - 1);
  uart(text);
  {
    const char cut_nul[] = "{\"T\":1,\"L\0{\"T\":167}\n";
    serial_rx.append(cut_nul, sizeof(cut_nul) - 1);
    serialCtrl();
    CHECK(bj::motion_emergency.latched() && last() == answer(167, 1, 1, 0) && cutState());
  }

  // The same 3000 bytes into a line, and when the key is out and not yet used: the stop
  // taken from a damaged line cancels it, and it is answered again while latched.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  {
    const uint32_t unused_key = next_random - 1;
    CHECK(last() == answer(168, 1, 2, unused_key));
    const std::string far = "{\"T\":1,\"n\":\"" + std::string(3000, 'a') + "{\"T\":167}";
    uart(far.c_str());
    CHECK(bj::motion_emergency.latched() && last() == answer(167, 1, 1, 0) && cutState());
    keyedZero(text, sizeof(text), unused_key);
    uart(text);
    CHECK(!bj::motion_emergency.canDrive() && last() == answer(1, 0, 1, 0));
    const size_t replies = serial_lines.size();
    uart("{\"T\":1,\"L{\"T\":167}");
    CHECK(serial_lines.size() == replies + 1 && last() == answer(167, 1, 1, 0));
  }

  // A wheel command cut at each of its bytes, then a whole stop: taken at every cut.
  const char * cut_commands[] = {
    "{\"T\":1,\"L\":0.5,\"R\":0.5}",
    "{\"T\":13,\"X\":0.2,\"Z\":0.1,\"n\":\"a\\\"b\",\"v\":[1,{\"k\":2}]}",
  };
  for (const char * whole : cut_commands) {
    const std::string command = whole;
    int lost = 0;
    for (size_t cut = 1; cut < command.size(); cut++) {
      uart("{\"T\":167}");
      for (int pass = 0; pass < 300; pass++) { loopPass(); }
      uart("{\"T\":168}");
      keyedZero(text, sizeof(text), next_random - 1);
      uart(text);
      uart((command.substr(0, cut) + "{\"T\":167}").c_str());
      if (!bj::motion_emergency.latched() || setpointA != 0.0) { lost++; }
    }
    std::cout << "cut command of " << command.size() << " bytes: " << lost << " stops lost\n";
    CHECK(lost == 0);
  }

  // Nothing but a stop is taken from a damaged line: no wheel command, no other command.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  keyedZero(text, sizeof(text), next_random - 1);
  uart(text);
  uart("{\"T\":1,\"L\":0.5,\"R\":0.5}");
  other_commands.clear();
  {
    const size_t replies = serial_lines.size();
    const int stops_before = reference_stops;
    const char * no_commands[] = {
      "{\"T\":1,\"L{\"T\":1,\"L\":0.9,\"R\":0.9}",
      "x{\"T\":1,\"L\":0.9,\"R\":0.9}",
      "{\"T\":1,\"L\":0.{\"T\":11,\"L\":200,\"R\":200}",
      "{\"T\":1,\"L\":0.9,\"R\":0.9}{\"T\":16",
      "{\"T\":1,\"L\":0.9,\"R\":0.9}x",
      "{\"T\":1,\"L\":0.9,\"R\":0.9}{\"T\":1,\"L\":0.8,\"R\":0.8}",
      "x{\"T\":900}",
      "[{\"T\":900}",
      "{\"T\":1,\"x\":\"a{\"T\":0}",
    };
    for (const char * line : no_commands) {
      uart(line);
      CHECK(setpointA == static_cast<float>(0.5) && other_commands.empty());
      CHECK(serial_lines.size() == replies && reference_stops == stops_before);
      CHECK(bj::motion_emergency.canDrive());
    }
  }
  // No rearm from a damaged line.
  uart("{\"T\":167}");
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  {
    const size_t replies = serial_lines.size();
    uart("x{\"T\":168}");
    uart("{\"T\":168}{\"T\":16");
    uart("{\"T\":1,\"L{\"T\":168}");
    CHECK(bj::motion_emergency.latched() && serial_lines.size() == replies);
  }

  // Overflow is handled before LF. Exactly 4096 bytes plus LF are still accepted.
  {
    uart("{\"T\":167}");
    for (int pass = 0; pass < 300; pass++) { loopPass(); }
    uart("{\"T\":168}");
    keyedZero(text, sizeof(text), next_random - 1);
    uart(text);
    const std::string command = "{\"T\":1,\"L\":0.25,\"R\":0.25}";
    const std::string exact = command + std::string(4096 - command.size(), ' ');
    uart(exact.c_str());
    CHECK(bj::motion_emergency.canDrive() && setpointA == static_cast<float>(0.25));
    const char * overflow = "{\"T\":1024,\"err\":\"uart_line_too_long\",\"max\":4096}";
    const size_t replies = serial_lines.size();
    const std::string bad = "{\"T\":1,\"L\":0.75,\"R\":0.75}";
    serial_rx += bad + std::string(4097 - bad.size(), ' ');
    serialCtrl();
    CHECK(bj::motion_emergency.canDrive() && setpointA == static_cast<float>(0.25));
    CHECK(serial_lines.size() == replies + 1 && last() == overflow);
    uart("{\"T\":167}");
    CHECK(serial_lines.size() == replies + 1 && !bj::motion_emergency.latched());
    uart("{\"T\":167}");
    CHECK(last() == answer(167, 1, 1, 0) && cutState());
    for (int pass = 0; pass < 300; pass++) { loopPass(); }
    uart("{\"T\":168}");
    const uint32_t retained_key = next_random - 1;
    uart((std::string("{\"T\":167}") + std::string(4096, ' ')).c_str());
    CHECK(last() == overflow && !bj::motion_emergency.latched() &&
      !bj::motion_emergency.canDrive());
    keyedZero(text, sizeof(text), retained_key);
    uart(text);
    CHECK(bj::motion_emergency.canDrive() && last() == answer(1, 1, 0, 0));
    uart("{\"T\":167}");
    for (int pass = 0; pass < 300; pass++) { loopPass(); }
  }

  // A line that is whole: text in single quotes, a nested array and a line that is an
  // array give no stop, and the command of the line is carried out.
  uart("{\"T\":168}");
  keyedZero(text, sizeof(text), next_random - 1);
  uart(text);
  uart("{\"T\":1,\"L\":0.3,\"R\":0.3,\"m\":'{\"T\":167}'}");
  CHECK(bj::motion_emergency.canDrive() && setpointA == static_cast<float>(0.3));
  uart("{\"T\":1,\"L\":0.4,\"R\":0.4,\"m\":[{\"T\":167}],\"n\":\"}{\\\"T\\\":167}\"}");
  CHECK(bj::motion_emergency.canDrive() && setpointA == static_cast<float>(0.4));
  uart("{\"T\":1,\"L\":0.7,\"R\":0.7,\"a\":'}',\"m\":{\"T\":167}}");
  CHECK(bj::motion_emergency.canDrive() && setpointA == static_cast<float>(0.7));
  uart("[{\"T\":167}]");
  CHECK(bj::motion_emergency.canDrive() && !bj::motion_emergency.latched());
  uart(" [{\"T\":167}] ");
  CHECK(bj::motion_emergency.canDrive() && !bj::motion_emergency.latched());
  // Blanks around a whole command leave it whole, as a line that ends with CR and LF.
  uart(" \t{\"T\":1,\"L\":0.6,\"R\":0.6,\"m\":{\"T\":167}} \r");
  CHECK(bj::motion_emergency.canDrive() && setpointA == static_cast<float>(0.6));
  uart("{\"T\":167}");

  // The actual serial reader must scan by length even across a corrupted NUL byte.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  keyedZero(text, sizeof(text), next_random - 1);
  uart(text);
  const char corrupt[] = "{\"T\":1,\"L\":0.5,\"R\":0.5}\0{\"T\":167}{\n";
  serial_rx.append(corrupt, sizeof(corrupt) - 1);
  serialCtrl();
  CHECK(bj::motion_emergency.latched() && setpointA == 0.0 && cutState());
  CHECK(last() == answer(167, 1, 1, 0));

  // A stop posted during PWM settle takes priority over a not-yet-written keyed T11.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  const uint32_t settle_key = next_random - 1;
  snprintf(text, sizeof(text), "{\"T\":11,\"L\":40,\"R\":40,\"arm\":%" PRIu32 "}", settle_key);
  during_settle = [] {
    bj::radio_wheel_order.postStop(bj::RADIO_WHEEL_SWITCH | bj::RADIO_CUT_OUTPUT);
  };
  worst_drive = 0;
  uart(text);
  during_settle = nullptr;
  CHECK(worst_drive == 0 && cutState() && !bj::motion_emergency.canDrive());
  CHECK(last() == answer(11, 0, 2, 0));
  keyedZero(text, sizeof(text), settle_key);
  uart(text);
  CHECK(last() == answer(1, 1, 0, 0) && bj::motion_emergency.canDrive());
  uart("{\"T\":167}");

  // The same crossing in the drive pass: after a stop that left the latch released, the
  // pass settles the PWM before it writes; a radio stop posted in that wait comes first.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  keyedZero(text, sizeof(text), next_random - 1);
  uart(text);
  uart("{\"T\":1,\"L\":0.5,\"R\":0.5}");
  loopPass();
  CHECK(driven());
  bj::radio_wheel_order.postStop(bj::RADIO_WHEEL_SWITCH);
  bjRadioWheelStops();
  CHECK(!driven() && bj::wheel_drive_enabled);
  worst_drive = 0;
  during_settle = radioStopDuringStart;
  bjReferenceDrivePass();
  during_settle = nullptr;
  CHECK(worst_drive == 0 && !driven() && setpointA == 0.0 && !bj::wheel_drive_enabled);
  CHECK(!bj::radio_wheel_order.stopPending() && bj::motion_emergency.canDrive());
  for (int pass = 0; pass < 5; pass++) { loopPass(); }
  CHECK(worst_drive == 0 && !driven());
  uart("{\"T\":167}");

  // A PWM write that fails at a start: no start, latched again, the bridge cut.
  for (int pass = 0; pass < 300; pass++) { loopPass(); }
  uart("{\"T\":168}");
  const uint32_t fifth = next_random - 1;
  snprintf(text, sizeof(text), "{\"T\":11,\"L\":40,\"R\":40,\"arm\":%" PRIu32 "}", fifth);
  fail_zero_write = true;
  worst_drive = 0;
  uart(text);
  fail_zero_write = false;
  CHECK(last() == answer(11, 0, 1, 0) && bj::motion_emergency.latched() && cutState());
  CHECK(worst_drive == 0 && bj::emergency_flag);

  // FW-D-064 at its edges, with a PWM demand running. What an oversized frame must leave
  // as it was: the bridge inputs and every write to them, the demand, the watchdog, the
  // latch, the key, the other commands.
  {
    const char * too_long = "{\"T\":1024,\"err\":\"uart_line_too_long\",\"max\":4096}";
    const auto state = [&] {
      return std::make_tuple(
        pin_level, duty, bridge_writes, bjHeartBeat.calls, goal_calls, setpointA, setpointB,
        bj::motion_emergency.canDrive(), bj::motion_emergency.latched(),
        bj::wheel_drive_enabled, bj::emergency_flag, reference_stops, other_commands.size(),
        bj::radio_wheel_order.stopPending());
    };
    const auto padded = [](const std::string & command, size_t bytes, const char * end) {
      return command + std::string(bytes - command.size() - strlen(end), ' ') + end;
    };
    const auto pwm = [](int left) {
      return "{\"T\":11,\"L\":" + std::to_string(left) + ",\"R\":30}";
    };
    uart("{\"T\":167}");
    for (int pass = 0; pass < 300; pass++) { loopPass(); }
    uart("{\"T\":168}");
    keyedZero(text, sizeof(text), next_random - 1);
    uart(text);
    uart(pwm(50).c_str());
    CHECK(driven() && duty[PWMA] == 50);

    // 4095 and 4096 bytes before LF are taken, with LF alone and with CR before it.
    int left = 51;
    for (const char * end : {"", "\r"}) {
      for (size_t bytes : {4095u, 4096u}) {
        const unsigned watchdog = bjHeartBeat.calls;
        uart(padded(pwm(left), bytes, end).c_str());
        CHECK(duty[PWMA] == static_cast<uint32_t>(left) && bjHeartBeat.calls == watchdog + 1);
        left++;
      }
      // 4097 bytes: one line 1024 and nothing else, also when the frame holds a wheel
      // command, a stop and a rearm; CR is counted as a byte of the frame.
      for (const char * head : {"{\"T\":11,\"L\":200,\"R\":200}", "{\"T\":167}", "{\"T\":168}"}) {
        const auto before = state();
        const size_t replies = serial_lines.size();
        uart(padded(head, 4097, end).c_str());
        CHECK(serial_lines.size() == replies + 1 && last() == too_long);
        CHECK(state() == before && driven());
      }
    }

    // A line that comes in pieces, over several passes of the loop: taken at its LF only.
    {
      const std::string line = padded(pwm(70), 4096, "") + "\n";
      const auto before = state();
      const size_t replies = serial_lines.size();
      for (size_t from : {0u, 1u, 2000u, 4096u}) {
        const size_t to = from == 0 ? 1 : from == 1 ? 2000 : from == 2000 ? 4096 : line.size();
        CHECK(state() == before);
        serial_rx.append(line, from, to - from);
        serialCtrl();
      }
      CHECK(duty[PWMA] == 70 && serial_lines.size() == replies);
    }

    // An oversized frame in pieces: one line 1024, at the byte 4097, none after it; the
    // LF ends the discard and the line after it is a line as any other.
    {
      const auto before = state();
      const size_t replies = serial_lines.size();
      serial_rx += std::string(4096, 'a');
      serialCtrl();
      CHECK(serial_lines.size() == replies && state() == before);
      serial_rx += "{";
      serialCtrl();
      CHECK(serial_lines.size() == replies + 1 && last() == too_long);
      serial_rx += "\"T\":167}" + std::string(5000, 'b') + "{\"T\":11,\"L\":200,\"R\":200}";
      serialCtrl();
      serialCtrl();
      CHECK(serial_lines.size() == replies + 1 && state() == before);
      serial_rx += "\n" + pwm(71) + "\n";
      serialCtrl();
      CHECK(serial_lines.size() == replies + 1 && duty[PWMA] == 71);
    }

    // Three oversized frames and a good line in one pass: three lines 1024, then the line.
    {
      const size_t replies = serial_lines.size();
      const unsigned watchdog = bjHeartBeat.calls;
      serial_rx += std::string(4097, 'a') + "\n" + std::string(9000, 'b') + "\r\n" +
        padded("{\"T\":167}", 4097, "") + "\n" + pwm(72) + "\n";
      serialCtrl();
      CHECK(serial_lines.size() == replies + 3 && serial_lines[replies] == too_long);
      CHECK(serial_lines[replies + 1] == too_long && last() == too_long);
      CHECK(duty[PWMA] == 72 && bjHeartBeat.calls == watchdog + 1 && driven());
    }

    // A key that is out and not used: an oversized frame with a stop, a rearm and the
    // keyed start inside leaves it out; the stop on the next line is a stop, answered
    // with line 1023, and takes the key.
    uart("{\"T\":167}");
    for (int pass = 0; pass < 300; pass++) { loopPass(); }
    uart("{\"T\":168}");
    {
      const uint32_t key = next_random - 1;
      CHECK(last() == answer(168, 1, 2, key));
      keyedZero(text, sizeof(text), key);
      const auto before = state();
      const size_t replies = serial_lines.size();
      serial_rx += padded(std::string("{\"T\":167}{\"T\":168}") + text, 4097, "") + "\n";
      serialCtrl();
      CHECK(serial_lines.size() == replies + 1 && last() == too_long && state() == before);
      CHECK(cutState() && !bj::motion_emergency.latched() && !bj::motion_emergency.canDrive());
      serial_rx += padded(text, 4097, "\r") + "\n{\"T\":167}\n";
      serialCtrl();
      CHECK(serial_lines.size() == replies + 3 && serial_lines[replies + 1] == too_long);
      CHECK(last() == answer(167, 1, 1, 0) && bj::motion_emergency.latched() && cutState());
      uart(text);
      CHECK(last() == answer(1, 0, 1, 0) && !bj::motion_emergency.canDrive());
      // And the key kept through an overflow starts.
      for (int pass = 0; pass < 300; pass++) { loopPass(); }
      uart("{\"T\":168}");
      keyedZero(text, sizeof(text), next_random - 1);
      uart(std::string(4097, 'x').c_str());
      uart(text);
      CHECK(last() == answer(1, 1, 0, 0) && bj::motion_emergency.canDrive());
      uart("{\"T\":167}");
    }
  }

  std::cout << "emergency glue: " << checks << " checks, " << failed << " failed\n";
  return failed == 0 ? 0 : 1;
}
"""


def between(text: str, first: str, last: str) -> str:
    """Return the part of a file from one marker to the next one, the first included."""
    start = text.index(first)
    return text[start:text.index(last, start)]


def main() -> int:
    """Cut the functions from the sketch, compile them with the stand-ins and run."""
    firmware = Path(__file__).resolve().parents[2] / 'firmware' / 'ROS_Driver'
    blackjack = (firmware / 'bj_blackjack.hpp').read_text(encoding='ascii')
    movement = (firmware / 'movtion_module.h').read_text(encoding='ascii')
    uart = (firmware / 'uart_ctrl.h').read_text(encoding='ascii')
    bridge = between(movement, 'void switchEmergencyStop(){', 'void switchPortCtrlA')
    writers = between(movement, 'void leftCtrl(float pwmInputA){', 'void setGoalSpeed')
    handler = between(uart, 'void jsonCmdReceiveHandler(){', '\tcase CMD_SET_MOTOR_PID:')
    handler += '\tdefault: bjHandleCommand(cmdType); break;\n\t}\n}\n'
    serial = uart[uart.index('void serialCtrl() {'):]
    sketch = (firmware / 'ROS_Driver.ino').read_text(encoding='ascii', errors='replace')
    setup_ok = re.search(r'movtionPinInit\(\);\s*\n\s*bjMotionEmergencyBoot\(\);', sketch)
    print('setup: the boot latch follows the pin initialisation: '
          + ('1 check, 0 failed' if setup_ok else '1 check, 1 failed'))
    wheels = between(
        blackjack, 'static bool bjCutMotionBridge()', 'BjMissionScope::BjMissionScope()')
    dispatch = between(
        blackjack, 'void bjMotionEmergencyBoot()', 'bool bjRadioMaintenanceBlocked'
    )
    source = PRELUDE + bridge + writers + PID + wheels + dispatch + handler + serial + MAIN
    with tempfile.TemporaryDirectory() as scratch:
        (Path(scratch) / 'glue.cpp').write_text(source, encoding='ascii')
        compiler = os.environ.get('CXX', 'c++')
        built = subprocess.run(
            [compiler, '-std=c++17', '-Wall', '-Wextra', '-Wno-unused-function',
             '-Wno-unused-variable', '-I', str(firmware), 'glue.cpp', '-o', 'glue'], cwd=scratch)
        if built.returncode != 0:
            print('emergency glue: did not build')
            return 1
        ran = subprocess.run(['./glue'], cwd=scratch).returncode
        return 0 if ran == 0 and setup_ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
