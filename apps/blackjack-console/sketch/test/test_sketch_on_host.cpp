// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief The whole sketch on a host: its three machines, a stand-in for the hardware.
/**
 * The sketch file itself is compiled here, with setup() and loop(). The test
 * plays Linux on the Bridge and the rover base on the serial port, and moves
 * the clock one millisecond per pass of loop().
 */

#include <string>
#include <vector>

#include "../sketch.ino"  // NOLINT(build/include) the unit under test
#include "bj_test.hpp"

namespace
{

const char ZERO[] = "{\"T\":13,\"X\":0.000,\"Z\":0.000}";
bool g_started = false;

/// Run loop() for some milliseconds; Linux sends alive at 5 Hz when asked.
void run(uint32_t milliseconds, bool alive)
{
  for (uint32_t i = 0; i < milliseconds; i++) {
    host::now_ms++;
    if (alive && host::now_ms % 200U == 0U) {
      Bridge.call("bj_mcu_cmd", "alive");
    }
    loop();
  }
}

/// Start the sketch once, then bring it to normal work for every test:
/// stop latch released, watchdog closed, base at rest, records empty.
void fresh()
{
  if (!g_started) {
    g_started = true;
    setup();
  }
  Bridge.call("bj_mcu_cmd", "emergency off");
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0,\"Z\":0}");
  run(600, true);
  Serial1.to_base.clear();
  Bridge.sent.clear();
}

/// \return the lines the sketch wrote to the base since the last clear.
std::vector<std::string> linesToBase()
{
  std::vector<std::string> lines;
  std::string line;
  for (char c : Serial1.to_base) {
    if (c == '\n') {
      lines.push_back(line);
      line.clear();
    } else {
      line += c;
    }
  }
  return lines;
}

int countToBase(const char * wanted)
{
  int count = 0;
  for (const std::string & line : linesToBase()) {
    count += line == wanted ? 1 : 0;
  }
  return count;
}

/// \return the last status line sent to Linux, or an empty text.
std::string lastStatus()
{
  std::string status;
  for (const auto & sent : Bridge.sent) {
    if (sent.first == "bj_mcu_status" && sent.second.find("\"fw\"") != std::string::npos) {
      status = sent.second;
    }
  }
  return status;
}

bool has(const std::string & text, const char * part)
{
  return text.find(part) != std::string::npos;
}

}  // namespace

// REQ: BJ-SRS-SAF-016
BJ_TEST(after_a_reset_zero_speed_is_the_first_line_to_the_base)
{
  // This test runs first: the sketch has just started and Linux is silent.
  g_started = true;
  setup();
  EXPECT(Bridge.begun);
  Bridge.call("bj_uart_tx", "{\"T\":131,\"cmd\":1}");  // Linux is quick: a line at once
  run(1200, false);
  const std::vector<std::string> lines = linesToBase();
  EXPECT(lines.size() >= 3U);
  EXPECT(!lines.empty() && lines[0] == ZERO);
  EXPECT(countToBase(ZERO) == 3);  // at start, then every 0.5 s: no alive yet
  EXPECT(has(lastStatus(), "\"wd\":1"));
  EXPECT(has(lastStatus(), "\"wdtrips\":0"));
  EXPECT(has(lastStatus(), "\"fw\":\"0.6.2\""));
}

// REQ: BJ-SRS-SAF-018 BJ-SRS-SAF-008
BJ_TEST(with_alive_messages_a_velocity_line_reaches_the_base_inside_the_limits)
{
  fresh();
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0.2,\"Z\":-0.5}");
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":7,\"Z\":7}");
  Bridge.call("bj_uart_tx", "{\"T\":1,\"L\":0.5,\"R\":0.5}");
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0,\"Z\":0}");
  run(100, true);
  const std::vector<std::string> lines = linesToBase();
  EXPECT(lines.size() == 3U);
  EXPECT(lines.size() == 3U && lines[0] == "{\"T\":13,\"X\":0.200,\"Z\":-0.500}");
  EXPECT(lines.size() == 3U && lines[1] == "{\"T\":13,\"X\":0.500,\"Z\":5.800}");
  EXPECT(lines.size() == 3U && lines[2] == ZERO);
  run(1000, true);
  EXPECT(has(lastStatus(), "\"wd\":0"));
  EXPECT(has(lastStatus(), "\"limited\":1"));
  EXPECT(has(lastStatus(), "\"notrel\":"));
}

// REQ: BJ-SRS-SAF-009 BJ-SRS-SAF-021 BJ-SRS-DIA-005
BJ_TEST(without_alive_the_watchdog_trips_and_the_status_tells_it)
{
  fresh();
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0.3,\"Z\":0}");
  run(100, true);
  Serial1.to_base.clear();
  run(2400, false);  // Linux stops: last alive at most 200 ms before
  EXPECT(countToBase(ZERO) >= 3);
  EXPECT(countToBase(ZERO) <= 4);
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0.3,\"Z\":0}");
  run(50, false);
  EXPECT(countToBase("{\"T\":13,\"X\":0.300,\"Z\":0.000}") == 0);
  EXPECT(has(lastStatus(), "\"wd\":1"));
  EXPECT(has(lastStatus(), "\"wdtrips\":1"));
  bool logged = false;
  for (const auto & sent : Bridge.sent) {
    logged = logged || has(sent.second, "watchdog tripped");
  }
  EXPECT(logged);
  run(400, true);  // Linux is back
  Serial1.to_base.clear();
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0.3,\"Z\":0}");
  run(50, true);
  EXPECT(countToBase("{\"T\":13,\"X\":0.300,\"Z\":0.000}") == 1);
}

// REQ: BJ-SRS-SAF-005 BJ-SRS-SAF-006 BJ-SRS-SAF-010
BJ_TEST(the_stop_latch_blocks_motion_until_its_release)
{
  fresh();
  Bridge.call("bj_mcu_cmd", "emergency on");
  run(20, true);
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0.3,\"Z\":0}");
  Bridge.call("bj_uart_tx", "{\"T\":0}");
  Bridge.call("bj_uart_tx", "{\"T\":130}");
  Bridge.call("bj_uart_tx", "{\"T\":999}");
  run(1100, true);
  const std::vector<std::string> lines = linesToBase();
  EXPECT(lines.size() == 2U);
  EXPECT(lines.size() == 2U && lines[0] == "{\"T\":0}");
  EXPECT(lines.size() == 2U && lines[1] == "{\"T\":999}");
  EXPECT(has(lastStatus(), "\"em\":1"));
  Bridge.call("bj_mcu_cmd", "emergency off");
  run(20, true);
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0.3,\"Z\":0}");
  run(50, true);
  EXPECT(countToBase("{\"T\":13,\"X\":0.300,\"Z\":0.000}") == 1);
  run(1000, true);
  EXPECT(has(lastStatus(), "\"em\":0"));
}

// REQ: BJ-SRS-SAF-019
BJ_TEST(a_motion_line_not_renewed_ends_in_zero_speed_with_linux_alive)
{
  fresh();
  Bridge.call("bj_uart_tx", "{\"T\":13,\"X\":0.3,\"Z\":0}");
  run(900, true);
  EXPECT(countToBase(ZERO) == 0);
  run(200, true);
  EXPECT(countToBase(ZERO) == 1);
  run(2000, true);
  EXPECT(countToBase(ZERO) == 1);
  EXPECT(has(lastStatus(), "\"wd\":0"));
}

// REQ: BJ-SRS-LNK-009
BJ_TEST(a_line_of_the_base_reaches_linux_and_is_counted)
{
  fresh();
  Serial1.from_base = "{\"T\":1001,\"L\":0,\"R\":0}\nhalf a li";
  run(50, true);
  int forwarded = 0;
  for (const auto & sent : Bridge.sent) {
    if (sent.first == "bj_uart_rx") {
      forwarded++;
      EXPECT(sent.second == "{\"T\":1001,\"L\":0,\"R\":0}");
    }
  }
  EXPECT(forwarded == 1);
  run(1000, true);
  EXPECT(has(lastStatus(), "\"rx\":1,"));
}

// REQ: BJ-SRS-SAF-008 BJ-SRS-SAF-015
BJ_TEST(alive_messages_do_not_ask_for_a_status_line_each)
{
  fresh();
  run(3000, true);  // fifteen alive messages
  int status_lines = 0;
  for (const auto & sent : Bridge.sent) {
    status_lines += has(sent.second, "\"fw\"") ? 1 : 0;
  }
  EXPECT(status_lines >= 7);  // one every 0.4 s
  EXPECT(status_lines <= 8);
}

// REQ: BJ-SRS-MCU-003
BJ_TEST(with_the_stop_latch_set_the_whole_matrix_blinks_at_2_hz_whatever_the_animation)
{
  const uint32_t leds = 104U;
  const uint32_t full = leds * bj::MatrixShow::MAX_BRIGHTNESS;
  for (const char * animation : {"anim scan", "anim rain", "anim off"}) {
    fresh();
    Bridge.call("bj_mcu_cmd", "bright 7");
    Bridge.call("bj_mcu_cmd", animation);
    run(300, true);
    Bridge.call("bj_mcu_cmd", "emergency on");
    run(100, true);
    host::drawn.clear();
    Bridge.call("bj_mcu_cmd", "anim radar");  // a new choice does not end the blinking
    run(2000, true);
    // 2 Hz: the matrix changes every 250 ms, 8 changes in 2 s.
    EXPECT(host::drawn.size() >= 7U);
    EXPECT(host::drawn.size() <= 9U);
    for (size_t i = 0; i < host::drawn.size(); i++) {
      const host::DrawnFrame & frame = host::drawn[i];
      EXPECT(frame.lowest == frame.highest);          // the matrix as a whole
      EXPECT(frame.sum == 0U || frame.sum == full);   // dark, or full
      if (i > 0U) {
        EXPECT(frame.sum != host::drawn[i - 1U].sum);  // it alternates
        EXPECT(frame.at_ms - host::drawn[i - 1U].at_ms == 250U);
      }
    }
  }
}

// REQ: BJ-SRS-MCU-004
BJ_TEST(pulse_breathes_between_40_and_100_percent_in_64_steps_per_level_a_frame_every_20_ms)
{
  const uint32_t leds = 104U;
  const uint32_t brightness = 7U;
  fresh();
  Bridge.call("bj_mcu_cmd", "bright 7");
  Bridge.call("bj_mcu_cmd", "anim pulse");
  run(200, true);
  host::drawn.clear();
  // Twenty breaths of 3 s. After each one the clock skips 1 ms, so that the
  // frames, one every 20 ms, fall on every phase of the breath in turn.
  std::vector<bool> seen(leds * brightness + 1U, false);
  uint32_t lowest = leds * brightness;
  uint32_t highest = 0U;
  for (int breath = 0; breath < 20; breath++) {
    const size_t first = host::drawn.size();
    run(3000, true);
    for (size_t i = first; i < host::drawn.size(); i++) {
      const host::DrawnFrame & frame = host::drawn[i];
      EXPECT(frame.highest - frame.lowest <= 1);  // two neighbouring levels at most
      EXPECT(frame.highest <= brightness);
      if (i > first) {
        EXPECT(frame.at_ms - host::drawn[i - 1U].at_ms <= 20U);
      }
      seen[frame.sum] = true;
      lowest = frame.sum < lowest ? frame.sum : lowest;
      highest = frame.sum > highest ? frame.sum : highest;
    }
    EXPECT(host::drawn.size() - first >= 149U);  // 150 frames in 3 s
    host::now_ms++;
  }
  // 40 % and 100 % of the selected brightness, as the mean level of the matrix.
  EXPECT(highest == leds * brightness);
  EXPECT(lowest * 100U >= leds * brightness * 39U);
  EXPECT(lowest * 100U <= leds * brightness * 41U);
  // Between two levels of the driver, here 4 and 5: at least 64 different frames.
  int steps = 0;
  for (uint32_t sum = leds * 4U; sum < leds * 5U; sum++) {
    steps += seen[sum] ? 1 : 0;
  }
  EXPECT(steps >= 64);
}

int main()
{
  return bj_test::runAll();
}
