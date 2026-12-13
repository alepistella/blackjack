// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Host tests of the logic of the Blackjack additions (BJ-FTP-001,
/// chapter 5).
/**
 * Built with the host compiler, no hardware. Every test names the
 * requirements of BJ-FRS-001 it verifies with a comment "REQ:". The program
 * prints one line per test and returns the number of failed checks.
 */

#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

#include "bj_logic.hpp"

namespace
{

int failures = 0;
int checks = 0;

void check(bool condition, const char * test, const char * what)
{
  checks++;
  if (!condition) {
    failures++;
    std::printf("FAILED %s: %s\n", test, what);
  }
}

bool near(double a, double b, double tolerance)
{
  return std::fabs(a - b) <= tolerance;
}

constexpr double M_PER_COUNT = 3.14159265359 * 0.0800 / 660.0;
constexpr double M_PER_MARK = 2.0 * M_PER_COUNT;
constexpr uint32_t TICK_HZ = 80000000U;

// REQ: SAF-001 SAF-002
void ft_h01_timeout()
{
  const char * t = "FT-H01";
  for (int number = -3; number <= 1100; number++) {
    const bool expected = number == 1 || number == 11 || number == 13;
    if (bj::HeartBeat::renews(number) != expected) {
      check(false, t, "a command other than 1, 11, 13 renews, or one of them does not");
    }
  }
  check(bj::HeartBeat::renews(13), t, "command 13 renews the time-out");
  bj::HeartBeat beat;
  check(beat.delay() == 3000, t, "delay is 3000 ms at start");
  beat.renew(1000);
  check(!beat.poll(3999), t, "not tripped before the delay");
  check(!beat.poll(4000), t, "not tripped at exactly the delay, as the reference");
  check(beat.poll(4001), t, "tripped after the delay");
  check(!beat.poll(9000), t, "tripped once only");
  beat.renew(10000);
  check(!beat.poll(12000), t, "renewed: not tripped");
  check(beat.poll(13001), t, "tripped again after a renewal");
  beat.setDelay(500);
  beat.renew(20000);
  check(!beat.poll(20500), t, "delay changed by command 136: not yet");
  check(beat.poll(20501), t, "delay changed by command 136: tripped");
  bj::HeartBeat wrap;
  wrap.renew(0xFFFFFF00U);
  check(!wrap.poll(0x00000100U), t, "no false trip when the millisecond clock wraps");
  check(wrap.poll(0x00000100U + 3000U), t, "trips after the wrap");
}

// REQ: SAF-004 SAF-005 SPD-004 CMP-004
void ft_h02_input_select()
{
  const char * t = "FT-H02";
  bj::InputSelect select;
  check(select.input() == bj::INPUT_REFERENCE, t, "reference input at start");
  check(!select.request(1, false), t, "refused while not at rest");
  check(select.input() == bj::INPUT_REFERENCE, t, "a refused request changes nothing");
  check(select.request(1, true), t, "windowed accepted at rest");
  check(select.input() == bj::INPUT_WINDOWED, t, "input is windowed");
  check(select.request(2, true), t, "period-based accepted at rest");
  check(!select.request(0, false), t, "back to reference refused while moving");
  check(select.input() == bj::INPUT_PERIOD, t, "still period-based");
  check(select.request(0, true), t, "back to reference at rest");
  check(select.request(3, true), t, "input with the map accepted at rest");
  check(select.input() == bj::INPUT_MAPPED, t, "input is the one with the map");
  check(!select.request(1, false), t, "leaving the input with the map refused while moving");
  check(select.request(0, true), t, "back to reference from the input with the map");
  check(!select.request(4, true) && !select.request(-1, true), t, "values outside 0 to 3 refused");
  char line[64];
  check(bj::formatInputAnswer(line, sizeof(line), false, 2) > 0, t, "answer written");
  check(std::string(line) == "{\"T\":1013,\"cmd\":151,\"ok\":0,\"reg\":2}", t, "text of a refusal");
  bj::formatInputAnswer(line, sizeof(line), true, 1);
  check(
    std::string(line) == "{\"T\":1013,\"cmd\":151,\"ok\":1,\"reg\":1}", t, "text of an acceptance");
}

// REQ: SPD-001 SPD-002 SPD-008
void ft_h03_windowed_speed()
{
  const char * t = "FT-H03";
  bj::SpeedWindow window;
  window.close(1000, 5000000, M_PER_COUNT);
  check(window.speed() == 0.0, t, "zero before the second close");
  // 0.15 m/s for 75 ms: 0.01125 m, 29.54 counts; 30 counts in a window measured
  // as 76 ms.
  window.close(1030, 5076000, M_PER_COUNT);
  check(near(window.speed(), 30 * M_PER_COUNT / 0.076, 1e-12), t, "speed uses the measured length");
  window.close(1000, 5151000, M_PER_COUNT);
  check(near(window.speed(), -30 * M_PER_COUNT / 0.075, 1e-12), t, "sign follows the counts");
  window.close(1000, 5226000, M_PER_COUNT);
  check(window.speed() == 0.0, t, "zero with no counts");
  // Sum of the windows is the count: every count enters one window only.
  bj::SpeedWindow sum;
  int64_t count = 0;
  int64_t now = 0;
  double travelled = 0.0;
  sum.close(count, now, M_PER_COUNT);
  const int steps[] = {7, 0, 13, 29, 30, 31, -4, 0, 55};
  for (int step : steps) {
    count += step;
    now += 75000 + (step % 3) * 1000;
    const int64_t before = now;
    sum.close(count, now, M_PER_COUNT);
    travelled += sum.speed() * (before - (before - (75000 + (step % 3) * 1000))) * 1e-6;
  }
  check(near(travelled, count * M_PER_COUNT, 1e-9), t, "windows share their boundary");
  bj::PeriodClock clock(bj::WINDOW_MS);
  check(!clock.due(100), t, "clock starts at the first call");
  check(!clock.due(174), t, "not due at 74 ms");
  check(clock.due(175), t, "due at 75 ms");
  check(!clock.due(176), t, "not due again at once");
  check(clock.due(251), t, "next period counted from the last close");
}

// REQ: SPD-005 SPD-006 SPD-007
void ft_h04_regulator()
{
  const char * t = "FT-H04";
  check(bj::REFERENCE_REGULATOR_MS == 100, t, "reference period is 100 ms");
  check(bj::WINDOW_MS == 75, t, "period with a new input is 75 ms");
  // The law of the library of the reference, written out for one step at 100
  // ms.
  bj::Regulator reference_period;
  reference_period.reset(0.0);
  const double out = reference_period.compute(0.15, 0.0, 0.100);
  check(near(out, 20.0 * 0.15 + 2000.0 * 0.100 * 0.15, 1e-9), t, "one step equals the library law");
  // Same gains at 75 ms: the integral grows with the real time, not with the
  // number of steps.
  bj::Regulator slow;
  bj::Regulator fast;
  slow.setGains(0.0, 2000.0, 0.0);
  fast.setGains(0.0, 2000.0, 0.0);
  slow.reset(0.0);
  fast.reset(0.0);
  double slow_out = 0.0;
  double fast_out = 0.0;
  for (int i = 0; i < 3; i++) {
    slow_out = slow.compute(0.1, 0.05, 0.100);
  }
  for (int i = 0; i < 4; i++) {
    fast_out = fast.compute(0.1, 0.05, 0.075);
  }
  check(near(slow_out, fast_out, 1e-9), t, "integral over 300 ms is the same at both periods");
  bj::Regulator limited;
  limited.reset(0.0);
  for (int i = 0; i < 200; i++) {
    limited.compute(2.0, 0.0, 0.075);
  }
  check(limited.output() == 255.0, t, "output limited to 255");
  for (int i = 0; i < 400; i++) {
    limited.compute(-2.0, 0.0, 0.075);
  }
  check(limited.output() == -255.0, t, "output limited to -255 and the sum does not wind up");
  limited.reset(0.0);
  check(limited.output() == 0.0, t, "reset clears the output");
  check(near(limited.compute(0.0, 0.0, 0.075), 0.0, 1e-12), t, "no output at rest after a reset");
  // The output applied to the driver (EXT-009): the two rules of the reference,
  // then a whole number.
  check(bj::appliedOutput(22.9, 23.0, false) == 0, t, "below the threshold nothing is applied");
  check(bj::appliedOutput(-22.9, 23.0, false) == 0, t, "below the threshold, backwards too");
  check(bj::appliedOutput(23.0, 23.0, false) == 23, t, "at the threshold the output is applied");
  check(bj::appliedOutput(40.6, 23.0, false) == 41, t, "rounded to the nearest whole number");
  check(bj::appliedOutput(-40.6, 23.0, false) == -41, t, "rounded backwards too");
  check(bj::appliedOutput(255.0, 23.0, false) == 255, t, "the limit is applied whole");
  check(bj::appliedOutput(120.0, 23.0, true) == 0, t, "at rest with a set-point of zero: nothing");
  bj::Regulator derivative;
  derivative.setGains(0.0, 0.0, 1.5);
  derivative.reset(0.0);
  check(
    near(derivative.compute(0.0, 0.3, 0.075), -1.5 / 0.075 * 0.3, 1e-9), t,
    "derivative on the input");
  const double held = derivative.output();
  check(derivative.compute(0.0, 0.6, 0.0) == held, t, "a period of zero changes nothing");
  derivative.setGains(-1.0, 1.0, 1.0);
  check(
    near(derivative.compute(0.0, 0.3, 0.075), 0.0, 1e-9), t,
    "negative gains are refused, as the library");
}

// REQ: CAP-004 CAP-005 CAP-006
void ft_h05_period_speed()
{
  const char * t = "FT-H05";
  bj::PeriodSpeed speed;
  // A mark every 5 ms, two counts apart: 0.7616 mm / 5 ms = 0.1523 m/s.
  const uint32_t period_ticks = TICK_HZ / 200;
  uint32_t ticks = 4000000000U;  // close to the wrap of the 32 bit clock
  int64_t mark_us = 1000000;
  int64_t marks = 100;
  speed.close(marks, ticks, mark_us, mark_us + 1000, M_PER_COUNT, TICK_HZ);
  check(speed.speed() == 0.0, t, "zero at the first close");
  for (int window = 0; window < 6; window++) {
    marks += 30;
    ticks += 15 * period_ticks;  // wraps in this loop
    mark_us += 75000;
    speed.close(marks, ticks, mark_us, mark_us + 2000, M_PER_COUNT, TICK_HZ);
    check(near(speed.speed(), M_PER_MARK / 0.005, 1e-9), t, "constant speed, also across the wrap");
  }
  // Reversal.
  marks -= 30;
  ticks += 15 * period_ticks;
  mark_us += 75000;
  speed.close(marks, ticks, mark_us, mark_us + 2000, M_PER_COUNT, TICK_HZ);
  check(near(speed.speed(), -M_PER_MARK / 0.005, 1e-9), t, "negative when the count goes down");
  // Marks that stop: the speed is bound by the time since the last mark, then
  // zero.
  int64_t now = mark_us + 75000;
  speed.close(marks, ticks, mark_us, now, M_PER_COUNT, TICK_HZ);
  check(near(speed.speed(), -M_PER_MARK / 0.075, 1e-9), t, "bound after 75 ms with no mark");
  now = mark_us + 150000;
  speed.close(marks, ticks, mark_us, now, M_PER_COUNT, TICK_HZ);
  check(near(speed.speed(), -M_PER_MARK / 0.150, 1e-9), t, "bound falls with the time");
  now = mark_us + 499000;
  speed.close(marks, ticks, mark_us, now, M_PER_COUNT, TICK_HZ);
  check(speed.speed() < 0.0, t, "not yet zero at 499 ms");
  now = mark_us + 500000;
  speed.close(marks, ticks, mark_us, now, M_PER_COUNT, TICK_HZ);
  check(speed.speed() == 0.0, t, "zero at 500 ms with no mark");
  // A slow speed is not raised by the bound.
  bj::PeriodSpeed slow;
  slow.close(0, 0, 0, 1000, M_PER_COUNT, TICK_HZ);
  slow.close(2, TICK_HZ / 10, 100000, 150000, M_PER_COUNT, TICK_HZ);
  const double one_mark = slow.speed();
  check(near(one_mark, M_PER_MARK / 0.1, 1e-9), t, "one mark in 100 ms");
  slow.close(2, TICK_HZ / 10, 100000, 160000, M_PER_COUNT, TICK_HZ);
  check(slow.speed() == one_mark, t, "the bound never raises the speed");
  // Marks forward and back with no net travel.
  bj::PeriodSpeed back;
  back.close(10, 1000, 1000, 2000, M_PER_COUNT, TICK_HZ);
  back.close(14, 400000, 6000, 80000, M_PER_COUNT, TICK_HZ);
  back.close(14, 900000, 12000, 155000, M_PER_COUNT, TICK_HZ);
  check(back.speed() == 0.0, t, "zero when marks came and went back");
  // After a long rest the board time is used: the capture clock has wrapped.
  bj::PeriodSpeed rested;
  rested.close(0, 123, 0, 1000, M_PER_COUNT, TICK_HZ);
  rested.close(2, 456, 60000000, 60001000, M_PER_COUNT, TICK_HZ);
  check(
    near(rested.speed(), M_PER_MARK / 60.0, 1e-12), t, "long span measured with the board time");
}

// REQ: CAP-008
void ft_h06_capture_check()
{
  const char * t = "FT-H06";
  bj::CaptureCheck same;
  int64_t captured = 0;
  int64_t counts = 7;  // any constant offset between the two counters
  same.compare(captured, counts);
  for (int i = 0; i < 1000; i++) {
    const int step = (i % 7) - 2;
    captured += step;
    counts += step;
    same.compare(captured, counts);
  }
  check(same.differences() == 0, t, "no difference while both follow the motion");
  same.compare(captured + 1, counts);  // an edge between the two readings
  check(same.differences() == 0, t, "one count of difference is not an error");
  same.compare(captured + 3, counts);
  same.compare(captured, counts);
  check(same.differences() == 0, t, "a difference seen once and gone is not counted");
  bj::CaptureCheck stopped;
  stopped.compare(0, 0);
  for (int i = 1; i <= 10; i++) {
    stopped.compare(0,
                    20 * i);  // the capture gives nothing while the counts go on
  }
  check(stopped.differences() == 5, t, "a capture that stops is counted at every second close");
  bj::CaptureCheck missed;
  missed.compare(0, 0);
  missed.compare(20, 20);
  missed.compare(38, 40);  // two counts missed
  check(missed.differences() == 0, t, "a difference is not counted at its first sight");
  missed.compare(58, 60);
  check(missed.differences() == 1, t, "missed counts that stay are counted");
  missed.compare(78, 80);
  check(missed.differences() == 1, t, "counted once: the new difference is the reference");
  missed.compare(102, 100);  // four counts too many
  missed.compare(122, 120);
  check(missed.differences() == 2, t, "doubled counts are counted");
}

// REQ: EXT-002 EXT-003 EXT-004 EXT-006 EXT-008 EXT-009 SPD-003 CAP-003 CAP-007
// PWR-006 PWR-008
void ft_h07_extended_line()
{
  const char * t = "FT-H07";
  bj::ExtendedLine line = {};
  line.n = 123456;
  line.t_us = 6172800000LL;
  line.count_left = -123456;
  line.count_right = 123456;
  line.windowed_left = 0.1502;
  line.windowed_right = 0.1498;
  line.period_left = 0.1501;
  line.period_right = 0.1499;
  line.edge_ticks_left = 1234567890U;
  line.edge_ticks_right = 1234567891U;
  line.edges_left = 61728;
  line.edges_right = 61728;
  line.mv = 12034;
  line.ma = 1234;
  line.mah = 123.45;
  line.mwh = 1485.67;
  line.at_limit = 0;
  line.input = 1;
  line.output_left = 41;
  line.output_right = -41;
  char text[320];
  const int length = bj::formatExtendedLine(text, sizeof(text), line);
  const char * expected =
    "{\"T\":1010,\"n\":123456,\"t\":6172800000,\"cl\":-"
    "123456,\"cr\":123456,\"wl\":0.1502,"
    "\"wr\":0.1498,\"pl\":0.1501,\"pr\":0.1499,\"el\":"
    "1234567890,\"er\":1234567891,\"nl\":61728,"
    "\"nr\":61728,\"mv\":12034,\"ma\":1234,\"mah\":123.45,"
    "\"mwh\":1485.67,\"ovf\":0,\"reg\":1,"
    "\"ol\":41,"
    "\"or\":-41}";
  check(std::string(text) == expected, t, "the example of BJ-FIC-001 6.2, field by field");
  check(length == static_cast<int>(std::strlen(expected)), t, "length returned");
  check(length + 2 == 246, t, "the example is 246 bytes with its two end characters");
  // Largest values of the ranges of BJ-FIC-001: the byte budget of EXT-007.
  bj::ExtendedLine largest = {};
  largest.n = 9999999;
  largest.t_us = 86400000000LL;
  largest.count_left = largest.count_right = -99999999;
  largest.windowed_left = largest.windowed_right = -2.0;
  largest.period_left = largest.period_right = -2.0;
  largest.edge_ticks_left = largest.edge_ticks_right = 4294967295U;
  largest.edges_left = largest.edges_right = -49999999;
  largest.mv = 16000;
  largest.ma = -32000;
  largest.mah = 99999.99;
  largest.mwh = 999999.99;
  largest.at_limit = 99;
  largest.input = 2;
  largest.output_left = largest.output_right = -255;
  const int longest = bj::formatExtendedLine(text, sizeof(text), largest) + 2;
  check(longest == 275, t, "the longest line is 275 bytes");
  check(
    (longest + 159) * 20 <= bj::FEEDBACK_BYTES_PER_SECOND, t,
    "EXT-007: with the longest line 1001, within the budget of the feedback");
  check(bj::FEEDBACK_BYTES_PER_SECOND == 8700, t, "EXT-007: the budget is 8700 bytes per second");
  char small[64];
  check(
    bj::formatExtendedLine(small, sizeof(small), largest) < 0, t, "a buffer too small is reported");
  // The time is a 64 bit whole number: more than 32 bits of microseconds.
  largest.t_us = 5000000000LL;
  bj::formatExtendedLine(text, sizeof(text), largest);
  check(std::strstr(text, "\"t\":5000000000,") != nullptr, t, "time beyond 32 bits written whole");
}

// REQ: PWR-002 PWR-004 PWR-005 PWR-007 PWR-009
void ft_h10_consumption()
{
  const char * t = "FT-H10";
  check(bj::WINDOW_MS == 75, t, "readings every 75 ms");
  check(bj::EnergyMeter::currentMa(1234) == 1234, t, "10 microvolts on 0.010 ohm is 1 mA");
  check(bj::EnergyMeter::currentMa(-250) == -250, t, "negative current");
  check(
    bj::EnergyMeter::busMv(static_cast<uint16_t>((3000 << 3) | 0x2)) == 12000, t,
    "bus: 4 mV per unit, flags dropped");
  check(
    bj::EnergyMeter::supplyMv(static_cast<uint16_t>(3000 << 3), 1234) == 12012, t,
    "supply is bus plus shunt");
  check(
    bj::EnergyMeter::atLimit(32000) && bj::EnergyMeter::atLimit(-32000), t, "limit of the range");
  check(!bj::EnergyMeter::atLimit(31999), t, "under the limit");
  bj::EnergyMeter meter;
  check(!meter.hasReading(), t, "no reading at start");
  const uint16_t bus = static_cast<uint16_t>(3000 << 3);  // 12.000 V
  meter.add(bus, 1000, 0);
  check(meter.mah() == 0.0 && meter.mwh() == 0.0, t, "the first reading only starts the time");
  // 1 A for one hour in readings of 75 ms: 1000 mAh; supply 12.010 V: 12010
  // mWh.
  int64_t now = 0;
  for (int i = 0; i < 48000; i++) {
    now += 75000;
    meter.add(bus, 1000, now);
  }
  check(near(meter.mah(), 1000.0, 1e-6), t, "1 A for 1 h is 1000 mAh");
  check(near(meter.mwh(), 12010.0, 1e-5), t, "energy is current times supply voltage");
  // A late reading: the sum uses the measured time.
  bj::EnergyMeter late;
  late.add(bus, 2000, 0);
  late.add(bus, 2000, 75000);
  late.add(bus, 2000, 75000 + 300000);
  check(near(late.mah(), 2000.0 * 0.375 / 3600.0, 1e-12), t, "a late reading counts its real time");
  late.add(bus, 32000, 75000 + 375000);
  late.add(bus, -32000, 75000 + 450000);
  check(late.atLimitCount() == 2, t, "readings at the limit counted");
  check(late.mv() == 12000 - 320 && late.ma() == -32000, t, "last reading kept");
}

// REQ: DSP-002 DSP-003 DSP-004 DSP-005 DSP-007 DSP-019
void ft_h11_screens()
{
  const char * t = "FT-H11";
  bj::ScreenTurn turn;
  check(turn.poll(1000), t, "the wordmark is drawn at the first call");
  check(turn.screen() == bj::ScreenTurn::WORDMARK_AT_START, t, "wordmark at start");
  check(!turn.poll(5999), t, "wordmark stays 5 s");
  check(turn.poll(6000) && turn.screen() == bj::ScreenTurn::SCREEN_1, t, "then screen 1");
  check(!turn.poll(10999), t, "screen 1 stays 5 s");
  check(turn.poll(11000) && turn.screen() == bj::ScreenTurn::SCREEN_2, t, "then screen 2");
  check(turn.poll(16000) && turn.screen() == bj::ScreenTurn::SCREEN_3, t, "then screen 3");
  check(turn.poll(21000) && turn.screen() == bj::ScreenTurn::SCREEN_4, t, "then screen 4");
  check(turn.poll(26000) && turn.screen() == bj::ScreenTurn::SCREEN_5, t, "then screen 5");
  check(turn.poll(31000) && turn.screen() == bj::ScreenTurn::SCREEN_1, t, "then screen 1 again");
  turn.custom();
  check(
    !turn.poll(60000) && turn.screen() == bj::ScreenTurn::CUSTOM, t, "custom text stops the turn");
  turn.restart(61000);
  check(turn.takeRedraw() && !turn.takeRedraw(), t, "the reset asks for one redraw");
  check(turn.screen() == bj::ScreenTurn::SCREEN_1, t, "the turn starts again from screen 1");
  // A screen can be shown at once and held: screen 4 during a calibration cycle
  // (DSP-021).
  bj::ScreenTurn early;
  check(!early.show(bj::ScreenTurn::SCREEN_4, 0), t, "nothing shown before the start");
  check(early.screen() == bj::ScreenTurn::WORDMARK_AT_START, t, "the wordmark stays");
  bj::ScreenTurn held;
  held.poll(0);
  held.poll(5000);
  check(held.screen() == bj::ScreenTurn::SCREEN_1, t, "screen 1 before the cycle");
  check(held.show(bj::ScreenTurn::SCREEN_4, 6000), t, "screen 4 shown at once");
  check(
    held.screen() == bj::ScreenTurn::SCREEN_4 && !held.show(bj::ScreenTurn::SCREEN_4, 6100), t,
    "and not asked twice");
  held.hold(20000);
  check(!held.poll(24999) && held.screen() == bj::ScreenTurn::SCREEN_4, t, "held: no turn");
  check(held.poll(25000) && held.screen() == bj::ScreenTurn::SCREEN_5, t, "then the turn goes on");
  held.custom();
  check(
    !held.show(bj::ScreenTurn::SCREEN_4, 30000) && held.screen() == bj::ScreenTurn::CUSTOM, t,
    "the custom text is not taken away");
  check(!turn.poll(65999) && turn.poll(66000), t, "and goes on every 5 s");
  char text[32];
  check(std::string(bj::FW_NAME) == "WV 0.96 BJ 0.9.9", t, "first line of screen 1");
  check(std::strlen(bj::FW_NAME) <= bj::SCREEN_TEXT_MAX, t, "the name fits beside the icon");
  check(bj::SCREEN_TEXT_LEFT + 6 * bj::SCREEN_TEXT_MAX == 128, t, "16 characters from column 32");
  bj::formatUptime(text, sizeof(text), 0);
  check(std::string(text) == "UP   0 min", t, "minutes at start");
  bj::formatUptime(text, sizeof(text), 12 * 60000 + 59999);
  check(std::string(text) == "UP   12 min", t, "whole minutes");
  bj::formatBattery(text, sizeof(text), 12100);
  check(std::string(text) == "BAT  12.10 V", t, "voltage with two decimals");
  bj::formatBattery(text, sizeof(text), 12804);
  check(std::string(text) == "BAT  12.80 V", t, "voltage rounded");
  bj::formatEnergy(text, sizeof(text), 35850.0);
  check(std::string(text) == "USED 35.85 Wh", t, "energy with two decimals");
  bj::formatEnergy(text, sizeof(text), 999994.0);
  check(
    std::string(text) == "USED 999.99 Wh" && std::strlen(text) <= bj::SCREEN_TEXT_MAX, t,
    "large energy fits the line");
  bj::formatEnergy(text, sizeof(text), -0.004);
  check(std::string(text) == "USED 0.00 Wh", t, "no minus sign before a zero");
  bj::formatAccessPoint(text, sizeof(text), "UGV");
  check(std::string(text) == "AP   UGV", t, "name of the access point with its label");
  bj::formatAccessPoint(text, sizeof(text), "BLACKJACK-ROVER-01");
  check(
    std::string(text) == "AP   BLACKJACK-R" && std::strlen(text) == bj::SCREEN_TEXT_MAX, t,
    "a long name is cut to what fits");
  bj::formatKey(text, sizeof(text), "12345678");
  check(std::string(text) == "KEY  12345678", t, "password with its label");
  bj::formatClients(text, sizeof(text), 0);
  check(std::string(text) == "CLIENTS 0", t, "no client");
  bj::formatClients(text, sizeof(text), 10);
  check(std::string(text) == "CLIENTS 10", t, "ten clients");
  check(4 + 1 + std::strlen(text) <= bj::SCREEN_TEXT_MAX, t, "title and clients fit one row");
  uint8_t page = 9;
  uint8_t column = 9;
  int covered = 0;
  for (uint8_t slice = 0; slice < bj::DISPLAY_SLICES; slice++) {
    bj::sliceAddress(slice, &page, &column);
    if (page < 4 && column % 16 == 0 && column <= 112) {
      covered++;
    }
  }
  check(
    covered == 32 && bj::DISPLAY_SLICES * bj::DISPLAY_SLICE_BYTES == 512, t,
    "32 slices of 16 bytes cover the picture");
  bj::sliceAddress(31, &page, &column);
  check(page == 3 && column == 112, t, "last slice");
}

// REQ: DIA-001 DIA-002 TIM-008
void ft_h12_answers()
{
  const char * t = "FT-H12";
  char text[128];
  bj::formatVersionLine(text, sizeof(text), "0123456789ab", 80000000U);
  check(
    std::string(text) ==
      "{\"T\":1011,\"fw\":\"WV 0.96 BJ "
      "0.9.9\",\"git\":\"0123456789ab\",\"cap\":80000000,\"win\":75}",
    t, "text of line 1011");
  bj::formatDiagnosisLine(text, sizeof(text), 2345, 1, 2, 3, true, 50, 12037, 81);
  check(
    std::string(text) ==
      "{\"T\":1012,\"pmax\":2345,\"dl\":1,\"dr\":2,"
      "\"ovf\":3,\"chg\":1,\"bat\":50,"
      "\"rest\":12037,\"pct\":81}",
    t, "text of line 1012");
  bj::PassTimer timer;
  timer.pass(1000);
  check(timer.longestUs() == 0, t, "nothing measured at the first pass");
  timer.pass(3000);
  timer.pass(5100);
  timer.pass(7000);
  check(timer.longestUs() == 2100, t, "longest pass kept");
  check(timer.lastUs() == 1900, t, "time of the last pass");
  bj::PassTimer fresh;
  fresh.pass(500);
  check(fresh.lastUs() == 0, t, "no time before the second pass");
}

// REQ: CAP-002 CAP-003
void ft_h20_decoder()
{
  const char * t = "FT-H20";
  // Forward, as the pulse counter counts: the captured phase rises with the
  // other phase high and falls with it low. Each edge is one count.
  bj::EdgeDecoder d;
  d.start(false);
  uint32_t ticks = 1000;
  const auto next = [&ticks]() {
    ticks += 100;
    return ticks;
  };
  for (int cycle = 0; cycle < 10; cycle++) {
    check(d.onEvent(true, true, next(), 0) == 1, t, "rising with the other high: +1");
    check(d.onEvent(false, false, next(), 0) == 1, t, "falling with the other low: +1");
  }
  check(d.count == 20 && d.rejected == 0 && d.events == 20, t, "20 counts in 10 periods forward");
  check(d.mark_count == 19 && d.mark_ticks == ticks - 100, t, "mark at the last rising edge");
  // Backward: rising with the other low, falling with the other high.
  for (int cycle = 0; cycle < 10; cycle++) {
    check(d.onEvent(true, false, next(), 0) == -1, t, "rising with the other low: -1");
    check(d.onEvent(false, true, next(), 0) == -1, t, "falling with the other high: -1");
  }
  check(d.count == 0 && d.rejected == 0, t, "back to zero after 10 periods backward");
  check(d.mark_count == 1, t, "mark at the last rising edge backward");

  // A spike that is over when the interrupt runs: two events, the level is the
  // remembered one.
  bj::EdgeDecoder high;
  high.start(false);
  high.onEvent(true, true, 500, 500);
  check(high.count == 1 && high.mark_ticks == 500, t, "one count and its mark");
  check(high.onEvent(true, true, 600, 600) == 0, t, "event with the level unchanged: rejected");
  check(high.onEvent(true, false, 601, 601) == 0, t, "again, whatever the other phase");
  check(high.count == 1 && high.rejected == 2 && high.events == 3, t, "nothing counted");
  check(high.mark_ticks == 500, t, "the mark did not move");
  // A spike seen by the interrupt while the phase is high: counted and taken
  // back.
  check(high.onEvent(false, true, 700, 700) == -1, t, "the fall of the spike");
  check(high.onEvent(true, true, 710, 710) == 1, t, "its rise takes it back");
  check(high.count == 1 && high.mark_ticks == 500, t, "same count, and the mark did not move");
  check(high.onEvent(false, false, 720, 720) == 1, t, "a spike with the other phase low: +1");
  check(high.onEvent(true, false, 730, 730) == -1, t, "and -1");
  check(high.count == 1 && high.mark_ticks == 500, t, "same count and mark again");
  // The 0.3.1 capture counted rising edges only: this sequence gave it +1 and
  // -1 for ever.

  // A spike seen while the phase is low. First half of the low time (the other
  // phase low).
  bj::EdgeDecoder low;
  low.start(false);
  low.onEvent(true, true, 100, 100);
  low.onEvent(false, false, 200, 200);
  check(low.count == 2 && low.mark_count == 1, t, "two counts, mark at the rising edge");
  low.onEvent(true, false, 250, 250);
  low.onEvent(false, false, 260, 260);
  check(low.count == 2 && low.mark_ticks == 100, t, "spike while low: count and mark unchanged");
  // Second half (the other phase high): the count is right; the mark moves
  // once, early.
  low.onEvent(true, true, 300, 300);
  low.onEvent(false, true, 310, 310);
  check(low.count == 2, t, "spike in the second half of the low time: count unchanged");
  low.onEvent(true, true, 400, 400);
  check(low.count == 3 && low.mark_count == 3, t, "the true rising edge counts once");

  // Trembling at a rising edge: the count never grows beyond one.
  bj::EdgeDecoder tremble;
  tremble.start(false);
  for (int i = 0; i < 50; i++) {
    tremble.onEvent(true, true, 1000 + 20 * i, 0);
    check(tremble.count == 1, t, "trembling: one count while high");
    tremble.onEvent(false, true, 1010 + 20 * i, 0);
    check(tremble.count == 0, t, "trembling: back to zero while low");
  }
  check(tremble.mark_ticks == 1000, t, "the mark is the first rising edge");
  check(tremble.rejected == 0, t, "every event of the trembling changed the level");

  // The level before the first event is wrong, or an event was lost: the
  // decoder never counts a level it already had, so it cannot run in the wrong
  // phase.
  bj::EdgeDecoder lost;
  lost.start(false);
  check(lost.onEvent(false, false, 10, 10) == 0, t, "falling edge on a level already low");
  check(lost.onEvent(true, true, 20, 20) == 1, t, "the next rising edge counts +1");
  bj::EdgeDecoder first;
  check(first.onEvent(false, false, 10, 10) == 1, t, "level not known: the first event counts");

  // Flags of a recorded event (BJ-FIC-001, line 1015).
  check(bj::traceFlags(1, true, true, false, 1) == 0x37, t, "right, rising, A high, accepted, +");
  check(bj::traceFlags(0, false, false, true, 0) == 0x08, t, "left, falling, B high, rejected");
  check(bj::traceFlags(0, false, false, false, -1) == 0x10, t, "accepted, negative");
}

// REQ: DIA-005 DIA-006 DIA-007 DIA-008 DIA-009
void ft_h21_diagnostics()
{
  const char * t = "FT-H21";
  check(bj::TRACE_CAPACITY == 2048 && bj::TRACE_EVENTS_PER_LINE == 16, t, "2048 events, 16 a line");
  check(bj::DIAG_KEEPALIVE_MS == 2000 && bj::DIAG_TX_MARGIN == 1024, t, "keepalive and margin");
  check(bj::DIAG_LINE_MS == 125 && bj::DIAG_LINE_MS_MAX == 1000, t, "period of the dump");
  // Byte budget of DIA-007: the dump and the feedback together stay below what
  // the port carries.
  check(
    252 * 1000 / bj::DIAG_LINE_MS + bj::FEEDBACK_BYTES_PER_SECOND <= 11520, t,
    "the dump fits beside the feedback");
  check(sizeof(bj::TraceEvent) == 8, t, "an event is 8 bytes");
  bj::EdgeTrace trace;
  const bj::TraceEvent event = {0x01020304U, 0xFFFE, 0x37, 0};
  check(!trace.push(event) && trace.size() == 0 && trace.lost() == 0, t, "no memory: no store");
  check(!trace.full(), t, "a store with no memory is not full");
  bj::TraceEvent memory[40];
  trace.attach(memory, 40);
  for (uint16_t i = 0; i < 40; i++) {
    const bj::TraceEvent numbered = {0x01020304U + i, static_cast<uint16_t>(0xFFFE + i), 0x37, 0};
    check(trace.push(numbered), t, "stored while there is room");
  }
  check(trace.size() == 40 && trace.full() && trace.lost() == 0, t, "full at its capacity");
  check(!trace.push(event) && !trace.push(event), t, "not stored when full");
  check(trace.size() == 40 && trace.lost() == 2, t, "events not stored are counted");
  char text[256];
  int length = bj::formatTraceLine(text, sizeof(text), trace, 0);
  std::string line(text);
  check(
    line.rfind(
      "{\"T\":1015,\"i\":0,\"d\":\"01020304fffe37"
      "01020305ffff37"
      "010203060000",
      0) == 0,
    t, "line 1015: index, then 14 digits per event, the count on 16 bits");
  check(
    length == 21 + 16 * 14 + 2 && line.size() == static_cast<size_t>(length), t,
    "16 events in a full line");
  length = bj::formatTraceLine(text, sizeof(text), trace, 32);
  check(length == 22 + 8 * 14 + 2, t, "the last line carries what is left");
  check(
    std::string(text).rfind("{\"T\":1015,\"i\":32,\"d\":\"01020324", 0) == 0, t, "from index 32");
  check(bj::formatTraceLine(text, sizeof(text), trace, 40) == 0, t, "nothing after the last event");
  char small[40];
  check(bj::formatTraceLine(small, sizeof(small), trace, 0) < 0, t, "a buffer too small is said");
  // Longest line: index of four digits.
  static bj::TraceEvent whole[bj::TRACE_CAPACITY];
  bj::EdgeTrace largest;
  largest.attach(whole, bj::TRACE_CAPACITY);
  for (uint16_t i = 0; i < bj::TRACE_CAPACITY; i++) {
    largest.push(event);
  }
  check(
    bj::formatTraceLine(text, sizeof(text), largest, 2032) + 2 == 252, t,
    "the longest line 1015 is 252 bytes with its two end characters");
  trace.clear();
  check(trace.size() == 0 && trace.lost() == 0 && !trace.full(), t, "cleared");
  trace.detach();
  check(!trace.push(event), t, "detached: nothing stored");

  bj::formatDiagAnswer(text, sizeof(text), 154, true, 30, 5, 0, 1500, 0);
  check(
    std::string(text) ==
      "{\"T\":1014,\"cmd\":154,\"ok\":1,\"st\":30,\"n\":"
      "5,\"cap\":2048,\"lost\":0,\"tx\":1500,"
      "\"wmax\":0}",
    t, "text of line 1014");
  bj::formatDiagAnswer(text, sizeof(text), 155, false, 20, 2048, 4000000000U, 2048, 4000000000U);
  check(
    std::string(text) ==
      "{\"T\":1014,\"cmd\":155,\"ok\":0,\"st\":20,\"n\":"
      "2048,\"cap\":2048,\"lost\":4000000000,"
      "\"tx\":2048,\"wmax\":4000000000}",
    t, "line 1014 with its largest values");
  check(std::strlen(text) + 2 <= 128, t, "the longest line 1014 fits in 128 bytes");
  check(bj::dumpPeriod(-1) == 125 && bj::dumpPeriod(0) == 0, t, "period not given: 125 ms; 0 kept");
  check(bj::dumpPeriod(50) == 50 && bj::dumpPeriod(5000) == 1000, t, "period asked, at most 1000");

  // Statistics of the pass time (DIA-010): bins of 250 us, the last one for the
  // long passes.
  check(bj::PASS_BIN_US == 250 && bj::PASS_BINS == 64, t, "64 bins of 250 us");
  bj::PassHistogram passes;
  check(passes.count() == 0 && passes.leastUs() == 0 && passes.longestUs() == 0, t, "empty");
  bj::formatPassTimes(text, sizeof(text), passes);
  check(
    std::string(text) ==
      "{\"T\":1016,\"n\":0,\"min\":0,\"max\":0,\"sum\":"
      "0,\"w\":250,\"f\":0,\"b\":[]}",
    t, "line 1016 with no pass");
  passes.add(0);
  passes.add(249);
  passes.add(250);
  passes.add(15749);
  passes.add(15750);
  passes.add(1000000);
  check(passes.bin(0) == 2 && passes.bin(1) == 1, t, "0 and 249 us in bin 0, 250 us in bin 1");
  check(passes.bin(62) == 1 && passes.bin(63) == 2, t, "15749 us in bin 62, longer in bin 63");
  check(
    passes.count() == 6 && passes.leastUs() == 0 && passes.longestUs() == 1000000, t,
    "number, least and longest");
  check(passes.sumUs() == 0 + 249 + 250 + 15749 + 15750 + 1000000, t, "sum of the times");
  passes.reset();
  check(passes.count() == 0 && passes.bin(63) == 0 && passes.sumUs() == 0, t, "start from zero");
  passes.add(1000);
  passes.add(1100);
  passes.add(1249);
  passes.add(1300);
  passes.add(2100);
  bj::formatPassTimes(text, sizeof(text), passes);
  check(
    std::string(text) ==
      "{\"T\":1016,\"n\":5,\"min\":1000,\"max\":2100,"
      "\"sum\":6749,\"w\":250,\"f\":4,"
      "\"b\":[3,1,0,0,1]}",
    t, "line 1016: bins from the first to the last that is not empty");
  // Longest line: every bin with a number of seven digits.
  static char long_text[800];
  bj::PassHistogram full;
  for (uint8_t index = 0; index < bj::PASS_BINS; index++) {
    for (int times = 0; times < 3; times++) {
      full.add(index * bj::PASS_BIN_US);
    }
  }
  const int full_length = bj::formatPassTimes(long_text, sizeof(long_text), full);
  check(
    full_length > 0 && std::string(long_text).rfind("]}") == std::string(long_text).size() - 2, t,
    "all 64 bins written");
  check(64 * 11 + 90 <= 800, t, "64 counts of ten digits fit in the buffer of the line");
  char short_line[40];
  check(bj::formatPassTimes(short_line, sizeof(short_line), full) < 0, t, "buffer too small said");

  bj::KeepAlive alive;
  alive.renew(1000);
  check(!alive.expired(1000) && !alive.expired(2999), t, "alive for less than 2000 ms");
  check(alive.expired(3000) && alive.expired(9000), t, "lost at 2000 ms with no command");
  alive.renew(0xFFFFFF00U);
  check(!alive.expired(0xFFFFFF00U + 1999U), t, "alive across the wrap of the clock");
  check(alive.expired(0xFFFFFF00U + 2000U), t, "lost across the wrap of the clock");
}

}  // namespace

// REQ: DSP-008 DSP-009 DSP-010 DSP-011
void ft_h18_start_phases()
{
  const char * t = "FT-H18";
  const char * names[] = {"IMU",       "SUPPLY",    "FILES",   "MOTOR PINS", "SERVO PWR",
                          "SERVO BUS", "ARM CHECK", "WIFI",    "WEB",        "ESP-NOW",
                          "IMU CAL",   "ENCODERS",  "SETTINGS"};
  check(bj::START_PHASES == 13, t, "13 phases");
  char text[32];
  bool order = true;
  bool length = true;
  bool headline = true;
  bool fits = true;
  for (uint8_t phase = 1; phase <= bj::START_PHASES; phase++) {
    order = order && std::string(bj::startPhaseName(phase)) == names[phase - 1];
    length = length && std::strlen(bj::startPhaseName(phase)) <= bj::START_NAME_MAX;
    bj::startHeadline(text, sizeof(text), phase);
    headline = headline && std::string(text) == std::to_string(phase) + "/13 " + names[phase - 1];
    fits = fits && std::strlen(text) <= bj::START_TEXT_MAX;
    for (uint8_t outcome = bj::START_RUNNING; outcome <= bj::START_ERR; outcome++) {
      bj::startDetail(text, sizeof(text), phase, static_cast<bj::StartOutcome>(outcome));
      fits = fits && std::strlen(text) <= bj::START_DETAIL_MAX;
    }
  }
  check(order, t, "names in the order of DSP-009");
  check(length && bj::START_NAME_MAX == 10, t, "no name longer than 10 characters");
  check(headline, t, "headline is the number of the phase, /13 and its name");
  check(fits && bj::START_DETAIL_MAX == 16, t, "headline fits the row, outcome within 16");
  check(
    bj::START_DETAIL_MAX + 1 + 4 == bj::START_TEXT_MAX, t, "outcome, space and time fill a row");
  check(std::string(bj::startPhaseName(0)).empty(), t, "no name before the first phase");
  check(std::string(bj::startPhaseName(14)).empty(), t, "no name after the last phase");
  bj::startHeadline(text, sizeof(text), 7);
  check(std::string(text) == "7/13 ARM CHECK", t, "headline of the arm check");

  // Outcome words (DSP-011, DSP-014).
  bj::startDetail(text, sizeof(text), 3, bj::START_RUNNING);
  check(std::string(text).empty(), t, "no outcome while the phase is in progress");
  bj::startDetail(text, sizeof(text), 3, bj::START_OK);
  check(std::string(text) == "FILES: OK", t, "good result");
  bj::startDetail(text, sizeof(text), 3, bj::START_FAIL);
  check(std::string(text) == "FILES: FAIL", t, "bad result");
  bj::startDetail(text, sizeof(text), 4, bj::START_DONE);
  check(std::string(text) == "MOTOR PINS: DONE", t, "no result to check");
  bj::startDetail(text, sizeof(text), 1, bj::START_ERR);
  check(std::string(text) == "IMU: ERR", t, "phase that cannot end");
  bj::startDetail(text, sizeof(text), bj::START_PHASE_ARM, bj::START_OFF);
  check(std::string(text) == "ARM: OFF", t, "arm not fitted");
  bj::startDetail(text, sizeof(text), bj::START_PHASE_ARM, bj::START_OK);
  check(std::string(text) == "ARM: OK", t, "arm answered");
  check(bj::startArmOutcome(false, 0) == bj::START_OFF, t, "failed, no module");
  check(bj::startArmOutcome(false, 1) == bj::START_FAIL, t, "failed, arm module");
  check(bj::startArmOutcome(false, 2) == bj::START_FAIL, t, "failed, other module");
  check(bj::startArmOutcome(true, 0) == bj::START_OK, t, "every servo answered");
  check(bj::startArmOutcome(true, 1) == bj::START_OK, t, "answered, arm module");

  // Hold of the outcome (DSP-012): 1 s, none while in progress or with ERR.
  check(bj::START_OUTCOME_HOLD_MS == 1000, t, "hold is 1 s");
  check(bj::startOutcomeHold(bj::START_OK) == 1000, t, "OK holds");
  check(bj::startOutcomeHold(bj::START_DONE) == 1000, t, "DONE holds");
  check(bj::startOutcomeHold(bj::START_OFF) == 1000, t, "OFF holds");
  check(bj::startOutcomeHold(bj::START_FAIL) == 1000, t, "FAIL holds");
  check(bj::startOutcomeHold(bj::START_ERR) == 0, t, "ERR does not hold");
  check(bj::startOutcomeHold(bj::START_RUNNING) == 0, t, "no hold in progress");

  // Time of the phase (DSP-013).
  bj::StartView view;
  view.phase = 7;
  view.since_ms = 10000;
  check(bj::startPhaseSeconds(view, 10000) == 0, t, "0 s when the phase starts");
  check(bj::startPhaseSeconds(view, 10999) == 0, t, "whole seconds");
  check(bj::startPhaseSeconds(view, 12000) == 2, t, "advances with the clock");
  view.outcome = bj::START_OFF;
  view.outcome_ms = 12500;
  check(bj::startPhaseSeconds(view, 99000) == 2, t, "stops at the outcome");
  view.outcome = bj::START_ERR;
  check(bj::startPhaseSeconds(view, 99000) == 89, t, "goes on with ERR");
  view.outcome = bj::START_RUNNING;
  check(bj::startPhaseSeconds(view, 5000000) == 999, t, "never above 999");
  view.since_ms = 0xFFFFFF00u;
  check(bj::startPhaseSeconds(view, 0x00000F00u) == 4, t, "across the wrap of the clock");
  bj::startSecondsText(text, sizeof(text), 12);
  check(std::string(text) == "12s", t, "seconds and the letter s");
  bj::startSecondsText(text, sizeof(text), 999);
  check(std::strlen(text) == 4, t, "longest time has 4 characters");

  // Segments of the bar (DSP-010).
  view = bj::StartView();
  check(bj::startSegmentState(0, view) == bj::SEGMENT_COMING, t, "nothing before the first phase");
  view.phase = 7;
  check(bj::startSegmentState(5, view) == bj::SEGMENT_WHOLE, t, "ended phases whole");
  check(bj::startSegmentState(6, view) == bj::SEGMENT_CURRENT, t, "phase in progress");
  check(bj::startSegmentState(7, view) == bj::SEGMENT_COMING, t, "phases to come");
  view.outcome = bj::START_DONE;
  check(bj::startSegmentState(6, view) == bj::SEGMENT_WHOLE, t, "whole at a good outcome");
  view.outcome = bj::START_OFF;
  check(bj::startSegmentState(6, view) == bj::SEGMENT_WHOLE, t, "whole when not fitted");
  view.outcome = bj::START_FAIL;
  check(bj::startSegmentState(6, view) == bj::SEGMENT_FAULT, t, "fault at FAIL");
  view.outcome = bj::START_ERR;
  check(bj::startSegmentState(6, view) == bj::SEGMENT_FAULT, t, "fault at ERR");
  check(bj::startSegmentRowLeft(0, 7) == 0, t, "first segment starts at the left edge");
  check(bj::startSegmentRowLeft(0, 0) == 2, t, "slanted by 2 pixels");
  check(
    bj::startSegmentRowLeft(12, 0) + bj::START_SEGMENT_WIDTH == 128, t,
    "last segment ends at the right edge");
  bool apart = true;
  for (uint8_t index = 0; index + 1 < bj::START_PHASES; index++) {
    apart = apart && bj::startSegmentRowLeft(index, 0) + bj::START_SEGMENT_WIDTH <
                       bj::startSegmentRowLeft(index + 1, 7);
  }
  check(apart, t, "segments do not touch");
  check(bj::startRulerTick(0) == 0 && bj::startRulerTick(13) == 127, t, "ticks from edge to edge");
  bool moves = true;
  for (uint32_t now = 0; now < 5000; now += bj::START_REDRAW_MS) {
    const uint8_t row = bj::startMovingRow(now);
    moves = moves && row >= 1 && row <= 6 && row != bj::startMovingRow(now + bj::START_REDRAW_MS);
  }
  check(moves && bj::START_REDRAW_MS == 200, t, "the inner row moves at every redraw");
}

void ft_h19_first_flash_faults()
{
  const char * t = "FT-H19";
  const double scale = 1073741824.0;
  const double pi = 3.14159265358979323846;
  auto raw = [scale](double value) { return static_cast<int32_t>(std::lround(value * scale)); };
  auto norm = [](const bj::Orientation & o) {
    return std::sqrt(o.q0 * o.q0 + o.q1 * o.q1 + o.q2 * o.q2 + o.q3 * o.q3);
  };
  auto near = [](double a, double b) { return std::fabs(a - b) < 1e-6; };

  // Orientation from the three parts the motion processor sends (CMP-007).
  bj::Orientation o = bj::orientationFromDmp(0, 0, 0);
  check(o.q0 == 1.0 && o.q1 == 0.0 && o.q2 == 0.0 && o.q3 == 0.0, t, "identity");
  check(o.roll == 0.0 && o.pitch == 0.0 && o.yaw == 0.0, t, "no angle at the identity");
  o = bj::orientationFromDmp(raw(std::sin(pi / 4)), 0, 0);
  check(near(o.roll, pi / 2) && near(o.pitch, 0) && near(o.yaw, 0), t, "quarter turn of roll");
  check(std::fabs(norm(o) - 1.0) < 0.001, t, "norm 1, roll");
  o = bj::orientationFromDmp(0, raw(std::sin(pi / 12)), 0);
  check(near(o.pitch, pi / 6) && near(o.roll, 0) && near(o.yaw, 0), t, "30 degrees of pitch");
  check(std::fabs(norm(o) - 1.0) < 0.001, t, "norm 1, pitch");
  o = bj::orientationFromDmp(0, 0, raw(std::sin(-pi / 8)));
  check(near(o.yaw, -pi / 4) && near(o.roll, 0) && near(o.pitch, 0), t, "45 degrees of yaw back");
  check(std::fabs(norm(o) - 1.0) < 0.001, t, "norm 1, yaw");
  check(
    near(o.q0, std::cos(pi / 8)) && near(o.q3, std::sin(-pi / 8)), t, "parts of the quaternion");
  o = bj::orientationFromDmp(raw(0.9), raw(0.9), raw(0.9));
  const bool numbers =
    std::isfinite(o.q0) && std::isfinite(o.roll) && std::isfinite(o.pitch) && std::isfinite(o.yaw);
  check(numbers && o.q0 == 0.0, t, "parts above norm 1 give numbers, the first part 0");

  // Pull resistors (CAP-010): GPIO 34 to 39 of this processor have none.
  check(bj::pinHasInternalPull(27) && bj::pinHasInternalPull(16), t, "pull on GPIO 27 and 16");
  check(bj::pinHasInternalPull(33), t, "pull on GPIO 33");
  check(!bj::pinHasInternalPull(34) && !bj::pinHasInternalPull(35), t, "none on GPIO 34 and 35");
  check(!bj::pinHasInternalPull(39), t, "none on GPIO 39");

  // Start of the display and clock of the bus (DSP-016, DSP-017).
  check(bj::START_DISPLAY_WAIT_MS == 100, t, "the display is started after 100 ms");
  check(bj::START_DISPLAY_TRIES == 16 && bj::START_DISPLAY_TRY_MS == 10, t, "16 tries, 10 ms");
  check(
    bj::START_DISPLAY_WAIT_MS + (bj::START_DISPLAY_TRIES - 1) * bj::START_DISPLAY_TRY_MS == 250, t,
    "the last try is 250 ms after the wait began");
  char ready[64];
  bj::formatDisplayReady(ready, sizeof(ready), 1, 113, true);
  check(
    std::string(ready) == "BJ display ready: 1 tries, 113 ms, answered 1", t,
    "line of the display, answered at once");
  bj::formatDisplayReady(ready, sizeof(ready), 16, 4000000000U, false);
  check(
    std::string(ready) == "BJ display ready: 16 tries, 4000000000 ms, answered 0", t,
    "line of the display, never answered");
  char short_text[16];
  check(
    bj::formatDisplayReady(short_text, sizeof(short_text), 1, 113, true) < 0, t,
    "a buffer too small is said");
  check(bj::I2C_BUS_HZ == 400000, t, "bus at 400 kHz");
}

// REQ: PWR-012 PWR-013 PWR-014 PWR-015 DSP-003 DSP-020
void ft_h23_battery()
{
  const char * t = "FT-H23";
  check(bj::BATTERY_COOLDOWN_MS == 15000, t, "15 s of rest before the battery is looked at");
  check(bj::BATTERY_IDLE_SAMPLE_MS == 5000 && bj::BATTERY_WINDOW == 10, t, "IDLE: 10 samples, 5 s");
  check(bj::BATTERY_CHARGE_SAMPLE_MS == 15000, t, "CHARGE: a sample every 15 s");
  check(bj::BATTERY_READINGS == 10, t, "a sample is ten readings");
  check(bj::BATTERY_RISE_MV == 8 && bj::BATTERY_FALL_MV == 15, t, "growth and fall that count");
  // A sample: the median of the last ten readings.
  bj::RecentMedian recent;
  check(recent.value() == 0 && !recent.full(), t, "no sample with no reading");
  recent.add(12000);
  check(recent.value() == 12000 && !recent.full(), t, "one reading is its own median");
  for (int i = 0; i < 9; i++) {
    recent.add(12000);
  }
  check(recent.full() && recent.value() == 12000, t, "ten equal readings");
  recent.add(11000);
  recent.add(11200);
  check(recent.value() == 12000, t, "two readings under a peak of current do not move it");
  for (int i = 0; i < 4; i++) {
    recent.add(12004);
  }
  check(recent.value() == 12000, t, "four of ten one step above: still the old value");
  recent.add(12004);
  check(recent.value() == 12002, t, "five of ten one step above: half a step");
  for (int i = 0; i < 10; i++) {
    recent.add(12004);
  }
  check(recent.value() == 12004, t, "the old readings leave after ten new ones");
  // The three rules of the state.
  check(!bj::chargerSeen(12000, 12006), t, "6 mV of growth is not a charger");
  check(bj::chargerSeen(12000, 12008), t, "8 mV of growth is a charger");
  check(!bj::chargerSeen(12000, 11900), t, "a fall is not a charger");
  check(bj::heldByCharger(12000, 12000), t, "not fallen at all over a window: held by a charger");
  check(bj::heldByCharger(12000, 12004), t, "grown a little: held by a charger");
  check(!bj::heldByCharger(12000, 11998), t, "fallen by 2 mV: not held by a charger");
  check(!bj::chargerGone(12200, 12186), t, "14 mV of fall is not the charger taken away");
  check(bj::chargerGone(12200, 12185), t, "15 mV of fall is the charger taken away");
  check(!bj::chargerGone(12200, 12300), t, "a growth is not the charger taken away");
  // While charging the sums do not grow (PWR-014).
  const uint16_t bus = static_cast<uint16_t>((12000 / 4) << 3);
  bj::EnergyMeter held;
  held.add(bus, 1000, 0);
  held.add(bus, 1000, 3600000000LL);
  const double before_mah = held.mah();
  const double before_mwh = held.mwh();
  check(near(before_mah, 1000.0, 1e-6), t, "1 A for one hour is 1000 mAh");
  held.add(bus, 2000, 7200000000LL, true);
  check(held.mah() == before_mah && held.mwh() == before_mwh, t, "sums held while charging");
  check(held.ma() == 2000, t, "the readings are still the last ones");
  held.add(bus, 1000, 10800000000LL);
  check(near(held.mah(), 2000.0, 1e-6), t, "after the charge only the time after it is counted");
  // The charge left, on the general scale of three cells in series (PWR-015).
  check(bj::batteryPercent(12600) == 100 && bj::batteryPercent(13000) == 100, t, "full");
  check(bj::batteryPercent(12300) == 90 && bj::batteryPercent(12000) == 80, t, "90 and 80");
  check(bj::batteryPercent(11700) == 70 && bj::batteryPercent(11400) == 60, t, "70 and 60");
  check(bj::batteryPercent(11100) == 50 && bj::batteryPercent(10500) == 10, t, "50 and 10");
  check(bj::batteryPercent(9000) == 0 && bj::batteryPercent(8000) == 0, t, "empty");
  check(bj::batteryPercent(12150) == 85, t, "between two points: in proportion");
  check(bj::batteryPercent(11460) == 62, t, "11.46 V is 62 percent");
  check(bj::batteryPercent(10800) == 30, t, "the steep part: 10.8 V is 30 percent");
  check(bj::batteryPercent(9750) == 5, t, "the last part: 9.75 V is 5 percent");
  int32_t before = 0;
  bool grows = true;
  for (int32_t mv = 8900; mv <= 12700; mv += 4) {
    const int32_t now = bj::batteryPercent(mv);
    grows = grows && now >= before && now >= 0 && now <= 100;
    before = now;
  }
  check(
    grows, t,
    "the scale never goes down as the voltage goes up, and stays in 0 to "
    "100");
  char percent_text[16];
  bj::formatBatteryPercent(percent_text, sizeof(percent_text), 87);
  check(std::string(percent_text) == "BAT  87%", t, "text of the charge left");
  bj::formatBatteryPercent(percent_text, sizeof(percent_text), 100);
  check(std::string(percent_text) == "BAT  100%", t, "text of a full battery");
  bj::formatBatteryPercent(percent_text, sizeof(percent_text), -1);
  check(std::string(percent_text) == "BAT  --%", t, "text while the charge left is not known");
  // The bolt: 12 by 18 pixels, at the right edge, beside the two lines of text
  // (DSP-020).
  check(bj::BOLT_WIDTH == 12 && bj::BOLT_HEIGHT == 18, t, "size of the bolt");
  check(bj::BOLT_LEFT + bj::BOLT_WIDTH == 128, t, "the bolt ends at the right edge");
  check(bj::SCREEN_LINE_1_TOP + bj::BOLT_HEIGHT == bj::SCREEN_LINE_2_TOP + 8, t, "two lines tall");
  int lit = 0;
  for (int i = 0; i < 36; i++) {
    for (int bit = 0; bit < 8; bit++) {
      lit += (bj::BOLT[i] >> bit) & 1;
    }
    if (i % 2 == 1) {
      check((bj::BOLT[i] & 0x0F) == 0, t, "no pixel beyond the twelfth column");
    }
  }
  check(lit == 58, t, "58 lit pixels in the bolt");
}

// REQ: SPD-009 SPD-010 SPD-011 SPD-012
void ft_h22_output_map()
{
  const char * t = "FT-H22";
  bj::OutputMap map;
  // The map measured on the floor on 2026-12-09 (BJ-FST-001): output = offset +
  // slope x speed. From 0.9.2 the slopes are per true metre: 201.3 / 0.978 and
  // 203.3 / 0.978.
  check(map.side(0, 0).offset == 11.5 && map.side(0, 0).slope == 205.8, t, "left side at start");
  check(map.side(0, 1).offset == 12.7 && map.side(0, 1).slope == 207.9, t, "right side at start");
  check(map.side(1, 0).offset == 11.5 && map.side(1, 0).slope == 205.8, t, "backward: the same");
  check(map.side(1, 1).offset == 12.7 && map.side(1, 1).slope == 207.9, t, "backward, right");
  check(bj::directionOf(0.1) == 0 && bj::directionOf(-0.1) == 1, t, "direction of a set-point");
  check(bj::directionOf(0.0) == 0, t, "zero counts as forward");
  check(near(map.feedForward(0, 0.05), 11.5 + 205.8 * 0.05, 1e-12), t, "left at 0.05 m/s");
  check(near(map.feedForward(1, 0.5), 12.7 + 207.9 * 0.5, 1e-12), t, "right at 0.5 m/s");
  check(near(map.feedForward(0, -0.05), -(11.5 + 205.8 * 0.05), 1e-12), t, "backwards: same size");
  check(map.feedForward(0, 0.0) == 0.0 && map.feedForward(1, 0.0) == 0.0, t, "nothing at zero");
  check(map.feedForward(0, 2.0) == 255.0, t, "never beyond the full scale");
  check(map.feedForward(0, -2.0) == -255.0, t, "never beyond the full scale, backwards");
  // A new map is taken whole or not at all, within its limits.
  check(map.set(0, 10.0, 190.0, 14.0, 210.0), t, "a map within the limits is taken");
  check(map.side(0, 0).offset == 10.0 && map.side(0, 1).slope == 210.0, t, "new values in use");
  check(map.side(1, 0).offset == 11.5 && map.side(1, 1).slope == 207.9, t, "backward untouched");
  check(!map.set(0, -0.1, 190.0, 14.0, 210.0), t, "offset below zero refused");
  check(
    !map.set(0, 10.0, 190.0, bj::MAP_OFFSET_MAX + 0.1, 210.0), t, "offset above the limit refused");
  check(!map.set(0, 10.0, 0.0, 14.0, 210.0), t, "slope of zero refused");
  check(
    !map.set(0, 10.0, 190.0, 14.0, bj::MAP_SLOPE_MAX + 0.1), t, "slope above the limit refused");
  check(!map.set(0, 10.0, std::nan(""), 14.0, 210.0), t, "not a number refused");
  check(!map.set(2, 10.0, 190.0, 14.0, 210.0), t, "a direction that is not 0 or 1 refused");
  check(
    map.side(0, 0).offset == 10.0 && map.side(0, 1).offset == 14.0, t,
    "a refused map changes nothing");
  // Each direction has its map: a backward set-point uses the backward one
  // (SPD-009).
  check(map.set(1, 20.0, 250.0, 22.0, 260.0), t, "a backward map is taken");
  check(map.side(0, 0).offset == 10.0 && map.side(0, 1).slope == 210.0, t, "forward untouched");
  check(near(map.feedForward(0, -0.10), -(20.0 + 250.0 * 0.10), 1e-12), t, "backward, left");
  check(near(map.feedForward(1, -0.10), -(22.0 + 260.0 * 0.10), 1e-12), t, "backward, right");
  check(near(map.feedForward(0, 0.10), 10.0 + 190.0 * 0.10, 1e-12), t, "forward, left");
  map.set(1, 11.5, 205.8, 12.7, 207.9);
  bj::OutputMap fresh;
  fresh.set(1, 20.0, 250.0, 22.0, 260.0);
  fresh.factory();
  check(fresh.side(1, 0).offset == 11.5 && fresh.side(1, 1).slope == 207.9, t, "factory map");
  check(bj::MAP_OFFSET_MAX == 60.0 && bj::MAP_SLOPE_MAX == 600.0, t, "limits of the map");
  // Output applied with the map: feed-forward plus correction, no dead zone
  // (SPD-010).
  check(bj::mappedOutput(15.5, 0.0, false) == 16, t, "an output below 23 is applied");
  check(bj::mappedOutput(15.5, -3.2, false) == 12, t, "the correction is added");
  check(bj::mappedOutput(-15.5, 3.2, false) == -12, t, "backwards too");
  check(bj::mappedOutput(250.0, 20.0, false) == 255, t, "limited to the full scale");
  check(bj::mappedOutput(-250.0, -20.0, false) == -255, t, "limited backwards");
  check(bj::mappedOutput(15.5, 4.0, true) == 0, t, "at rest with a set-point of zero: nothing");
  char text[128];
  check(
    bj::formatMapLine(text, sizeof(text), 157, true, 0, 1, bj::OutputMap()) > 0, t, "line written");
  check(
    std::string(text) ==
      "{\"T\":1017,\"cmd\":157,\"ok\":1,\"ter\":0,\"d\":1,\"al\":11.5,"
      "\"bl\":205.8,\"ar\":12.7,\"br\":207.9}",
    t, "text of line 1017");
  bj::formatMapLine(text, sizeof(text), 156, false, 3, 0, map);
  check(
    std::string(text) ==
      "{\"T\":1017,\"cmd\":156,\"ok\":0,\"ter\":3,\"d\":0,\"al\":10.0,"
      "\"bl\":190.0,\"ar\":14.0,\"br\":210.0}",
    t, "a refusal carries the map in use");
  char small[16];
  check(
    bj::formatMapLine(small, sizeof(small), 157, true, 0, 0, map) < 0, t, "buffer too small said");
}
// REQ: SPD-013 SPD-014 SPD-015 SPD-016 SPD-022
void ft_h25_adaptation()
{
  const char * t = "FT-H25";
  // Travel of one count: one scale measured on the floor (BJ-FST-001, chapter
  // 12).
  check(bj::TRAVEL_LOSS == 0.0235 && bj::TRAVEL_ODOMETRY == 0.9765, t, "loss and scale");
  bj::Adaptation adapt;
  check(adapt.terrain() == 1.0, t, "coefficient of the terrain 1 at start");
  // Tables of the travel of one count, one per direction, six points each
  // (SPD-022).
  bj::TravelTable travel;
  bool all = true;
  for (uint8_t d = 0; d < 2; d++) {
    for (uint8_t i = 0; i < bj::ADAPT_POINTS; i++) {
      all = all && travel.point(d, i) == 0.9765;
    }
  }
  check(all, t, "factory value 0.9765 at every point of both directions");
  check(bj::TRAVEL_MIN == 0.90 && bj::TRAVEL_MAX == 1.05, t, "limits of a point of the travel");
  check(travel.set(0, 2, 0.9800) && travel.set(0, 3, 0.9700), t, "two forward points set");
  check(travel.point(1, 2) == 0.9765 && travel.point(1, 3) == 0.9765, t, "backward untouched");
  check(near(travel.value(0, 0.125), 0.9750, 1e-12), t, "straight line between two points");
  check(near(travel.value(0, -0.125), 0.9750, 1e-12), t, "the size of the speed is used");
  check(travel.value(1, 0.125) == 0.9765, t, "the other direction has its own table");
  check(travel.value(0, 0.001) == 0.9765 && travel.value(0, 3.0) == 0.9765, t, "beyond the ends");
  check(travel.set(1, 5, 0.9000) && travel.set(1, 0, 1.0500), t, "the limits are taken");
  check(travel.value(1, 3.0) == 0.9000 && travel.value(1, 0.0) == 1.0500, t, "nearest point");
  check(!travel.set(0, 2, 0.8999) && !travel.set(0, 2, 1.0501), t, "outside the limits refused");
  check(!travel.set(0, 2, std::nan("")), t, "not a number refused");
  check(!travel.set(2, 2, 0.98) && !travel.set(0, 6, 0.98), t, "direction or point refused");
  check(travel.point(0, 2) == 0.9800, t, "a refused value changes nothing");
  travel.factory();
  check(travel.point(0, 2) == 0.9765 && travel.point(1, 5) == 0.9765, t, "factory values back");
  // The travel in use: 1 - c x (1 - k) (SPD-013).
  check(near(adapt.travel(0.9765), 0.9765, 1e-12), t, "travel on the reference floor");
  check(near(adapt.travel(0.9800), 0.9800, 1e-12), t, "another point of the table");
  // The direction of a count is the one in which it moved; the speed is the
  // last commanded.
  check(bj::directionOf(-3.0) == 1 && bj::directionOf(5.0) == 0, t, "direction of a step");
  bj::LastSpeed last;
  check(last.size() == 0.0, t, "no speed before any motion");
  last.note(0.15);
  last.note(0.0);
  check(last.size() == 0.15, t, "a set-point of zero keeps the last size");
  last.note(-0.30);
  check(last.size() == 0.30, t, "the size of a backward set-point");
  // Travel summed step by step (SPD-016): a later change of the scale moves
  // nothing.
  bj::TravelSum sum;
  check(sum.travel() == 0.0, t, "no travel at start");
  check(near(sum.add(1000, 0.0004 * 0.9765), 0.3906, 1e-12), t, "step returned");
  check(near(sum.add(-500, 0.0004 * 0.9900), -0.1980, 1e-12), t, "backward with its scale");
  check(near(sum.travel(), 0.3906 - 0.1980, 1e-12), t, "sum of the steps");
  // The right side is asked more and the left less, half the steering
  // correction each.
  check(near(adapt.setpoint(0, 0.10, 0.10, 0.02), 0.10 * 0.99, 1e-12), t, "left slower");
  check(near(adapt.setpoint(1, 0.10, 0.10, 0.02), 0.10 * 1.01, 1e-12), t, "right faster");
  check(near(adapt.setpoint(1, -0.10, -0.10, 0.02), -0.10 * 1.01, 1e-12), t, "backward too");
  check(near(adapt.setpoint(1, 0.10, 0.10, -0.02), 0.10 * 0.99, 1e-12), t, "a negative one");
  check(adapt.setpoint(0, 0.10, -0.10, 0.02) == 0.10, t, "a turn on the spot is not changed");
  check(adapt.setpoint(1, 0.10, -0.10, 0.02) == -0.10, t, "a turn on the spot, right side");
  check(adapt.setpoint(1, 0.0, 0.10, 0.02) == 0.10, t, "a side at zero: not changed");
  check(adapt.setpoint(0, 0.0, 0.0, 0.02) == 0.0, t, "zero stays zero");
  // The coefficient of the terrain multiplies the loss of travel (SPD-014).
  check(adapt.setTerrain(0.5), t, "a coefficient within the limits is taken");
  check(near(adapt.travel(0.9765), 1.0 - 0.5 * 0.0235, 1e-12), t, "half the loss");
  check(near(adapt.travel(0.9900), 1.0 - 0.5 * 0.0100, 1e-12), t, "half the loss of a point");
  check(adapt.setTerrain(0.0), t, "0 is taken");
  check(adapt.travel(0.9765) == 1.0, t, "0: no loss, the nominal travel");
  check(!adapt.setTerrain(-0.01) && !adapt.setTerrain(bj::TERRAIN_MAX + 0.01), t, "limits");
  check(!adapt.setTerrain(std::nan("")), t, "not a number refused");
  check(adapt.terrain() == 0.0, t, "a refused coefficient changes nothing");
  check(bj::TERRAIN_MAX == 3.0, t, "limit of the coefficient");
  // The map follows the supply voltage (SPD-015).
  check(bj::supplyFactor(11320.0) == 1.0, t, "1 at the voltage of the map");
  check(near(bj::supplyFactor(12200.0), 11320.0 / 12200.0, 1e-12), t, "less with a full battery");
  check(bj::supplyFactor(0.0) == 1.0 && bj::supplyFactor(8999.0) == 1.0, t, "no reading: 1");
  check(bj::supplyFactor(9000.0) == 11320.0 / 9000.0, t, "from 9.0 V the voltage is used");
  check(bj::supplyFactor(20000.0) == bj::SUPPLY_FACTOR_MIN, t, "lower limit");
  bj::OutputMap map;
  const double factor = bj::supplyFactor(12059.0);
  // Measured on 2026-12-10 at 12.06 V while moving, left side: output 29.8 at a
  // windowed speed of 0.1004 m/s by the nominal travel, 0.0980 m/s true.
  check(near(map.feedForward(0, 0.0980, factor), 29.8, 0.2), t, "the measured output is found");
  check(map.feedForward(0, 2.0, factor) == 255.0, t, "full scale kept with the factor");
  check(map.feedForward(0, 0.0, factor) == 0.0, t, "zero kept with the factor");
  bj::SupplyMean mean;
  check(mean.mv() == 0.0, t, "no mean before the first reading");
  mean.add(12000.0);
  check(mean.mv() == 12000.0, t, "first reading taken whole");
  mean.add(11200.0);
  check(near(mean.mv(), 11900.0, 1e-9), t, "then one eighth of the difference per step");
  char text[192];
  travel.set(1, 1, 0.9712);
  check(
    bj::formatAdaptLine(text, sizeof(text), 162, true, 2, bj::Adaptation(), travel) > 0, t,
    "written");
  check(
    std::string(text) ==
      "{\"T\":1018,\"cmd\":162,\"ok\":1,\"ter\":2,\"c\":1.00,"
      "\"kf\":[9765,9765,9765,9765,9765,9765],"
      "\"kb\":[9765,9712,9765,9765,9765,9765]}",
    t, "text of line 1018");
  char small[32];
  check(
    bj::formatAdaptLine(small, sizeof(small), 159, true, 0, adapt, travel) < 0, t,
    "buffer too small");
}
// REQ: SPD-017 SPD-018 SPD-019 SPD-020 SPD-021
void ft_h26_heading()
{
  const char * t = "FT-H26";
  const double radians = 3.14159265358979323846 / 180.0;
  // Zero of the gyro: mean of the readings at rest, valid after 100 of them
  // (SPD-017).
  bj::GyroZero zero;
  check(!zero.valid() && zero.value() == 0.0, t, "no zero before the first reading");
  for (int i = 0; i < 99; i++) {
    zero.add(i % 2 == 0 ? 4.0 : 6.0);
  }
  check(!zero.valid(), t, "not valid after 99 readings");
  zero.add(6.0);
  check(zero.valid() && near(zero.value(), 5.0, 0.05), t, "valid after 100: their mean");
  for (int i = 0; i < 500; i++) {
    zero.add(7.0);
  }
  check(near(zero.value(), 7.0, 0.01), t, "it follows a zero that moves");
  // A reading far from the zero is the rover being moved: it is not taken
  // (SPD-017).
  check(bj::GYRO_ZERO_GATE == 8.0, t, "gate of the zero");
  check(!zero.add(7.0 + 8.1) && !zero.add(7.0 - 8.1), t, "a far reading is refused");
  check(zero.far(7.0 + 8.1) && !zero.far(7.0 + 7.9), t, "far and near told apart");
  check(near(zero.value(), 7.0, 0.01), t, "and the zero is not moved by it");
  check(zero.add(7.0 + 7.9), t, "a near one is taken");
  bj::GyroZero young;
  check(young.add(500.0), t, "before 50 readings there is no gate");
  // A zero that is wrong is found again from blocks of 250 readings at rest, whatever the
  // gate says of each (SPD-017; third review, R4-02): a steady block whose mean is a
  // possible zero and is not the zero in use starts the zero again, valid at once.
  check(
    bj::GYRO_ZERO_RELEARN == 250 && bj::GYRO_ZERO_RELEARN_MAX == 82.0 &&
      bj::GYRO_ZERO_BLOCK_SD == 4.0 && bj::GYRO_ZERO_BLOCK_DIFF == 3.0,
    t, "constants of the block");
  // Readings with the spread of the records: a pattern of mean 0 and standard deviation 2.3.
  const double spread[10] = {-3.2, 2.1, 0.4, -1.5, 3.6, -0.9, 1.8, -2.7, 2.9, -2.5};
  auto block = [&](bj::GyroZero * zero, double level, int count, double scale) {
    bool again = false;
    for (int i = 0; i < count; i++) {
      again = zero->watch(level + scale * spread[i % 10]) || again;
    }
    return again;
  };
  for (double off : {4.0, 6.0, 8.0, 10.0, 12.0, 20.0, -6.0, -20.0}) {
    bj::GyroZero moved;
    for (int i = 0; i < 200; i++) {
      moved.add(5.0);
    }
    check(!block(&moved, 5.0 + off, 249, 1.0), t, "249 readings are not a block");
    check(moved.watch(5.0 + off + spread[9]), t, "the 250th: the zero starts again");
    check(moved.valid() && near(moved.value(), 5.0 + off, 0.05), t, "from the mean, valid");
    check(!block(&moved, 5.0 + off, 250, 1.0), t, "the same level again: nothing to do");
  }
  bj::GyroZero kept;
  for (int i = 0; i < 200; i++) {
    kept.add(5.0);
  }
  check(kept.blocks() == 0, t, "no block yet");
  check(!block(&kept, 7.9, 250, 1.0), t, "a mean within 3 counts of the zero: not a new start");
  check(kept.blocks() == 1 && near(kept.value(), 7.9, 0.05), t, "but the zero is its mean");
  check(!block(&kept, 10.8, 250, 1.0), t, "2.9 counts from it: the same");
  check(block(&kept, 13.9, 250, 1.0), t, "beyond 3 counts: the zero starts again");
  check(kept.blocks() == 3, t, "three steady blocks counted");
  check(!block(&kept, 40.0, 250, 2.0), t, "a block with a deviation of 4.7 counts: handled");
  check(kept.blocks() == 3 && near(kept.value(), 13.9, 0.05), t, "not counted, zero kept");
  check(block(&kept, 40.0, 250, 1.6), t, "a deviation of 3.8 counts: steady");
  check(!block(&kept, 83.0, 250, 1.0), t, "a mean beyond 82 counts is not a zero");
  check(!block(&kept, -83.0, 250, 1.0), t, "nor one below -82 counts");
  check(block(&kept, -81.0, 250, 1.0), t, "-81 counts is a possible zero");
  check(near(kept.value(), -81.0, 0.05), t, "and it is taken");
  // A block in progress is dropped when the rover moves.
  check(!block(&kept, 20.0, 200, 1.0), t, "200 readings");
  kept.unwatch();
  check(!block(&kept, 20.0, 249, 1.0), t, "after a motion the block starts again");
  check(kept.watch(20.0 + spread[9]), t, "and ends at its own 250th reading");
  // One reading of 400 counts among the first 50, which have no gate: the mean of the 50
  // is 8 counts off; the first steady block puts it right.
  bj::GyroZero touched;
  bool again = false;
  for (int i = 0; i < 250; i++) {
    const double reading = (i == 20 ? 400.0 : 5.0) + spread[i % 10];
    if (i < 50) {
      touched.add(reading);  // later readings fall in and out of the gate: none is taken
    }
    again = touched.watch(reading) || again;
  }
  check(
    !again && std::fabs(touched.value() - 5.0) > 3.0, t, "the block of the touch is not steady");
  check(block(&touched, 5.0, 250, 1.0), t, "the next block is");
  check(touched.valid() && near(touched.value(), 5.0, 0.5), t, "a valid zero within 0.5 count");
  // What a cycle lets through of the commands of the reference (SPD-025).
  for (int command : {0, 115, 126, 130, 131, 139, 142, 143, 605}) {
    check(bj::cycleLets(command), t, "stops and readings are carried out in a cycle");
  }
  for (int command :
       {1, 2, 11, 13, 138, 100, 110, 111, 135, 242, 402, 403, 404, 408, 600, 604, 3, 900}) {
    check(!bj::cycleLets(command), t, "every other command is not");
  }
  // Every number, not a sample: the list of what is let through is the safety property.
  int let = 0;
  for (int command = -2000; command <= 70000; command++) {
    if (bj::cycleLets(command)) {
      let++;
    }
  }
  check(let == 9, t, "exactly nine commands from -2000 to 70000 are let through a cycle");
  check(!bj::cycleLets(100000) && !bj::cycleLets(-100000), t, "none far outside");
  check(bj::CAL_HOLD_LATE_M == 0.05, t, "the length counted from the hold within 0.05 m");
  check(
    bj::CAL_HEADING == 30 && bj::CAL_LIMIT == 31 && bj::CAL_HEADING_MAX_DEG == 5.0 &&
      bj::CAL_LIMIT_M == 0.3,
    t, "stops on the heading and on the correction at its limit");
  check(bj::GYRO_COUNTS_PER_DPS == 16.4, t, "scale of the gyro");
  check(near(bj::gyroRate(21.4, 5.0), 1.0, 1e-12), t, "rate in degrees per second");
  // Table of the steering correction (SPD-019, SPD-020).
  bj::TrimTable table;
  check(table.point(0) == 0.017 && table.point(3) == 0.027, t, "factory values, first points");
  check(table.point(5) == 0.020, t, "factory values, last point");
  check(near(table.value(0.125), 0.0255, 1e-12), t, "straight line between two points");
  check(bj::TrimTable::nearest(0.02) == 0 && bj::TrimTable::nearest(0.11) == 2, t, "nearest");
  check(bj::TrimTable::nearest(0.126) == 3 && bj::TrimTable::nearest(2.0) == 5, t, "nearest, up");
  check(bj::TrimTable::nearest(-0.30) == 4, t, "the size of the speed is used");
  // Learning: the point nearest to the speed moves by what the hold had to add.
  check(table.learn(0.10, 0.014), t, "a change is said");
  check(near(table.point(2), 0.014, 1e-12), t, "a run at a point: the point takes the value");
  check(!table.learn(0.10, 0.0145), t, "a change below 0.001 is not taken");
  check(near(table.point(2), 0.014, 1e-12), t, "and the point stays");
  table.learn(0.12, 0.022);
  // At 0.12 the table said 0.014 + 0.4 x (0.027 - 0.014) = 0.0192; the hold
  // found 0.022.
  check(near(table.point(2), 0.0168, 1e-12), t, "a run beside a point: the point moves as much");
  table.learn(0.50, 0.5);
  check(table.point(5) == bj::STEER_MAX, t, "a point never goes beyond the limit");
  table.learn(0.50, -0.9);
  check(table.point(5) == -bj::STEER_MAX, t, "nor below it");
  check(table.set(1, 0.03) && table.point(1) == 0.03, t, "a point set within the limit");
  check(!table.set(1, 0.11) && !table.set(6, 0.01) && table.point(1) == 0.03, t, "refused");
  check(!table.set(1, std::nan("")), t, "not a number refused");
  // Record kept in the flash: 32 bytes, checked (SPD-020).
  check(bj::TRIM_RECORD_BYTES == 32, t, "size of the record");
  uint8_t record[bj::TRIM_RECORD_BYTES];
  bj::encodeTrim(table, record);
  bj::TrimTable read;
  check(bj::decodeTrim(record, sizeof(record), &read), t, "a record is read back");
  check(near(read.point(2), 0.0168, 1e-7) && near(read.point(1), 0.03, 1e-7), t, "its values");
  record[9] ^= 0x10;
  bj::TrimTable untouched;
  check(!bj::decodeTrim(record, sizeof(record), &untouched), t, "a changed byte is seen");
  check(untouched.point(2) == 0.024, t, "and the table is left as it was");
  record[9] ^= 0x10;
  check(!bj::decodeTrim(record, sizeof(record) - 1, &untouched), t, "a short record is refused");
  record[0] ^= 0xFF;
  check(!bj::decodeTrim(record, sizeof(record), &untouched), t, "another mark is refused");
  table.factory();
  check(table.point(2) == 0.024 && table.point(5) == 0.020, t, "back to the factory values");
  // Heading hold (SPD-018): the correction starts at the value of the table.
  check(bj::HOLD_KP == 2.0 && bj::HOLD_KI == 2.0 && bj::STEER_MAX == 0.10, t, "gains and limit");
  // Gains of the hold by the speed (SPD-018, FT-H40): as they are from 0.20 m/s, both times
  // the inverse of the speed below it, at most twice.
  check(bj::HOLD_FACTOR_SPEED == 0.20 && bj::HOLD_FACTOR_MAX == 2.0, t, "speed and largest factor");
  check(
    bj::holdFactor(0.50) == 1.0 && bj::holdFactor(0.30) == 1.0 && bj::holdFactor(0.20) == 1.0, t,
    "factor from 0.20 m/s");
  check(bj::holdFactor(static_cast<double>(0.20f)) == 1.0, t, "factor at 0.20 in single precision");
  check(
    near(bj::holdFactor(0.15), 0.20 / 0.15, 1e-12) &&
      near(bj::holdFactor(0.11), 0.20 / 0.11, 1e-12),
    t, "factor at 0.15 and 0.11 m/s");
  check(
    bj::holdFactor(0.10) == 2.0 && near(bj::holdFactor(static_cast<double>(0.10f)), 2.0, 1e-7) &&
      bj::holdFactor(0.05) == 2.0 && bj::holdFactor(0.04) == 2.0 && bj::holdFactor(0.0) == 2.0,
    t, "largest factor from 0.10 m/s down");
  check(
    bj::holdFactor(-0.05) == 2.0 && bj::holdFactor(-0.30) == 1.0 &&
      near(bj::holdFactor(-0.15), 0.20 / 0.15, 1e-12),
    t, "factor going backward");
  check(bj::holdFactor(std::nan("")) == 1.0, t, "factor for a value that is not a number");
  {
    const double half_degree = 0.5 * 0.017453292519943295;
    bj::HeadingHold slow;
    slow.begin(0.0, 0.05);
    slow.turn(0.5, 0.0, 1);
    check(near(slow.correction(), -4.0 * half_degree, 1e-12), t, "hold at 0.05 m/s: Kp times 2");
    slow.turn(0.0, 0.1, 1);
    check(
      near(slow.integral(), -4.0 * half_degree * 0.1, 1e-12) &&
        near(slow.correction(), -4.0 * half_degree * 0.1 - 4.0 * half_degree, 1e-12),
      t, "hold at 0.05 m/s: Ki times 2");
    slow.turn(1.5, 0.0, 1);
    check(slow.correction() == -0.10, t, "the limit of the correction holds");
    bj::HeadingHold middle;
    middle.begin(0.0, 0.15);
    middle.turn(0.5, 0.1, 1);
    const double f = 0.20 / 0.15;
    check(
      near(middle.integral(), -2.0 * f * half_degree * 0.1, 1e-12) &&
        near(middle.correction(), middle.integral() - 2.0 * f * half_degree, 1e-12),
      t, "hold at 0.15 m/s: both gains times 1.33");
    bj::HeadingHold fast;
    fast.begin(0.0, 0.30);
    fast.turn(0.5, 0.1, 1);
    check(
      near(fast.integral(), -2.0 * half_degree * 0.1, 1e-12) &&
        near(fast.correction(), fast.integral() - 2.0 * half_degree, 1e-12),
      t, "hold at 0.30 m/s: the gains as they are");
    bj::HeadingHold plain;
    plain.begin(0.0);
    plain.turn(0.5, 0.1, 1);
    check(
      near(plain.integral(), fast.integral(), 1e-15) &&
        near(plain.correction(), fast.correction(), 1e-15),
      t, "no speed given: the gains as they are");
    bj::HeadingHold backward;
    backward.begin(0.0, -0.05);
    backward.turn(0.5, 0.1, -1);
    check(
      near(backward.integral(), 4.0 * half_degree * 0.1, 1e-12) &&
        near(backward.correction(), backward.integral() + 4.0 * half_degree, 1e-12),
      t, "backward at 0.05 m/s");
    backward.begin(0.0, 0.30);
    backward.turn(0.5, 0.0, 1);
    check(
      near(backward.correction(), -2.0 * half_degree, 1e-12), t,
      "a new hold takes the factor of its own speed");
  }
  bj::HeadingHold hold;
  hold.begin(0.024);
  check(hold.correction() == 0.024 && hold.headingDeg() == 0.0, t, "start at the table");
  check(hold.distance() == 0.0, t, "no distance at the start");
  // 1 degree per second to the left for 1 s at 0.10 m/s: heading 1 degree, 0.1
  // m.
  for (int i = 0; i < 50; i++) {
    hold.step(1.0, 0.020, 0.002, 1);
  }
  check(near(hold.headingDeg(), 1.0, 1e-9), t, "heading integrated from the rate");
  check(near(hold.distance(), 0.1, 1e-9), t, "distance summed");
  // The integral term fell by Ki x heading x travel, summed: 0.51 degree x 0.1
  // m in all.
  check(near(hold.integral(), 0.024 - 2.0 * 0.51 * radians * 0.1, 1e-9), t, "integral term");
  check(
    near(hold.correction(), hold.integral() - 2.0 * radians, 1e-12), t,
    "to the left of the line: less to the right side");
  // Going backward the same error asks the opposite correction.
  bj::HeadingHold back;
  back.begin(0.0);
  for (int i = 0; i < 50; i++) {
    back.step(1.0, 0.020, 0.002, -1);
  }
  check(near(back.integral(), 2.0 * 0.51 * radians * 0.1, 1e-9), t, "backward: integral reversed");
  check(near(back.correction(), back.integral() + 2.0 * radians, 1e-12), t, "backward: sign");
  // The correction stays within its limit, and the integral does not run away.
  bj::HeadingHold far;
  far.begin(0.0);
  for (int i = 0; i < 5000; i++) {
    far.step(-20.0, 0.020, 0.002, 1);
  }
  check(far.correction() == bj::STEER_MAX, t, "limited at the top");
  check(far.integral() == bj::STEER_MAX, t, "integral limited");
  check(!far.converged(), t, "a hold at the limit has found nothing");
  // What a hold found may be learned only when it has settled (SPD-019).
  check(bj::LEARN_DISTANCE_M == 0.5 && bj::LEARN_SETTLED_M == 0.3, t, "travel to learn");
  check(bj::LEARN_HEADING_DEG == 0.2, t, "heading to learn");
  bj::HeadingHold calm;
  calm.begin(0.02);
  for (int i = 0; i < 240; i++) {
    calm.step(0.0, 0.020, 0.002, 1);
  }
  check(!calm.converged(), t, "0.48 m: too short");
  for (int i = 0; i < 20; i++) {
    calm.step(0.0, 0.020, 0.002, 1);
  }
  check(calm.converged(), t, "0.52 m on the line: settled");
  calm.step(15.0, 0.020, 0.002, 1);  // 0.3 degree in one step
  check(!calm.converged(), t, "off the line by more than 0.2 degree: not settled");
  for (int i = 0; i < 149; i++) {
    calm.step(i == 0 ? -15.0 : 0.0, 0.020, 0.002, 1);
  }
  check(!calm.converged(), t, "0.298 m back on the line: not yet");
  calm.step(0.0, 0.020, 0.002, 1);
  calm.step(0.0, 0.020, 0.002, 1);
  check(calm.converged(), t, "0.3 m back on the line: settled again");
  // A rover that drifts to the right by 0.040 per metre and answers 1.6 per
  // metre per unit commanded (measured on 2026-12-10, BJ-FST-001 chapter 13):
  // the hold brings the heading back and finds the correction.
  bj::HeadingHold loop;
  loop.begin(0.0);
  double worst = 0.0;
  for (int i = 0; i < 1500; i++) {
    const double curvature = 1.6 * loop.correction() - 0.040;  // per metre, to the left
    loop.step(curvature * 0.10 / radians, 0.020, 0.002, 1);
    worst = std::fabs(loop.headingDeg()) > worst ? std::fabs(loop.headingDeg()) : worst;
  }
  check(worst < 1.0, t, "the heading never leaves the line by 1 degree");
  check(std::fabs(loop.headingDeg()) < 0.05, t, "after 3 m the heading is back");
  check(near(loop.integral(), 0.040 / 1.6, 0.001), t, "and the correction found is the drift");
  check(loop.converged(), t, "and it is settled");
  // The same rover going backward: a faster right side now turns it to the
  // right, and the same drag bends the path the other way. The hold must still
  // bring the heading back.
  bj::HeadingHold reverse;
  reverse.begin(0.0);
  worst = 0.0;
  for (int i = 0; i < 1500; i++) {
    const double curvature = -1.6 * reverse.correction() + 0.040;  // per metre of travel
    reverse.step(curvature * 0.10 / radians, 0.020, 0.002, -1);
    worst = std::fabs(reverse.headingDeg()) > worst ? std::fabs(reverse.headingDeg()) : worst;
  }
  check(worst < 1.0, t, "backward: the heading never leaves the line by 1 degree");
  check(std::fabs(reverse.headingDeg()) < 0.05, t, "backward: the heading is back");
  check(near(reverse.integral(), 0.040 / 1.6, 0.001), t, "backward: the correction is found");
  // With the wrong sign the same rover runs away: the test above cannot pass by
  // chance.
  bj::HeadingHold wrong;
  wrong.begin(0.0);
  for (int i = 0; i < 1500; i++) {
    const double curvature = -1.6 * wrong.correction() + 0.040;
    wrong.step(curvature * 0.10 / radians, 0.020, 0.002, 1);
  }
  check(std::fabs(wrong.headingDeg()) > 5.0, t, "the forward law going backward diverges");
  // What a hold says of itself for the record of a leg (SPD-026): root mean
  // square of the heading after the first 0.3 m, side shift, and whether a leg
  // of a cycle teaches.
  bj::HeadingHold leg;
  leg.begin(0.02);
  for (int i = 0; i < 140; i++) {
    leg.step(i < 50 ? 25.0 : 0.0, 0.020, 0.002,
             1);  // 0.5 degree a step for the first 0.1 m
  }
  check(near(leg.headingDeg(), 25.0, 1e-9), t, "25 degrees after the first 0.1 m");
  check(leg.rmsDeg() == 0.0, t, "no root mean square in the first 0.28 m");
  for (int i = 0; i < 110; i++) {
    leg.step(0.0, 0.020, 0.002, 1);
  }
  check(near(leg.rmsDeg(), 25.0, 1e-6), t, "root mean square of a steady heading");
  // Side shift: heading x travel, to the left positive going forward.
  bj::HeadingHold shift;
  shift.begin(0.0);
  shift.step(50.0, 0.020, 0.0, 1);  // 1 degree, no travel
  for (int i = 0; i < 500; i++) {
    shift.step(0.0, 0.020, 0.002, 1);
  }
  check(near(shift.shiftM(), 1.0 * radians * 1.0, 1e-4), t, "1 degree over 1 m: 17 mm to the left");
  bj::HeadingHold shift_back;
  shift_back.begin(0.0);
  shift_back.step(50.0, 0.020, 0.0, -1);
  for (int i = 0; i < 500; i++) {
    shift_back.step(0.0, 0.020, 0.002, -1);
  }
  check(near(shift_back.shiftM(), -1.0 * radians * 1.0, 1e-4), t, "backward: to the other side");
  // In a cycle a leg teaches after 0.5 m whatever the heading, unless at the
  // limit (SPD-019).
  bj::HeadingHold taught;
  taught.begin(0.02);
  for (int i = 0; i < 249; i++) {
    taught.step(0.5, 0.020, 0.002, 1);
  }
  check(!taught.taught() && !taught.converged(), t, "0.498 m: too short for both rules");
  taught.step(0.5, 0.020, 0.002, 1);
  taught.step(0.5, 0.020, 0.002, 1);
  check(
    taught.taught() && !taught.converged(), t, "0.5 m off the line: the rule of the cycle only");
  check(!far.taught(), t, "a hold at the limit teaches nothing in a cycle either");
  // The calibration of a terrain and its factory values (SPD-019, SPD-020,
  // SPD-023).
  bj::Calibration cal;
  check(cal.terrain() == 0 && cal.revision() == 0, t, "terrain 0 in use, nothing changed");
  check(
    cal.active().trim[0].point(2) == 0.024 && cal.active().trim[1].point(2) == 0.024, t,
    "both tables of the correction at the factory values");
  char text[320];
  bj::TrimTable backward;
  backward.set(1, 0.0312);
  check(
    bj::formatHeadingLine(
      text, sizeof(text), 161, true, 30, true, true, 4.87, 2, 1, -0.25, 0.0141, bj::TrimTable(),
      backward, true) > 0,
    t, "line written");
  check(
    std::string(text) ==
      "{\"T\":1019,\"cmd\":161,\"ok\":1,\"st\":30,"
      "\"hold\":1,\"zv\":1,\"zero\":4.87,"
      "\"ter\":2,\"d\":1,\"th\":-0.25,\"u\":141,\"tr\":["
      "170,190,240,270,240,200],"
      "\"tb\":[170,312,240,270,240,200],\"saved\":1,"
      "\"fu\":1,\"fz\":0,\"gb\":0,\"ge\":0,\"kf\":0,\"uf\":255,\"nf\":0,"
      "\"kb\":0,\"ub\":255,\"nb\":0,\"bt\":0,\"bf\":0,\"bb\":0}",
    t, "text of line 1019");
  // The fused heading in line 1019 (SPD-029): switched off, used in the last hold, the bias
  // found, the times the encoders started again, the side balance of each direction with its
  // uncertainty and its legs.
  bj::TerrainProfile with_balances;
  with_balances.balance[0] = -0.0165;
  with_balances.balance_quality[0] = 30;
  with_balances.balance_legs[0] = 4;
  with_balances.balance[1] = -0.0231;
  with_balances.balance_quality[1] = 22;
  with_balances.balance_legs[1] = 8;
  bj::formatHeadingLine(
    text, sizeof(text), 160, true, 20, true, true, 4.87, 0, 0, 0.0, 0.0, bj::TrimTable(),
    bj::TrimTable(), false, false, 2, -0.0484, 2, &with_balances);
  check(
    std::string(text).find(
      "\"saved\":0,\"fu\":0,\"fz\":2,\"gb\":-48,\"ge\":2,\"kf\":-1650,\"uf\":30,\"nf\":4,"
      "\"kb\":-2310,\"ub\":22,\"nb\":8,\"bt\":0,\"bf\":0,\"bb\":0}") != std::string::npos,
    t, "the fused heading and the two balances in line 1019");
  // The side balances given by the host in line 1019 (SPD-031, FT-H41).
  bj::formatHeadingLine(
    text, sizeof(text), 160, true, 20, true, true, 4.87, 0, 0, 0.0, 0.0, bj::TrimTable(),
    bj::TrimTable(), false, true, 0, 0.0, 0, &with_balances, true, -0.018, -0.01);
  check(
    std::string(text).find("\"nb\":8,\"bt\":1,\"bf\":-1800,\"bb\":-1000}") != std::string::npos, t,
    "the balances given by the host in line 1019");
  double given = 9.0;
  check(
    bj::balanceOfField(-1800, &given) && near(given, -0.018, 1e-12) &&
      bj::balanceOfField(0, &given) && given == 0.0 && bj::balanceOfField(5000, &given) &&
      near(given, 0.05, 1e-12) && bj::balanceOfField(-5000, &given) && near(given, -0.05, 1e-12),
    t, "a balance given within its limits is taken");
  given = 9.0;
  check(
    !bj::balanceOfField(5001, &given) && !bj::balanceOfField(-5001, &given) &&
      !bj::balanceOfField(bj::BALANCE_FIELD_NONE, &given) && given == 9.0,
    t, "one beyond its limits, or a field that is not there, is refused and nothing is written");
  char small[32];
  check(
    bj::formatHeadingLine(
      small, sizeof(small), 161, true, 30, true, true, 0.0, 0, 0, 0.0, 0.0, bj::TrimTable(),
      bj::TrimTable(), true) < 0,
    t, "buffer too small said");
}

// REQ: SPD-020 SPD-028
void ft_h28_record()
{
  const char * t = "FT-H28";
  check(bj::CALIBRATION_RECORD_BYTES == 782, t, "size of the record");
  check(bj::CALIBRATION_BLOCK_BYTES == 154, t, "size of the block of a terrain");
  // The check sum is a CRC-32 (review R2-18): the known value of "123456789".
  check(
    bj::crc32(reinterpret_cast<const uint8_t *>("123456789"), 9) == 0xCBF43926U, t,
    "CRC-32 of the standard test text");
  bj::Calibration cal;
  // Every terrain gets values of its own, so that a swap of two fields is seen.
  for (uint8_t ter = 0; ter < bj::TERRAINS; ter++) {
    bj::TerrainProfile & profile = cal.profile(ter);
    for (uint8_t d = 0; d < 2; d++) {
      for (uint8_t i = 0; i < bj::ADAPT_POINTS; i++) {
        profile.trim[d].set(i, 0.001 * (1 + ter) + 0.01 * d + 0.002 * i);
        profile.travel.set(d, i, 0.95 + 0.01 * ter + 0.005 * d + 0.001 * i);
        profile.quality[d][i] = static_cast<uint8_t>(10 * ter + 6 * d + i);
      }
      profile.map.set(d, 10.0 + ter + d, 200.0 + ter, 12.0 + ter + d, 210.0 + ter);
    }
    profile.set_bits = static_cast<uint16_t>(0x1000 + ter);
    // Side balances of its own for four terrains, forward and, for three, backward; none
    // for the last.
    if (ter < 4) {
      profile.balance[0] = -0.010 - 0.002 * ter;
      profile.balance_quality[0] = static_cast<uint8_t>(10 + ter);
      profile.balance_legs[0] = static_cast<uint8_t>(1 + ter);
    }
    if (ter < 3) {
      profile.balance[1] = -0.020 - 0.002 * ter;
      profile.balance_quality[1] = static_cast<uint8_t>(20 + ter);
      profile.balance_legs[1] = static_cast<uint8_t>(6 + ter);
    }
  }
  check(cal.select(3), t, "terrain 3 chosen");
  uint8_t record[bj::CALIBRATION_RECORD_BYTES];
  bj::encodeCalibration(cal, record);
  check(std::memcmp(record, "BJC3", 4) == 0, t, "mark of the record");
  bj::Calibration read;
  check(
    bj::decodeCalibration(record, sizeof(record), &read) == bj::RECORD_FULL, t,
    "a record is read back");
  check(read.terrain() == 3, t, "terrain in use read back");
  bool same = true;
  for (uint8_t ter = 0; ter < bj::TERRAINS; ter++) {
    const bj::TerrainProfile & a = cal.profile(ter);
    const bj::TerrainProfile & b = read.profile(ter);
    for (uint8_t d = 0; d < 2; d++) {
      for (uint8_t i = 0; i < bj::ADAPT_POINTS; i++) {
        same = same && near(a.trim[d].point(i), b.trim[d].point(i), 1e-7);
        same = same && near(a.travel.point(d, i), b.travel.point(d, i), 1e-7);
        same = same && a.quality[d][i] == b.quality[d][i];
      }
      for (uint8_t side = 0; side < 2; side++) {
        same = same && near(a.map.side(d, side).offset, b.map.side(d, side).offset, 1e-5);
        same = same && near(a.map.side(d, side).slope, b.map.side(d, side).slope, 1e-4);
      }
    }
    same = same && a.set_bits == b.set_bits;
    for (uint8_t d = 0; d < 2; d++) {
      same = same && near(a.balance[d], b.balance[d], 1e-9);
      same = same && a.balance_quality[d] == b.balance_quality[d];
      same = same && a.balance_legs[d] == b.balance_legs[d];
    }
  }
  check(same, t, "every value of the five terrains read back");
  check(
    read.profile(2).balance_quality[0] == 12 && near(read.profile(2).balance[0], -0.014, 1e-9) &&
      read.profile(2).balance_legs[0] == 3 && read.profile(2).balance_quality[1] == 22 &&
      near(read.profile(2).balance[1], -0.024, 1e-9) && read.profile(2).balance_legs[1] == 8,
    t, "the two side balances of a terrain read back, with their legs");
  check(
    read.profile(3).balance_legs[0] == 4 && read.profile(3).balance_legs[1] == 0 &&
      read.profile(3).balance_quality[1] == bj::QUALITY_NONE && read.profile(3).balance[1] == 0.0 &&
      read.profile(4).balance_legs[0] == 0 &&
      read.profile(4).balance_quality[0] == bj::QUALITY_NONE && read.profile(4).balance[0] == 0.0 &&
      read.profile(4).balance_legs[1] == 0,
    t, "one direction known with the other not, and none where there was none");
  check(read.revision() == 0, t, "a calibration just read is not a changed one");
  // Every refusal leaves the calibration as it was.
  bj::Calibration untouched;
  record[100] ^= 0x10;
  check(
    bj::decodeCalibration(record, sizeof(record), &untouched) == bj::RECORD_NONE, t,
    "a changed byte is seen");
  record[100] ^= 0x10;
  check(
    bj::decodeCalibration(record, sizeof(record) - 1, &untouched) == bj::RECORD_NONE, t,
    "a short record is refused");
  record[0] ^= 0xFF;
  check(
    bj::decodeCalibration(record, sizeof(record), &untouched) == bj::RECORD_NONE, t,
    "another mark is refused");
  record[0] ^= 0xFF;
  // Two different bytes exchanged, 32 apart and 1 apart: seen by the check sum.
  for (size_t apart : {static_cast<size_t>(32), static_cast<size_t>(1)}) {
    size_t at = 8;
    for (; record[at] == record[at + apart]; at++) {
    }
    std::swap(record[at], record[at + apart]);
    check(
      bj::decodeCalibration(record, sizeof(record), &untouched) == bj::RECORD_NONE, t,
      "two bytes exchanged are seen");
    std::swap(record[at], record[at + apart]);
  }
  check(
    bj::decodeCalibration(record, sizeof(record), &untouched) == bj::RECORD_FULL, t,
    "the record put back is good again");
  untouched = bj::Calibration();
  check(
    untouched.terrain() == 0 && untouched.active().trim[0].point(2) == 0.024 &&
      untouched.active().travel.point(0, 0) == 0.9765,
    t, "and the calibration is left as it was");
  // A value outside its limits is refused also with a good check sum.
  struct Bad
  {
    const char * what;
    uint8_t terrain;
    int kind;
  };
  const Bad bad[] = {
    {"a correction beyond its limit", 1, 0},
    {"a travel beyond its limit", 2, 1},
    {"an offset beyond its limit", 4, 2},
    {"a slope of zero", 0, 3},
    {"a terrain in use that does not exist", 0, 4},
    {"an uncertainty that is neither 0 to 250 nor 255", 3, 5},
    {"a bit of what was set that does not exist", 2, 6},
    {"a side balance with no leg behind it", 1, 7},
    {"an uncertainty of the balance of zero", 2, 14},
    {"a leg behind a side balance that is not known", 4, 15},
    {"a side balance backward with no leg behind it", 1, 17},
    {"nine legs behind a side balance", 0, 18},
    {"a side balance backward beyond its limit", 2, 19},
    {"a leg behind a side balance backward that is not known", 3, 20},
    {"an uncertainty of the balance backward of 252", 0, 21},
    {"a side balance backward with no uncertainty", 3, 22},
    {"a side balance beyond its limit on the other side", 0, 16},
    {"an uncertainty of the balance that is neither 0 to 250 nor 255", 3, 9},
    {"a side balance beyond its limit", 2, 12},
    {"a side balance with no uncertainty", 4, 13},
    {"the first byte of the head that shall be zero", 0, 10},
    {"the last byte of the head that shall be zero", 0, 11},
    {"a byte of the head that shall be zero", 0, 8},
  };
  for (const Bad & item : bad) {
    bj::Calibration wrong = cal;
    uint8_t raw[bj::CALIBRATION_RECORD_BYTES];
    bj::encodeCalibration(wrong, raw);
    const size_t block = 8 + 154 * static_cast<size_t>(item.terrain);
    const size_t tail = block + 136;
    const float balance_outside = 0.0502f;
    const float balance_below = -0.0502f;
    const float outside[4] = {0.25f, 1.20f, 61.0f, 0.0f};
    const size_t at[4] = {block + 4 * 3, block + 4 * 14, block + 4 * 24, block + 4 * 25};
    if (item.kind == 4) {
      raw[4] = 5;
    } else if (item.kind == 5) {
      raw[tail + 7] = 253;
    } else if (item.kind == 6) {
      raw[tail + 13] |= 0x40;
    } else if (item.kind == 7) {
      raw[tail + 15] = 0;
    } else if (item.kind == 14) {
      raw[tail + 14] = 0;
    } else if (item.kind == 15) {
      raw[tail + 15] = 1;
    } else if (item.kind == 17) {
      raw[tail + 17] = 0;
    } else if (item.kind == 18) {
      raw[tail + 15] = 9;
    } else if (item.kind == 19) {
      std::memcpy(raw + block + 4 * 33, &balance_outside, 4);
    } else if (item.kind == 20) {
      raw[tail + 17] = 1;
    } else if (item.kind == 21) {
      raw[tail + 16] = 252;
    } else if (item.kind == 22) {
      std::memcpy(raw + block + 4 * 33, &balance_below, 4);  // terrain 3 has none backward
    } else if (item.kind == 16) {
      std::memcpy(raw + block + 4 * 32, &balance_below, 4);
    } else if (item.kind == 8) {
      raw[6] = 1;
    } else if (item.kind == 9) {
      raw[tail + 14] = 251;
    } else if (item.kind == 12) {
      std::memcpy(raw + block + 4 * 32, &balance_outside, 4);
    } else if (item.kind == 13) {
      std::memcpy(raw + block + 4 * 32, &balance_outside, 4);  // terrain 4 has none
    } else if (item.kind == 10) {
      raw[5] = 1;
    } else if (item.kind == 11) {
      raw[7] = 0x10;
    } else {
      std::memcpy(raw + at[item.kind], &outside[item.kind], 4);
    }
    const uint32_t sum = bj::calibrationChecksum(raw);
    for (uint8_t byte = 0; byte < 4; byte++) {
      raw[bj::CALIBRATION_RECORD_BYTES - 4 + byte] = static_cast<uint8_t>(sum >> (8 * byte));
    }
    bj::Calibration target;
    check(
      bj::decodeCalibration(raw, sizeof(raw), &target) == bj::RECORD_NONE &&
        target.terrain() == 0 && target.active().trim[0].point(3) == 0.027,
      t, item.what);
  }
  // A record of the form before the side balance (mark "BJC1", 732 bytes, 144 per terrain):
  // the whole calibration with no side balance, told apart so that it is written again.
  check(bj::CALIBRATION_RECORD_BYTES_1 == 732, t, "size of the record before the side balance");
  uint8_t earlier[bj::CALIBRATION_RECORD_BYTES_1] = {};
  const auto sealEarlier = [&earlier]() {
    const uint32_t sum = bj::crc32(earlier, sizeof(earlier) - 4);
    for (uint8_t byte = 0; byte < 4; byte++) {
      earlier[sizeof(earlier) - 4 + byte] = static_cast<uint8_t>(sum >> (8 * byte));
    }
  };
  std::memcpy(earlier, "BJC1", 4);
  earlier[4] = record[4];
  for (size_t ter = 0; ter < bj::TERRAINS; ter++) {
    std::memcpy(earlier + 8 + 144 * ter, record + 8 + 154 * ter, 128);             // 32 values
    std::memcpy(earlier + 8 + 144 * ter + 128, record + 8 + 154 * ter + 136, 14);  // the rest
  }
  sealEarlier();
  bj::Calibration from_earlier;
  check(
    bj::decodeCalibration(earlier, sizeof(earlier), &from_earlier) == bj::RECORD_BEFORE, t,
    "a record of the form before the side balance is told apart");
  bool carried = from_earlier.terrain() == 3;
  for (uint8_t ter = 0; ter < bj::TERRAINS; ter++) {
    const bj::TerrainProfile & a = cal.profile(ter);
    const bj::TerrainProfile & b = from_earlier.profile(ter);
    for (uint8_t d = 0; d < 2; d++) {
      for (uint8_t i = 0; i < bj::ADAPT_POINTS; i++) {
        carried = carried && near(a.trim[d].point(i), b.trim[d].point(i), 1e-7);
        carried = carried && near(a.travel.point(d, i), b.travel.point(d, i), 1e-7);
        carried = carried && a.quality[d][i] == b.quality[d][i];
      }
      carried = carried && near(a.map.side(d, 1).slope, b.map.side(d, 1).slope, 1e-4);
    }
    carried = carried && a.set_bits == b.set_bits;
    for (uint8_t d = 0; d < 2; d++) {
      carried = carried && b.balance[d] == 0.0 && b.balance_quality[d] == bj::QUALITY_NONE;
      carried = carried && b.balance_legs[d] == 0;
    }
  }
  check(carried, t, "its five terrains are read, with no side balance");
  bj::Calibration not_read;
  check(
    bj::decodeCalibration(earlier, sizeof(earlier) - 1, &not_read) == bj::RECORD_NONE, t,
    "a short record of that form is refused");
  earlier[8 + 144 + 128 + 14] = 1;
  sealEarlier();
  check(
    bj::decodeCalibration(earlier, sizeof(earlier), &not_read) == bj::RECORD_NONE, t,
    "in that form the two last bytes of a terrain shall be zero");
  earlier[8 + 144 + 128 + 14] = 0;
  earlier[8 + 144 + 128 + 15] = 1;
  sealEarlier();
  check(
    bj::decodeCalibration(earlier, sizeof(earlier), &not_read) == bj::RECORD_NONE, t,
    "the last of the two as well");
  earlier[8 + 144 + 128 + 15] = 0;
  sealEarlier();
  earlier[200] ^= 0x04;
  check(
    bj::decodeCalibration(earlier, sizeof(earlier), &not_read) == bj::RECORD_NONE &&
      not_read.terrain() == 0,
    t, "a damaged record of that form is refused");
  // A record of the form of now cut to the length of a form before is refused.
  check(
    bj::decodeCalibration(record, bj::CALIBRATION_RECORD_BYTES_1, &not_read) == bj::RECORD_NONE, t,
    "a record of now that is short is refused");
  check(
    bj::decodeCalibration(record, bj::CALIBRATION_RECORD_BYTES_2, &not_read) == bj::RECORD_NONE, t,
    "also when cut to the length of the form with one balance");
  // A record of the form of WV 0.96 BJ 0.9.4 to 0.9.6 (mark "BJC2", 752 bytes, 148 per
  // terrain, one side balance for both directions): the whole calibration but the balance,
  // which is not carried (FW-D-075); told apart so that it is written again.
  check(bj::CALIBRATION_RECORD_BYTES_2 == 752, t, "size of the record with one side balance");
  uint8_t second[bj::CALIBRATION_RECORD_BYTES_2] = {};
  const auto sealSecond = [&second]() {
    const uint32_t sum = bj::crc32(second, sizeof(second) - 4);
    for (uint8_t byte = 0; byte < 4; byte++) {
      second[sizeof(second) - 4 + byte] = static_cast<uint8_t>(sum >> (8 * byte));
    }
  };
  std::memcpy(second, "BJC2", 4);
  second[4] = record[4];
  const float one_balance = -0.0156f;
  for (size_t ter = 0; ter < bj::TERRAINS; ter++) {
    std::memcpy(second + 8 + 148 * ter, record + 8 + 154 * ter, 128);             // 32 values
    std::memcpy(second + 8 + 148 * ter + 132, record + 8 + 154 * ter + 136, 14);  // 14 bytes
    second[8 + 148 * ter + 132 + 14] = bj::QUALITY_NONE;
  }
  std::memcpy(second + 8 + 128, &one_balance, 4);  // terrain 0: -1.56 percent from 4 cycles
  second[8 + 132 + 14] = 9;
  second[8 + 132 + 15] = 4;
  sealSecond();
  bj::Calibration from_second;
  check(
    bj::decodeCalibration(second, sizeof(second), &from_second) == bj::RECORD_BEFORE, t,
    "a record of the form with one side balance is told apart");
  bool taken = from_second.terrain() == 3;
  for (uint8_t ter = 0; ter < bj::TERRAINS; ter++) {
    const bj::TerrainProfile & a = cal.profile(ter);
    const bj::TerrainProfile & b = from_second.profile(ter);
    for (uint8_t d = 0; d < 2; d++) {
      for (uint8_t i = 0; i < bj::ADAPT_POINTS; i++) {
        taken = taken && near(a.trim[d].point(i), b.trim[d].point(i), 1e-7);
        taken = taken && near(a.travel.point(d, i), b.travel.point(d, i), 1e-7);
        taken = taken && a.quality[d][i] == b.quality[d][i];
      }
      taken = taken && near(a.map.side(d, 1).slope, b.map.side(d, 1).slope, 1e-4);
      taken = taken && b.balance[d] == 0.0 && b.balance_quality[d] == bj::QUALITY_NONE;
      taken = taken && b.balance_legs[d] == 0;
    }
    taken = taken && a.set_bits == b.set_bits;
  }
  check(taken, t, "its five terrains are read, and its one balance is not carried");
  check(
    bj::decodeCalibration(second, sizeof(second) - 1, &not_read) == bj::RECORD_NONE, t,
    "a short record of that form is refused");
  second[8 + 132 + 14] = 0;
  sealSecond();
  check(
    bj::decodeCalibration(second, sizeof(second), &not_read) == bj::RECORD_NONE, t,
    "a record of that form against its own rules is refused (an uncertainty of zero)");
  second[8 + 132 + 14] = 9;
  sealSecond();
  second[300] ^= 0x04;
  check(
    bj::decodeCalibration(second, sizeof(second), &not_read) == bj::RECORD_NONE &&
      not_read.terrain() == 0,
    t, "a damaged record of that form is refused");
  // A record of the form of WV 0.96 BJ 0.9.3: the forward table of terrain 0,
  // the rest factory.
  bj::TrimTable old;
  old.set(2, 0.0333);
  uint8_t old_record[bj::TRIM_RECORD_BYTES];
  bj::encodeTrim(old, old_record);
  bj::Calibration from_old;
  from_old.select(2);
  check(
    bj::decodeCalibration(old_record, sizeof(old_record), &from_old) == bj::RECORD_OLD, t,
    "a record of the old form is told apart");
  check(near(from_old.profile(0).trim[0].point(2), 0.0333, 1e-7), t, "forward table of terrain 0");
  check(from_old.profile(0).trim[1].point(2) == 0.024, t, "backward table at the factory values");
  check(from_old.profile(1).trim[0].point(2) == 0.024, t, "the other terrains at the factory");
  check(from_old.terrain() == 0, t, "terrain 0 in use after an old record");
  check(
    from_old.profile(0).quality[0][2] == bj::QUALITY_NONE, t,
    "no uncertainty value in an old record");
  old_record[9] ^= 0x01;
  bj::Calibration kept;
  check(
    bj::decodeCalibration(old_record, sizeof(old_record), &kept) == bj::RECORD_NONE, t,
    "a damaged record of the old form is refused");
  check(bj::decodeCalibration(old_record, 0, &kept) == bj::RECORD_NONE, t, "no record at all");
}

// REQ: SPD-023 SPD-024 SPD-025 SPD-026 SPD-027 DSP-021
void ft_h29_calibration_logic()
{
  const char * t = "FT-H29";
  // Five terrains, with their names (SPD-023).
  check(bj::TERRAINS == 5, t, "five terrains");
  const char * names[5] = {"HARD FLOOR", "CARPET", "ASPHALT", "GRASS", "GRAVEL"};
  bool named = true;
  for (uint8_t ter = 0; ter < 5; ter++) {
    named = named && std::string(bj::terrainName(ter)) == names[ter];
    named = named && std::strlen(bj::terrainName(ter)) <= bj::SCREEN_TEXT_MAX;
  }
  check(named, t, "names of the terrains, each fitting beside the icon");
  check(std::string(bj::terrainName(5)) == "?", t, "a terrain that does not exist has no name");
  bj::Calibration cal;
  bool factory = true;
  for (uint8_t ter = 0; ter < 5; ter++) {
    const bj::TerrainProfile & profile = cal.profile(ter);
    for (uint8_t d = 0; d < 2; d++) {
      for (uint8_t i = 0; i < bj::ADAPT_POINTS; i++) {
        factory = factory && profile.trim[d].point(i) == bj::TRIM_FACTORY[i];
        factory = factory && profile.travel.point(d, i) == 0.9765;
        factory = factory && profile.quality[d][i] == bj::QUALITY_NONE;
      }
      factory = factory && profile.map.side(d, 0).offset == 11.5;
    }
    factory = factory && profile.set_bits == 0;
  }
  check(factory, t, "factory values of every terrain: nothing calibrated, nothing set");
  check(bj::QUALITY_NONE == 255 && bj::QUALITY_MAX == 250, t, "marks of the uncertainty");
  // Choice of the terrain in use, and the count of the changes.
  check(cal.select(4) && cal.terrain() == 4 && cal.revision() == 1, t, "a terrain chosen");
  check(cal.select(4) && cal.revision() == 1, t, "the same terrain again changes nothing");
  check(!cal.select(5) && cal.terrain() == 4 && cal.revision() == 1, t, "5 is refused");
  // The choice of the host (command 165) is counted, also of the terrain in use, so that
  // the display can show it; a terrain read from a record is not a choice (FW-D-065).
  bj::Calibration host;
  check(host.select(4) && host.choices() == 0, t, "select is no choice of the host");
  check(host.choose(2) && host.terrain() == 2 && host.choices() == 1, t, "a choice counted");
  check(host.revision() == 2, t, "a choice of another terrain is a change of the calibration");
  check(host.choose(2) && host.choices() == 2 && host.revision() == 2, t, "the same again");
  check(!host.choose(5) && !host.choose(-1) && host.choices() == 2, t, "refused: not counted");
  check(host.terrain() == 2, t, "and the terrain in use stays");
  cal.active().trim[1].set(2, 0.05);
  cal.touch();
  check(cal.revision() == 2 && cal.profile(4).trim[1].point(2) == 0.05, t, "the one in use");
  check(cal.profile(0).trim[1].point(2) == 0.024, t, "the other terrains are not touched");
  cal.active().quality[1][2] = 12;
  cal.active().factoryTrim();
  check(
    cal.active().trim[1].point(2) == 0.024 && cal.active().quality[1][2] == bj::QUALITY_NONE, t,
    "factory corrections take the uncertainties away");
  cal.profile(1).travel.set(0, 0, 0.99);
  cal.profile(1).set_bits = 0x1001;
  cal.profile(1).factory();
  check(
    cal.profile(1).travel.point(0, 0) == 0.9765 && cal.profile(1).set_bits == 0, t,
    "factory values of a whole terrain");
  cal.profile(2).map.set(1, 20.0, 250.0, 22.0, 260.0);
  cal.factoryAll();
  check(
    cal.profile(2).map.side(1, 0).offset == 11.5 && cal.terrain() == 4, t,
    "factory values of all terrains; the terrain in use stays");
  // Bits that say what was set by command.
  check(bj::travelBit(0, 0) == 0x0001 && bj::travelBit(1, 5) == 0x0800, t, "bits of the travel");
  check(bj::mapBit(0) == 0x1000 && bj::mapBit(1) == 0x2000, t, "bits of the maps");
  // Uncertainty of a leg (SPD-026): 1.5 x change + change of the zero / (speed
  // x 1.6).
  check(bj::UNCERTAINTY_GAIN == 1.5 && bj::HOLD_ANSWER == 1.6, t, "constants of the uncertainty");
  check(bj::uncertainty(0.0020, 0.0, 0.10, 1.0) == 30, t, "from the change of the table alone");
  check(bj::uncertainty(-0.0020, 0.0, 0.10, 1.0) == 30, t, "its size is used");
  // 0.164 counts are 0.01 degrees per second, 1.745e-4 rad/s; over 0.10
  // x 1.6: 10.9 parts.
  check(bj::uncertainty(0.0, 0.164, 0.10, 1.0) == 11, t, "from the change of the zero alone");
  check(bj::uncertainty(0.0, -0.164, 0.10, 1.0) == 11, t, "its size is used too");
  check(bj::uncertainty(0.0020, 0.164, 0.10, 1.0) == 41, t, "the two together");
  check(bj::uncertainty(0.0, 0.164, 0.50, 1.0) == 2, t, "the zero weighs less at speed");
  check(bj::uncertainty(0.05, 0.0, 0.10, 1.0) == 250, t, "limited to 250");
  check(bj::uncertainty(0.0, 0.0, 0.0, 1.0) == 250, t, "no speed: the worst");
  // The bound of 1.5 holds for a hold of 0.98 m or more: a shorter one gets
  // no uncertainty value.
  check(bj::UNCERTAINTY_MIN_M == 0.98, t, "least travel of a hold for an uncertainty");
  check(bj::uncertainty(0.0020, 0.0, 0.10, 0.97) == bj::QUALITY_NONE, t, "a short hold: none");
  check(bj::uncertainty(0.0020, 0.0, 0.10, 0.98) == 30, t, "from 0.98 m: the uncertainty");
  check(bj::uncertainty(0.0020, 0.0, 0.10, 3.0) == 30, t, "a longer hold: the same bound");
  // A leg that does not advance is stopped (SPD-025): less than a quarter of
  // the travel asked after 2 s.
  check(bj::CAL_STALL_MS == 2000 && bj::CAL_STALL_SHARE == 0.25, t, "constants of the stall");
  check(!bj::legStalled(0.0, 0.10, 1999), t, "no stall before 2 s");
  check(bj::legStalled(0.049, 0.10, 2000), t, "49 mm after 2 s at 0.10 m/s: stalled");
  check(!bj::legStalled(0.050, 0.10, 2000), t, "50 mm: a quarter, not stalled");
  check(bj::legStalled(0.20, 0.10, 10000), t, "0.2 m after 10 s: stalled");
  check(!bj::legStalled(0.26, 0.10, 10000), t, "0.26 m after 10 s: slow, not stalled");
  check(
    bj::CAL_NOT_READY == 15 && bj::CAL_EMERGENCY == 27 && bj::CAL_SPEED == 28 &&
      bj::CAL_STALL == 29,
    t, "result codes added after the review");
  // Limits of the cycle (SPD-024, SPD-025).
  check(
    bj::CAL_ZERO_LIMIT_MS == 16000 && bj::CAL_KEEPALIVE_MS == 500, t,
    "limit of a rest and keepalive");
  check(bj::CAL_REST_LIMIT_MS == 10000 && bj::CAL_HOLD_WAIT_MS == 1000, t, "limits of the waits");
  check(bj::CAL_LEG_MIN_MM == 1000 && bj::CAL_LEG_MAX_MM == 3000, t, "limits of the leg");
  check(bj::CAL_LEG_DEFAULT_MM == 1000, t, "leg when not given");
  check(bj::legTimeLimitMs(1.0, 0.10) == 23000, t, "time limit: twice 10 s plus 3 s");
  check(bj::legTimeLimitMs(1.0, 0.50) == 7000, t, "time limit at 0.50 m/s");
  check(bj::legTimeLimitMs(3.0, 0.02) == 303000, t, "time limit of the longest leg");
  // Sums of a leg: means after the first 0.3 m (SPD-026).
  bj::LegSums sums;
  sums.begin();
  for (int i = 0; i < 150; i++) {
    sums.add(0.002 * i, 0.50, 0.50, 99.0, 99.0,
             9000.0);  // the first 0.3 m: not counted
  }
  check(sums.samples() == 0, t, "nothing counted in the first 0.3 m");
  for (int i = 0; i < 100; i++) {
    sums.add(0.30 + 0.002 * i, -0.098, -0.102, -31.0, -33.0, 11600.0 + (i % 2) * 100.0);
  }
  check(sums.samples() == 100, t, "then every step");
  check(near(sums.speed(0), 0.098, 1e-12) && near(sums.speed(1), 0.102, 1e-12), t, "mean speeds");
  check(near(sums.output(0), 31.0, 1e-12) && near(sums.output(1), 33.0, 1e-12), t, "mean outputs");
  check(near(sums.supplyMv(), 11650.0, 1e-9), t, "mean supply");
  sums.begin();
  check(sums.samples() == 0 && sums.speed(0) == 0.0 && sums.supplyMv() == 0.0, t, "begun again");
  // Texts of the lines 1020, 1021 and 1022.
  char text[320];
  check(
    bj::formatCalLine(text, sizeof(text), 164, true, 40, 0, 2, 0, bj::CAL_RUNNING, 3, 512, true) >
      0,
    t, "line 1020 written");
  check(
    std::string(text) ==
      "{\"T\":1020,\"cmd\":164,\"ok\":1,\"st\":40,"
      "\"ter\":0,\"i\":2,\"d\":0,"
      "\"res\":1,\"n\":3,\"mm\":512,\"tk\":1}",
    t, "text of line 1020");
  bj::formatCalLine(text, sizeof(text), 0, true, 20, 0, 2, 1, bj::CAL_DONE, 4, 1003, false);
  check(std::string(text).find(",\"mm\":1003,\"tk\":0}") != std::string::npos, t, "tk 0");
  check(bj::CAL_END_QUIET_MS == 150 && bj::CAL_REST_LIMIT_MS == 10000, t, "times of the end");
  bj::LegRecord leg = {};
  leg.terrain = 0;
  leg.point = 2;
  leg.direction = 1;
  leg.counts[0] = 2688;
  leg.counts[1] = 2741;
  leg.travel_m = 1.0018;
  leg.duration_ms = 10300;
  leg.speed[0] = 0.0994;
  leg.speed[1] = 0.1006;
  leg.output[0] = 31.6;
  leg.output[1] = 33.5;
  leg.supply_mv = 11641.4;
  leg.integral = 0.02514;
  leg.change = -0.00112;
  leg.rms_deg = 0.104;
  leg.shift_m = 0.0021;
  leg.zero_shift = -0.0492;  // counts: -3.0 thousandths of a degree per second
  leg.learned = 1;
  leg.quality = 20;
  leg.rollout_m = 0.0094;
  leg.heading_deg = 0.314;
  leg.gyro_deg = -1.58;
  leg.bias_dps = -0.0484;
  leg.gates = 1;
  leg.fused = 2;
  check(bj::formatLegLine(text, sizeof(text), leg) > 0, t, "line 1021 written");
  check(
    std::string(text) ==
      "{\"T\":1021,\"ter\":0,\"i\":2,\"d\":1,\"nl\":2688,\"nr\":2741,"
      "\"mm\":1002,\"ro\":9,\"ms\":10300,"
      "\"vl\":99,\"vr\":101,\"ol\":32,\"or\":34,\"mv\":11641,\"u\":251,"
      "\"du\":-11,\"hr\":10,"
      "\"ys\":2,\"zs\":-3,\"lrn\":1,\"q\":20,"
      "\"th\":31,\"gy\":-158,\"gb\":-48,\"ge\":1,\"fz\":2}",
    t, "text of line 1021");
  bj::Calibration shown;
  shown.select(1);
  shown.active().quality[0][1] = 24;
  shown.active().quality[1][3] = 31;
  shown.active().set_bits = bj::travelBit(0, 2) | bj::travelBit(1, 2) | bj::mapBit(1);
  check(bj::formatTerrainLine(text, sizeof(text), 166, true, shown, true) > 0, t, "1022 written");
  check(
    std::string(text) ==
      "{\"T\":1022,\"cmd\":166,\"ok\":1,\"ter\":1,\"name\":\"CARPET\","
      "\"qf\":[255,24,255,255,255,255],\"qb\":[255,255,255,31,255,255],"
      "\"ks\":260,\"ms\":2,"
      "\"saved\":1,\"kf\":0,\"uf\":255,\"nf\":0,\"kb\":0,\"ub\":255,\"nb\":0}",
    t, "text of line 1022");
  shown.active().balance[0] = -0.01652;
  shown.active().balance_quality[0] = 30;
  shown.active().balance_legs[0] = 4;
  shown.active().balance[1] = -0.02307;
  shown.active().balance_quality[1] = 43;
  shown.active().balance_legs[1] = 2;
  bj::formatTerrainLine(text, sizeof(text), 166, true, shown, true);
  check(
    std::string(text).find(
      "\"saved\":1,\"kf\":-1652,\"uf\":30,\"nf\":4,\"kb\":-2307,\"ub\":43,\"nb\":2}") !=
      std::string::npos,
    t, "the two side balances in line 1022");
  char small[32];
  check(
    bj::formatCalLine(small, sizeof(small), 164, true, 20, 0, 0, 0, 0, 0, 0, false) < 0, t, "1020");
  check(bj::formatLegLine(small, sizeof(small), leg) < 0, t, "1021: buffer too small said");
  check(bj::formatTerrainLine(small, sizeof(small), 166, true, shown, true) < 0, t, "1022");
  // Lines of screen 4 (DSP-021).
  bj::TerrainProfile none;
  none.factory();
  char line[32];
  bj::formatTerrainCal(line, sizeof(line), none);
  check(
    std::string(line) == "CAL  F0 B0 --", t, "nothing calibrated, no uncertainty value to show");
  none.quality[0][0] = 9;  // the point of 0.02 m/s has no hold: it is not counted
  none.quality[0][1] = 24;
  none.quality[0][2] = 12;
  none.quality[1][5] = 7;
  bj::formatTerrainCal(line, sizeof(line), none);
  check(std::string(line) == "CAL  F2 B1 0.24%", t, "some points, the largest uncertainty");
  for (uint8_t d = 0; d < 2; d++) {
    for (uint8_t i = 1; i < bj::ADAPT_POINTS; i++) {
      none.quality[d][i] = 250;
    }
  }
  bj::formatTerrainCal(line, sizeof(line), none);
  check(std::string(line) == "CAL  F5 B5 2.50%", t, "all calibrated, the limit of the uncertainty");
  check(std::strlen(line) == bj::SCREEN_TEXT_MAX, t, "the longest line of the calibration fits");
  // Line of the gains and line of the screen RAW (DSP-021, FW-D-067).
  bj::formatGains(line, sizeof(line), 20.0, 500.0, 0.0);
  check(std::string(line) == "PID  20 500 0", t, "gains of the floor runs");
  bj::formatGains(line, sizeof(line), 20.0, 2000.0, 0.0);
  check(std::string(line) == "PID  20 2000 0", t, "gains of power-on");
  bj::formatGains(line, sizeof(line), 0.5, 12.25, 0.125);
  check(std::string(line) == "PID  0.5 12.25 0", t, "gains with decimals, cut to 16 characters");
  bj::formatGains(line, sizeof(line), 200.0, 2500.0, 0.0);
  check(std::string(line) == "PID  200 2500 0", t, "the gains of the comment of Waveshare");
  bj::formatGains(line, sizeof(line), 1234.0, 1.5, 0.0);
  check(std::string(line) == "PID  1234 1.5 0", t, "four significant digits of the first gain");
  bj::formatGains(line, sizeof(line), 1.0, 2.0, 1234.0);
  check(std::string(line) == "PID  1 2 1234", t, "four significant digits of the third gain");
  char tiny[8];
  bj::formatGains(tiny, sizeof(tiny), 20.0, 500.0, 0.0);
  check(std::string(tiny) == "PID  20", t, "a small buffer is not overrun");
  for (uint8_t terrain = 0; terrain < bj::TERRAINS; terrain++) {
    bj::formatRawTravel(line, sizeof(line), terrain);
    check(
      std::string(line) == std::string("ODO  ") + bj::terrainName(terrain) &&
        std::strlen(line) <= bj::SCREEN_TEXT_MAX,
      t, "line of the travel of the screen RAW");
  }
  bj::formatTerrainCal(line, sizeof(line), none);
  check(std::strlen(line) <= bj::SCREEN_TEXT_MAX, t, "the line fits beside the icon");
  bj::formatTerrainRun(line, sizeof(line), 0.10, bj::RUN_OUT);
  check(std::string(line) == "RUN  0.10 OUT", t, "line of the run, leg forward");
  bj::formatTerrainRun(line, sizeof(line), 0.50, bj::RUN_BACK);
  check(std::string(line) == "RUN  0.50 BACK", t, "leg backward");
  bj::formatTerrainRun(line, sizeof(line), 0.02, bj::RUN_REST);
  check(std::string(line) == "RUN  0.02 REST", t, "rest");
}

// REQ: SPD-025
void ft_h29_radio_handoff()
{
  const char * t = "radio commands wait for the loop";
  const char command[] = "{\"T\":1}";
  bj::RadioMailbox mailbox;
  bj::RadioCommand item;
  check(!mailbox.take(item), t, "empty at startup");
  check(mailbox.offer(command, 2, 40), t, "first message accepted");
  check(!mailbox.offer(command, 3, 41), t, "full mailbox keeps first message");
  check(mailbox.take(item), t, "loop takes first packet");
  check(item.stamp == 2 && item.received_ms == 40, t, "arrival and phase carried");
  check(std::strcmp(item.text, command) == 0, t, "payload copied");
  check(!mailbox.take(item), t, "packet cannot run twice");
  check(!bj::radioCommandExpired(item, 2, 140), t, "valid at age limit");
  check(bj::radioCommandExpired(item, 2, 141), t, "expired just past limit");
  check(bj::radioCommandExpired(item, 4, 45), t, "cannot cross a cycle");
  item.stamp = 3;
  check(bj::radioCommandExpired(item, 3, 45), t, "arrival during a locked cycle");
  item.stamp = 2;
  item.received_ms = UINT32_MAX - 20;
  check(!bj::radioCommandExpired(item, 2, 30), t, "age survives clock wrap");
  for (int type : {1,   2,   11,  13,  126, 127, 128, 129, 130, 131,
                   136, 138, 139, 140, 142, 143, 300, 301, 605, 900}) {
    check(bj::radioUsesLoop(type), t, "wheel state and periodic feedback are loop-owned");
  }
  for (int type : {0, 115, 111, 150, 163, 999}) {
    check(!bj::radioUsesLoop(type), t, "stop and non-wheel dispatch retain their own paths");
  }
  const uint8_t leader[6] = {1, 2, 3, 4, 5, 6};
  const uint8_t other[6] = {1, 2, 3, 4, 5, 7};
  bj::RadioReceivePolicy policy;
  uint32_t ticket = 0;
  check(!policy.admit(leader, ticket), t, "receive policy starts closed");
  policy.publish(true, true, leader);
  check(policy.admit(other, ticket) && policy.current(ticket), t, "broadcast takes any sender");
  const auto broadcast_ticket = ticket;
  policy.publish(false, true, leader);
  check(!policy.admit(other, ticket), t, "mode zero takes no sender");
  policy.publish(true, false, leader);
  check(!policy.current(broadcast_ticket), t, "disable and enable invalidate old entries");
  check(!policy.admit(other, ticket), t, "different final MAC byte is refused");
  check(policy.admit(leader, ticket) && policy.current(ticket), t, "configured leader admitted");
  const auto old_leader_ticket = ticket;
  policy.publish(true, false, other);
  check(!policy.current(old_leader_ticket), t, "new leader invalidates deferred work");
  for (int type : {127, 129, 140, 900}) {
    check(bj::radioMaintenance(type), t, "slow maintenance requires certified rest");
  }
  check(!bj::radioMaintenance(128), t, "cached read does not need maintenance admission");
  check(bj::validWheelDemand(2, -2, 2), t, "inclusive speed limits");
  check(bj::validWheelDemand(0, 0, 2), t, "valid zero can rearm");
  check(!bj::validWheelDemand(2.001, 0, 2), t, "an over-range speed does not rearm");
  check(!bj::validWheelDemand(0, -256, 255), t, "an over-range PWM does not rearm");
  check(!bj::validWheelDemand(NAN, 0, 2), t, "a NaN does not rearm");
  bj::RadioWheelOrder order;
  const auto before_stop = order.stamp();
  check(order.tryCommand(before_stop), t, "a bounded wheel update takes ownership");
  order.postStop(bj::RADIO_WHEEL_ZERO);
  check(!order.tryStop(), t, "a stop never waits for the bounded wheel update");
  check(order.takeStops() == bj::RADIO_WHEEL_ZERO, t, "wheel owner sees stop before release");
  order.postStop(bj::RADIO_WHEEL_SWITCH);
  order.release();
  check(!order.tryCommand(order.stamp()), t, "a pending stop keeps priority");
  check(order.tryStop(), t, "pending stop can take ownership after release");
  check(order.takeStops() == bj::RADIO_WHEEL_SWITCH, t, "second stop survives release");
  order.release();
  check(!order.tryCommand(before_stop), t, "a delayed wheel leaf cannot cross a stop");
  check(order.tryCommand(order.stamp()), t, "fresh wheel command can run after stop");
  const auto before_start = order.stamp();
  order.invalidate();
  order.release();
  check(!order.tryCommand(before_start), t, "a queued request cannot cross keyed restart");
}

// REQ: SAF-006 SAF-007
void ft_h34_emergency_latch()
{
  const char * t = "motion emergency and deliberate restart";
  bj::MotionEmergency state;
  check(state.latched() && !state.canDrive(), t, "boot is latched");
  check(!state.rearm(500, true, 123), t, "counts have not been sampled");
  state.observe(1000, 0, 0);
  check(!state.rearm(1500, false, 123), t, "bridge cut not applied");
  state.observe(1450, 1, 0);
  state.observe(1500, 1, 1);
  check(!state.rearm(1999, true, 123), t, "either side restarts the quiet window");
  check(state.rearm(2000, true, 123), t, "500 ms is inclusive");
  check(!state.latched() && !state.canDrive(), t, "rearm leaves drive off");
  check(!state.restart(0) && !state.restart(124), t, "absent or wrong key refused");
  check(!state.rearm(3000, true, 125), t, "cannot replace an outstanding key");
  state.stop();
  check(!state.restart(123) && !state.canDrive(), t, "new stop retires key");
  state.observe(UINT32_MAX - 100, 1, 1);
  check(state.rearm(399, true, 126), t, "quiet guard crosses clock wrap");
  check(state.restart(126) && state.canDrive(), t, "fresh keyed UART start enables drive");
  check(!state.restart(126), t, "key is one use");
  state.stop();
  check(state.latched() && !state.canDrive(), t, "stop closes motion again");

  // Added after the independent review of FW-D-056.
  bj::MotionEmergency boot;
  check(!boot.restart(0) && !boot.restart(1) && !boot.canDrive(), t, "no key at boot: no start");
  boot.observe(0, 0, 0);
  check(!boot.rearm(600, true, 0), t, "a key of zero is never taken");
  check(boot.rearm(600, true, 7), t, "rearm from the latch of the boot");
  boot.stop();
  check(!boot.restart(0) && !boot.restart(7) && !boot.canDrive(), t, "no key after a stop");
  boot.observe(1000, 5, 5);
  boot.observe(1300, 6, 5);
  check(!boot.rearm(1799, true, 8), t, "the left side alone restarts the quiet window");
  check(boot.rearm(1800, true, 8) && boot.restart(8), t, "500 ms after the left side moved");
  boot.observe(5000, 6, 5);
  boot.stop();
  boot.observe(5010, 6, 5);
  check(!boot.rearm(5509, true, 9), t, "a stop restarts the quiet window");
  check(boot.rearm(5510, true, 9), t, "500 ms after the stop was seen");
  // A refused start with no key is said at most once per second, and again after a change.
  check(boot.reportRefusal(6000) && !boot.reportRefusal(6999), t, "one refusal line per second");
  check(boot.reportRefusal(7000), t, "the next second");
  boot.stop();
  check(boot.reportRefusal(7001), t, "said again after a stop");
  check(boot.reportRefusal(UINT32_MAX - 200) && !boot.reportRefusal(700), t, "across the wrap");
  check(boot.reportRefusal(800), t, "one second after, across the wrap of the clock");
  boot.observe(1000, 6, 5);
  check(boot.rearm(1500, true, 10) && boot.reportRefusal(1501), t, "said again after a rearm");
  // The wait that lets the bridge take a PWM value: three periods, never none.
  check(bj::restartSettleUs(100000) == 30 && bj::restartSettleUs(20000) == 150, t, "settle");
  check(bj::restartSettleUs(3000001) == 1 && bj::restartSettleUs(0) == 3000, t, "settle limits");
  // A whole line is one object or array and blanks (FW-D-062); the parser says if it parses.
  const auto whole = [](const std::string & line) {
    return bj::uartLineIsOneValue(line.data(), line.size());
  };
  check(whole("{\"T\":1}") && whole("{}") && whole("[]"), t, "one object or array");
  check(whole(" \t{\"T\":1}\r\n") && whole("[{\"T\":167}]\r"), t, "blanks around it");
  check(whole("{\"T\":1,\"meta\":[{\"T\":167}]}"), t, "nested values belong to it");
  check(whole("{\"a\":\"\\\"}{\"}") && whole("{\"a\":\"b\\\\\"}"), t, "text with escapes");
  check(whole("{\"m\":'{\"T\":167}'}") && whole("{'a':\"it's\"}"), t, "text in single quotes");
  check(whole("{\"a\":'}'}") && whole("{\"a\":']',\"b\":\"[\"}"), t, "a bracket in a text");
  check(!whole("") && !whole(" \r\n") && !whole("text") && !whole("1"), t, "no object, no array");
  check(!whole("\"{\"T\":167}\"") && !whole("x{\"T\":1}"), t, "something before it");
  check(!whole("{\"T\":1}{\"T\":167}") && !whole("{\"T\":1}x"), t, "something after it");
  check(!whole("{\"T\":1}}") && !whole("{\"T\":1}\"{\"T\":167}\""), t, "stray bytes after it");
  check(!whole("{\"T\":1}[{\"T\":167}]") && !whole("[1]{\"T\":167}"), t, "a second value");
  check(!whole("{\"T\":1") && !whole("{\"a\":\"b") && !whole("{\"a\":'b"), t, "not closed");
  check(!whole("[1,{\"T\":1}") && !whole("{\"T\":1,\"L\":{\"T\":167}"), t, "open array or object");
  check(!whole(std::string("{\"T\":1}\0", 8)), t, "a NUL after it is not a blank");
  check(!whole(std::string("\0{\"T\":1}", 8)), t, "a NUL before it is not a blank");
  // Every opening brace of a damaged line is offered with the bytes that follow it.
  const char braces[] = "a{b{\0{c";
  std::vector<size_t> offered;
  const bool none =
    bj::visitUartOpenings(braces, sizeof(braces) - 1, [&](const char * at, size_t size) {
      offered.push_back(size);
      return *at != '{';
    });
  check(!none && offered == std::vector<size_t>{6, 4, 2}, t, "each opening brace, by length");
  offered.clear();
  const bool taken =
    bj::visitUartOpenings(braces, sizeof(braces) - 1, [&](const char *, size_t size) {
      offered.push_back(size);
      return size == 4;
    });
  check(taken && offered == std::vector<size_t>{6, 4}, t, "the first one taken ends the search");
}

// REQ: SPD-029
void ft_h36_fused_heading()
{
  const char * t = "FT-H36";
  const double step_s = 0.020;
  const double to_deg = 57.29577951308232;
  // With no encoders the heading is the one of the gyro alone, bias and all.
  bj::HeadingFusion alone;
  alone.begin(false, 0.0);
  double sum = 0.0;
  for (int i = 0; i < 500; i++) {
    sum += alone.step(0.10, step_s, 0.001, 0.001);
  }
  check(
    near(alone.headingDeg(), 1.0, 1e-9) && near(sum, 1.0, 1e-9) && near(alone.gyroDeg(), 1.0, 1e-9),
    t, "gyro alone: the error of the zero stays in the heading");
  check(!alone.encoders() && alone.biasDps() == 0.0 && alone.gates() == 0, t, "no bias found");
  check(
    near(alone.seconds(), 10.0, 1e-9) && near(alone.travelM(0), 0.5, 1e-9) &&
      near(alone.travelM(1), 0.5, 1e-9),
    t, "time and travel of the two sides summed");
  // A rover that goes straight at 0.05 m/s with a zero of the gyro 0.10 degrees per second
  // off: the encoders say it does not turn. The heading never leaves the line by more than
  // 0.08 degrees and the bias is found; the gyro alone would say 2 degrees after 20 s.
  for (int way = 1; way >= -1; way -= 2) {
    bj::HeadingFusion fused;
    fused.begin(true, 0.0);
    double worst = 0.0;
    double total = 0.0;
    for (int i = 0; i < 1000; i++) {
      total += fused.step(0.10, step_s, way * 0.001, way * 0.001);
      worst = std::fabs(fused.headingDeg()) > worst ? std::fabs(fused.headingDeg()) : worst;
    }
    check(worst > 0.06 && worst < 0.08, t, "largest heading error with a zero 0.10 off");
    check(std::fabs(fused.headingDeg()) < 0.005, t, "the heading is back on the line");
    check(near(total, fused.headingDeg(), 1e-9), t, "the steps returned sum to the heading");
    check(near(fused.biasDps(), 0.10, 0.002), t, "the bias of the gyro is found");
    check(near(fused.gyroDeg(), 2.0, 1e-9), t, "the gyro alone says 2 degrees");
    check(fused.encoders() && fused.gates() == 0, t, "encoders used, none started again");
  }
  // The two gains, by what they give after 2 s with a zero 0.10 off: the bias is at
  // 0.10 x (1 - 2 / e) and the heading at its largest, 0.10 x 2 / e, as the solution in
  // closed form of BJ-FST-001, chapter 24.2, says.
  bj::HeadingFusion timed;
  timed.begin(true, 0.0);
  for (int i = 0; i < 100; i++) {
    timed.step(0.10, step_s, 0.001, 0.001);
  }
  check(near(timed.biasDps(), 0.10 * (1.0 - 2.0 / 2.718281828), 0.0006), t, "bias after 2 s");
  check(near(timed.headingDeg(), 0.10 * 2.0 / 2.718281828, 0.0015), t, "heading after 2 s");
  // The side balance: with a right side that travels 1.8 percent less per count than it
  // counts, a rover that goes straight counts more on the right. With the balance known the
  // encoders say no turn; with a balance of zero they say a turn, and the heading follows.
  const double right = 0.001 / (1.0 - 0.018);
  bj::HeadingFusion balanced;
  balanced.begin(true, -0.018);
  bj::HeadingFusion unbalanced;
  unbalanced.begin(true, 0.0);
  for (int i = 0; i < 500; i++) {
    balanced.step(0.0, step_s, 0.001, right);
    unbalanced.step(0.0, step_s, 0.001, right);
  }
  check(
    std::fabs(balanced.headingDeg()) < 1e-9 && std::fabs(balanced.biasDps()) < 1e-9, t,
    "balance known");
  const double seen = 0.5 * (1.0 / (1.0 - 0.018) - 1.0) / bj::FUSE_TRACK_M * to_deg;
  check(
    seen > 1.4 && near(unbalanced.headingDeg(), seen, 0.06) && unbalanced.gates() == 0, t,
    "a balance not known turns the heading with the encoders");
  // A true turn of 1 degree per second for 2 s, seen by both: the heading is the turn and no
  // bias is found.
  bj::HeadingFusion turning;
  turning.begin(true, 0.0);
  const double apart = 1.0 / to_deg * bj::FUSE_TRACK_M * step_s;
  for (int i = 0; i < 100; i++) {
    turning.step(1.0, step_s, 0.002 - 0.5 * apart, 0.002 + 0.5 * apart);
  }
  check(near(turning.headingDeg(), 2.0, 1e-6), t, "a turn seen by both is the heading");
  check(std::fabs(turning.biasDps()) < 1e-6 && turning.gates() == 0, t, "and no bias");
  // A wheel that slips by 5 mm in one step (0.77 degrees for the encoders): beyond the gate,
  // the encoders start again from the heading, nothing is corrected.
  bj::HeadingFusion slipping;
  slipping.begin(true, 0.0);
  for (int i = 0; i < 250; i++) {
    slipping.step(0.0, step_s, 0.001, 0.001);
  }
  slipping.step(0.0, step_s, 0.006, 0.001);
  check(slipping.gates() == 1 && slipping.headingDeg() == 0.0, t, "a slip beyond the gate");
  check(slipping.biasDps() == 0.0, t, "a slip changes no bias");
  for (int i = 0; i < 250; i++) {
    slipping.step(0.0, step_s, 0.001, 0.001);
  }
  check(slipping.gates() == 1 && slipping.headingDeg() == 0.0, t, "and the hold goes on");
  // A slip of 2 mm (0.31 degrees) is inside the gate: the encoders are believed.
  bj::HeadingFusion small;
  small.begin(true, 0.0);
  small.step(0.0, step_s, 0.003, 0.001);
  for (int i = 0; i < 1000; i++) {
    small.step(0.0, step_s, 0.001, 0.001);
  }
  check(
    small.gates() == 0 && near(small.headingDeg(), -0.002 / bj::FUSE_TRACK_M * to_deg, 0.01), t,
    "a slip inside the gate is taken for a turn");
  // A zero of the gyro 0.30 degrees per second off, more than the bias may be: the bias
  // stops at 0.25, of either sign. In the 100th step with the bias at its limit (2 s), and
  // not in the 99th, the encoders are dropped for the rest of the hold: the two sensors
  // disagree steadily by more than the bias may take. The heading is then put to the sum of
  // the gyro alone and goes on with it; no slip is counted and no bias is kept.
  for (int way = 1; way >= -1; way -= 2) {
    bj::HeadingFusion beyond;
    beyond.begin(true, 0.0);
    int free_steps = 0;
    for (; free_steps < 1000 && beyond.biasDps() != way * 0.25; free_steps++) {
      beyond.step(way * 0.30, step_s, 0.001, 0.001);
    }
    check(free_steps > 300 && free_steps < 360, t, "the bias reaches its limit after 6 to 7 s");
    for (int i = 0; i < 98; i++) {
      beyond.step(way * 0.30, step_s, 0.001, 0.001);
    }
    check(beyond.biasDps() == way * 0.25 && beyond.encoders() && !beyond.dropped(), t, "99 steps");
    check(std::fabs(beyond.headingDeg()) < 0.1, t, "the heading still follows the encoders");
    const double turned = beyond.step(way * 0.30, step_s, 0.001, 0.001);
    check(beyond.dropped() && !beyond.encoders() && beyond.used(), t, "dropped in the 100th");
    check(beyond.biasDps() == 0.0 && beyond.gates() == 0, t, "no bias kept, no slip counted");
    check(
      beyond.headingDeg() == beyond.gyroDeg() &&
        near(beyond.headingDeg(), way * 0.30 * step_s * (free_steps + 99), 1e-9),
      t, "the heading is the sum of the gyro alone");
    check(std::fabs(turned) > 2.0, t, "and the step says the change to the hold");
    const double from = beyond.headingDeg();
    for (int i = 0; i < 100; i++) {
      beyond.step(way * 0.30, step_s, 0.001, 0.001);
    }
    check(near(beyond.headingDeg() - from, way * 0.60, 1e-9), t, "then the gyro alone");
    check(beyond.headingDeg() == beyond.gyroDeg(), t, "the two stay the same");
  }
  // The time at the limit must be unbroken: 1.5 s at the limit, off it, at it again for 1 s:
  // not dropped; the 2 s are counted from when the bias came back to the limit.
  bj::HeadingFusion broken;
  broken.begin(true, 0.0);
  int guard = 0;
  for (; guard < 1000 && broken.biasDps() != 0.25; guard++) {
    broken.step(0.30, step_s, 0.001, 0.001);
  }
  for (int i = 0; i < 74; i++) {
    broken.step(0.30, step_s, 0.001, 0.001);
  }
  check(broken.biasDps() == 0.25 && !broken.dropped(), t, "1.5 s at the limit");
  for (guard = 0; guard < 1000 && broken.biasDps() == 0.25; guard++) {
    broken.step(0.0, step_s, 0.001, 0.001);
  }
  check(broken.biasDps() < 0.25 && !broken.dropped(), t, "off the limit");
  for (guard = 0; guard < 1000 && broken.biasDps() != 0.25; guard++) {
    broken.step(0.30, step_s, 0.001, 0.001);
  }
  for (int i = 0; i < 60; i++) {
    broken.step(0.30, step_s, 0.001, 0.001);
  }
  check(broken.biasDps() == 0.25 && !broken.dropped(), t, "1.2 s at the limit again: not dropped");
  for (int i = 0; i < 45; i++) {
    broken.step(0.30, step_s, 0.001, 0.001);
  }
  check(broken.dropped(), t, "dropped after 2 s without a break");
  // The two more than 0.5 degrees apart in the very first step with the bias at its limit:
  // that is not taken as a slip, the encoders are dropped at once.
  bj::HeadingFusion far;
  far.begin(true, 0.0);
  for (guard = 0; guard < 1000 && far.biasDps() != 0.25; guard++) {
    far.step(0.30, step_s, 0.001, 0.001);
  }
  check(far.biasDps() == 0.25 && !far.dropped(), t, "at the limit, not yet dropped");
  const double far_before = far.headingDeg();
  const double far_turned =
    far.step(0.30, step_s, 0.001, 0.001 + bj::FUSE_TRACK_M / bj::DEG_PER_RAD);  // 1 degree
  check(far.dropped() && far.gates() == 0 && far.biasDps() == 0.0, t, "apart at the limit");
  check(far.headingDeg() == far.gyroDeg(), t, "the heading of the gyro alone, there too");
  check(
    far_turned == far.headingDeg() - far_before && std::fabs(far_turned) > 1.5, t,
    "the step of that drop returns the change of the heading");
  // Nothing of a hold that ended with its bias at the limit is left in the next: a slip in
  // the first steps of the next hold is a slip.
  bj::HeadingFusion again;
  again.begin(true, 0.0);
  for (guard = 0; guard < 1000 && again.biasDps() != 0.25; guard++) {
    again.step(0.30, step_s, 0.001, 0.001);
  }
  again.step(0.30, step_s, 0.001, 0.001);
  again.begin(true, 0.0);
  again.step(0.0, step_s, 0.001, 0.001);
  again.step(0.0, step_s, 0.001, 0.001 + bj::FUSE_TRACK_M / bj::DEG_PER_RAD);
  check(again.gates() == 1 && !again.dropped() && again.biasDps() == 0.0, t, "a new hold is new");
  // A balance that is not a number, or beyond its limit, is never used.
  bj::HeadingFusion wrong;
  wrong.begin(true, std::nan(""));
  check(!wrong.encoders() && !wrong.used(), t, "a balance that is not a number is not used");
  wrong.begin(true, 0.0501);
  check(!wrong.encoders() && wrong.step(1.0, step_s, 0.0, 0.01) == step_s, t, "nor one beyond");
  check(bj::steerLimit(std::nan("")) == 0.0 && bj::steerLimit(0.2) == 0.10, t, "not a number");
  // The hold takes the change of the heading as it took the rate times the time.
  bj::HeadingHold by_rate;
  bj::HeadingHold by_turn;
  by_rate.begin(0.02);
  by_turn.begin(0.02);
  for (int i = 0; i < 300; i++) {
    by_rate.step(0.7, step_s, 0.002, -1);
    by_turn.turn(0.7 * step_s, 0.002, -1);
  }
  check(
    by_rate.headingDeg() == by_turn.headingDeg() && by_rate.integral() == by_turn.integral() &&
      by_rate.correction() == by_turn.correction(),
    t, "the hold by a change of heading is the hold by a rate");
}

// REQ: SPD-020 SPD-028 SPD-030
void ft_h37_side_balance()
{
  const char * t = "FT-H37";
  const double to_rad = 3.14159265358979323846 / 180.0;
  const double track = bj::FUSE_TRACK_M;
  check(track == 0.37 && bj::BALANCE_MAX == 0.05 && bj::BALANCE_USE_MAX == 30, t, "constants");
  check(
    bj::BALANCE_LEGS_MAX == 8 && bj::BALANCE_LEG_SIGMA == 0.0060 &&
      bj::BALANCE_FAR_SHARE == 0.0180 && bj::BALANCE_LEG_SPEED_MIN == 0.30 &&
      bj::BALANCE_FAR_LEGS == 4,
    t, "constants of the balance of a direction");
  check(
    bj::FUSE_SPEED_MAX == 0.20 && bj::FUSE_BIAS_MAX_DPS == 0.25 && bj::FUSE_DROP_S == 2.0 &&
      bj::FUSE_GATE_DEG == 0.5 && bj::FUSE_SPEED_MARGIN == 0.0005,
    t, "limits of the fused heading");
  // A leg made from a balance of -1.8 percent and a true turn gives the balance back,
  // forward and backward: the balance with which the turn by the counts is the turn by the
  // gyro.
  const double balance = -0.018;
  for (int way = 0; way < 2; way++) {
    const double turn = (way == 0 ? 0.3 : -0.2) * to_rad;
    bj::LegTurn leg = {};
    leg.left_m = way == 0 ? 1.0 : -1.0;
    leg.right_m = (leg.left_m + track * turn) / (1.0 + balance);
    leg.seconds = 3.4;
    leg.gyro_rad = turn;
    double found = 0.0;
    check(bj::legBalance(leg, &found), t, "a leg is solved");
    check(near(found, balance, 1e-12), t, "the balance of a leg is found again");
  }
  // A leg with no travel of the right side is not solved, and nothing is written.
  double untouched = 7.0;
  check(
    !bj::legBalance(bj::LegTurn{0.01, 1.0, 0.0, 3.0}, &untouched) && untouched == 7.0, t,
    "no travel of the right side");
  // The error of the zero of the gyro in motion is not found and is in the balance: 0.10
  // degrees per second over 1 m moves it by 0.21 percent at 0.30 m/s and by 0.13 at 0.50,
  // with opposite signs in the two directions.
  const double speeds[2] = {0.30, 0.50};
  const double shares[2] = {0.0021526, 0.0012915};
  for (int i = 0; i < 2; i++) {
    const double seconds = 1.0 / speeds[i];
    double forward = 0.0;
    double backward = 0.0;
    bj::legBalance(bj::LegTurn{0.10 * to_rad * seconds, 1.0, 1.0, seconds}, &forward);
    bj::legBalance(bj::LegTurn{0.10 * to_rad * seconds, -1.0, -1.0, seconds}, &backward);
    check(near(forward, shares[i], 1e-7), t, "an error of the zero in the balance forward");
    check(near(backward, -shares[i], 1e-7), t, "with the other sign backward");
  }
  // The sixteen legs at 0.30 and 0.50 m/s of the records of 2026-12-11 (direction, counts
  // left and right, travel in mm, turn by the gyro in hundredths of a degree, from their
  // tables of legs): -1.82 percent forward and -2.27 backward, BJ-FST-001, 25.10.
  const int floor[16][5] = {
    {0, 2738, 2785, 1027, 67},  {1, 2680, 2762, 1012, 20},  {0, 2732, 2782, 1025, -69},
    {1, 2680, 2731, 1006, -64}, {0, 2749, 2787, 1029, 24},  {1, 2687, 2743, 1010, 5},
    {0, 2743, 2783, 1027, -6},  {1, 2667, 2739, 1005, -43}, {0, 2728, 2753, 1019, -55},
    {1, 2720, 2770, 1021, 19},  {0, 2706, 2767, 1018, -58}, {1, 2703, 2785, 1020, -19},
    {0, 2686, 2785, 1017, 113}, {1, 2704, 2768, 1017, -58}, {0, 2714, 2766, 1019, 32},
    {1, 2700, 2784, 1020, -84}};
  bj::TerrainProfile of_floor;
  bj::BalanceFar far_floor[2] = {};
  for (const int * leg : floor) {
    const double count_m = leg[3] * 1e-3 / (0.5 * (leg[1] + leg[2]));
    const double sign = leg[0] == 0 ? 1.0 : -1.0;
    const bj::LegTurn turn = {
      leg[4] * 0.01 * to_rad, sign * leg[1] * count_m, sign * leg[2] * count_m, 2.0};
    double found = 0.0;
    check(bj::legBalance(turn, &found), t, "a leg of the floor is solved");
    check(
      bj::learnLegBalance(&of_floor, static_cast<uint8_t>(leg[0]), found, &far_floor[leg[0]]) ==
        bj::BALANCE_LEARNED,
      t, "and stored: none of the sixteen is far");
  }
  check(near(of_floor.balance[0], -0.018174, 2e-6), t, "the floor forward: -1.82 percent");
  check(near(of_floor.balance[1], -0.022720, 2e-6), t, "the floor backward: -2.27 percent");
  check(
    of_floor.balance_legs[0] == 8 && of_floor.balance_legs[1] == 8 &&
      of_floor.balance_quality[0] == 22 && of_floor.balance_quality[1] == 22 &&
      of_floor.balanceUsable(0) && of_floor.balanceUsable(1),
    t, "eight legs each, used");
  // The uncertainty of a balance by its legs: 0.60 percent over their root, rounded up.
  const uint8_t parts[8] = {60, 43, 35, 30, 27, 25, 23, 22};
  for (uint8_t legs = 1; legs <= 8; legs++) {
    check(bj::balanceLegsQuality(legs) == parts[legs - 1], t, "uncertainty of 1 to 8 legs");
  }
  check(bj::balanceLegsQuality(0) == bj::QUALITY_NONE, t, "no leg: no uncertainty");
  // What is stored. Nothing is known in a factory calibration, and nothing is used.
  bj::TerrainProfile profile;
  for (uint8_t direction = 0; direction < 2; direction++) {
    check(
      profile.balance[direction] == 0.0 && profile.balance_quality[direction] == bj::QUALITY_NONE &&
        profile.balance_legs[direction] == 0 && !profile.balanceUsable(direction),
      t, "factory: no side balance");
  }
  // The legs of a direction: the first as it is, then their mean, each with one weight; used
  // from four, each direction by itself.
  bj::BalanceFar far[2] = {};
  const double values[4] = {-0.0170, -0.0190, -0.0150, -0.0202};
  double sum = 0.0;
  for (int i = 0; i < 4; i++) {
    check(
      bj::learnLegBalance(&profile, 0, values[i], &far[0]) == bj::BALANCE_LEARNED, t,
      "a leg is stored");
    sum += values[i];
    check(near(profile.balance[0], sum / (i + 1), 1e-15), t, "the mean of the legs");
    check(
      profile.balance_legs[0] == i + 1 && profile.balance_quality[0] == parts[i] &&
        profile.balanceUsable(0) == (i == 3),
      t, "legs, uncertainty, and used from four");
  }
  check(
    profile.balance_legs[1] == 0 && profile.balance_quality[1] == bj::QUALITY_NONE &&
      !profile.balanceUsable(1) && profile.balance[1] == 0.0,
    t, "the other direction is as it was");
  // With eight legs a later one moves the balance by an eighth of its distance, and the legs
  // stay eight.
  for (int i = 0; i < 4; i++) {
    bj::learnLegBalance(&profile, 0, -0.0178, &far[0]);
  }
  check(profile.balance_legs[0] == 8 && profile.balance_quality[0] == 22, t, "eight legs");
  const double at_eight = profile.balance[0];
  check(
    bj::learnLegBalance(&profile, 0, at_eight - 0.0080, &far[0]) == bj::BALANCE_LEARNED, t, "9");
  check(near(profile.balance[0], at_eight - 0.0010, 1e-15), t, "moved by an eighth");
  check(profile.balance_legs[0] == 8 && profile.balance_quality[0] == 22, t, "and still eight");
  // A far leg: with four legs or more, more than 1800 parts per hundred thousand from the
  // stored one. Exactly 1800 is taken, 1801 is held back, on either side.
  for (int side = 0; side < 4; side++) {
    bj::TerrainProfile edge;
    bj::BalanceFar held = {};
    edge.balance[1] = -0.0230;
    edge.balance_quality[1] = 30;
    edge.balance_legs[1] = 4;
    const bool inside = side < 2;
    const double value = -0.0230 + (side % 2 == 0 ? 1.0 : -1.0) * (inside ? 0.01800 : 0.01801);
    check(
      bj::learnLegBalance(&edge, 1, value, &held) ==
          (inside ? bj::BALANCE_LEARNED : bj::BALANCE_FAR) &&
        edge.balance_legs[1] == (inside ? 5 : 4) && held.held == !inside,
      t, "far is beyond 1.80 percent");
    if (!inside) {
      check(
        edge.balance[1] == -0.0230 && edge.balance_quality[1] == 30 && held.value == value &&
          edge.balanceUsable(1),
        t, "a far leg is held back and remembered; the stored balance stays, in use");
    }
  }
  // With three legs nothing is far: a value 3 percent away is taken into the mean.
  bj::TerrainProfile young;
  bj::BalanceFar young_far = {};
  young.balance[0] = -0.0180;
  young.balance_quality[0] = 35;
  young.balance_legs[0] = 3;
  check(
    bj::learnLegBalance(&young, 0, 0.0120, &young_far) == bj::BALANCE_LEARNED &&
      near(young.balance[0], -0.0105, 1e-15) && young.balance_legs[0] == 4 && !young_far.held,
    t, "with three legs a value 3 percent away is taken");
  // A second far leg in a row within 1800 of the remembered one: the two take the place of
  // the stored balance, as their mean with two legs, not used; nothing stays remembered.
  bj::TerrainProfile moved;
  bj::BalanceFar moved_far[2] = {};
  moved.balance[1] = -0.0230;
  moved.balance_quality[1] = 22;
  moved.balance_legs[1] = 8;
  moved.balance[0] = -0.0180;
  moved.balance_quality[0] = 22;
  moved.balance_legs[0] = 8;
  check(bj::learnLegBalance(&moved, 1, -0.0450, &moved_far[1]) == bj::BALANCE_FAR, t, "far once");
  check(
    moved.balance[1] == -0.0230 && moved.balance_legs[1] == 8 && moved.balanceUsable(1) &&
      moved_far[1].held && !moved_far[0].held,
    t, "held back: the stored one in use, the other direction remembers nothing");
  check(
    bj::learnLegBalance(&moved, 1, -0.0440, &moved_far[1]) == bj::BALANCE_AGAIN, t, "far twice");
  check(
    near(moved.balance[1], -0.0445, 1e-15) && moved.balance_legs[1] == 2 &&
      moved.balance_quality[1] == 43 && !moved.balanceUsable(1) && !moved_far[1].held,
    t, "the two take its place as two legs, not used");
  check(
    moved.balance[0] == -0.0180 && moved.balance_legs[0] == 8 && moved.balanceUsable(0), t,
    "the other direction is not touched");
  bj::learnLegBalance(&moved, 1, -0.0447, &moved_far[1]);
  check(!moved.balanceUsable(1) && moved.balance_legs[1] == 3, t, "three legs: not used yet");
  bj::learnLegBalance(&moved, 1, -0.0446, &moved_far[1]);
  check(moved.balanceUsable(1) && moved.balance_legs[1] == 4, t, "four legs: used again");
  // A second far leg that does not agree with the remembered one (1801 apart) is remembered
  // in its place; one exactly 1800 apart agrees.
  for (int apart = 1800; apart <= 1801; apart++) {
    bj::TerrainProfile twice;
    bj::BalanceFar twice_far = {};
    twice.balance[0] = 0.0;
    twice.balance_quality[0] = 30;
    twice.balance_legs[0] = 4;
    bj::learnLegBalance(&twice, 0, 0.0200, &twice_far);
    const double second = 0.0200 + apart * 1e-5;
    const bj::BalanceResult result = bj::learnLegBalance(&twice, 0, second, &twice_far);
    if (apart == 1800) {
      check(
        result == bj::BALANCE_AGAIN && near(twice.balance[0], 0.0290, 1e-15) && !twice_far.held, t,
        "two far legs 1.80 percent apart agree");
    } else {
      check(
        result == bj::BALANCE_FAR && twice.balance[0] == 0.0 && twice.balance_legs[0] == 4 &&
          twice_far.held && twice_far.value == second,
        t, "two far legs that do not agree: the later one is remembered");
    }
  }
  // A leg that is not far forgets the remembered one: far, near, far changes the balance only
  // by the share of the near one.
  bj::TerrainProfile skid;
  bj::BalanceFar skid_far = {};
  skid.balance[0] = -0.0180;
  skid.balance_quality[0] = 30;
  skid.balance_legs[0] = 4;
  check(bj::learnLegBalance(&skid, 0, 0.0100, &skid_far) == bj::BALANCE_FAR, t, "a skid");
  check(
    bj::learnLegBalance(&skid, 0, -0.0190, &skid_far) == bj::BALANCE_LEARNED && !skid_far.held &&
      near(skid.balance[0], -0.0182, 1e-15) && skid.balance_legs[0] == 5,
    t, "a good leg after it: stored, and the skid forgotten");
  check(
    bj::learnLegBalance(&skid, 0, 0.0100, &skid_far) == bj::BALANCE_FAR &&
      near(skid.balance[0], -0.0182, 1e-15) && skid.balance_legs[0] == 5,
    t, "a second skid later is the first of a row again");
  // Beyond its limit on either side, or not a number: nothing is stored and nothing is
  // remembered or forgotten.
  const bj::TerrainProfile kept = skid;
  check(
    bj::learnLegBalance(&skid, 0, 0.0501, &skid_far) == bj::BALANCE_LIMIT &&
      bj::learnLegBalance(&skid, 0, -0.0501, &skid_far) == bj::BALANCE_LIMIT &&
      bj::learnLegBalance(&skid, 0, std::nan(""), &skid_far) == bj::BALANCE_LIMIT,
    t, "beyond the limit is refused");
  check(
    skid.balance[0] == kept.balance[0] && skid.balance_legs[0] == kept.balance_legs[0] &&
      skid_far.held && skid_far.value == 0.0100,
    t, "and nothing changes");
  // A stored balance that is not a number, or beyond its limit, which this code never
  // stores, is taken as not known: the leg is the first one.
  for (double bad : {std::nan(""), 0.0700}) {
    bj::TerrainProfile broken;
    bj::BalanceFar none = {};
    broken.balance[1] = bad;
    broken.balance_quality[1] = 30;
    broken.balance_legs[1] = 4;
    check(
      bj::learnLegBalance(&broken, 1, -0.0180, &none) == bj::BALANCE_LEARNED &&
        broken.balance[1] == -0.0180 && broken.balance_legs[1] == 1 &&
        broken.balance_quality[1] == 60 && !broken.balanceUsable(1),
      t, "a stored balance that cannot be is not weighed");
  }
  // The limits of use: an uncertainty of 30, which is four legs.
  profile.balance_quality[0] = 30;
  profile.balance_legs[0] = 4;
  check(profile.balanceUsable(0), t, "0.30 percent is used");
  profile.balance_quality[0] = 31;
  check(!profile.balanceUsable(0), t, "0.31 percent is not");
  profile.balance_quality[0] = 30;
  profile.balance[0] = std::nan("");
  check(!profile.balanceUsable(0), t, "a balance that is not a number is not used");
  profile.balance[0] = 0.0501;
  check(!profile.balanceUsable(0), t, "nor one beyond its limit");
  // Command 160 with cmd 2 takes both away with the tables of the correction.
  profile.balance[1] = -0.0230;
  profile.balance_quality[1] = 30;
  profile.balance_legs[1] = 4;
  profile.factoryTrim();
  for (uint8_t direction = 0; direction < 2; direction++) {
    check(
      profile.balance[direction] == 0.0 && profile.balance_quality[direction] == bj::QUALITY_NONE &&
        profile.balance_legs[direction] == 0,
      t, "taken away");
  }
  // What refuses a leg before it is looked at, and the order of the reasons when more than
  // one holds: a slip, the limit, a dry run, a point below 0.30 m/s.
  bj::BalanceResult why = bj::BALANCE_NOTHING;
  check(
    !bj::legRefused(0, -0.0180, false, 0.30, &why) && why == bj::BALANCE_NOTHING, t, "not refused");
  check(!bj::legRefused(0, -0.0180, false, 0.50, &why), t, "nor at 0.50 m/s");
  check(!bj::legRefused(0, 0.05, false, 0.30, &why), t, "the limit itself is taken");
  check(bj::legRefused(1, -0.0180, false, 0.30, &why) && why == bj::BALANCE_SLIP, t, "a slip");
  check(bj::legRefused(0, -0.0600, false, 0.30, &why) && why == bj::BALANCE_LIMIT, t, "the limit");
  check(
    bj::legRefused(0, 0.0600, false, 0.30, &why) && why == bj::BALANCE_LIMIT, t,
    "the limit, on the other side");
  check(
    bj::legRefused(0, std::nan(""), false, 0.30, &why) && why == bj::BALANCE_LIMIT, t,
    "a balance that is not a number");
  check(bj::legRefused(0, -0.0180, true, 0.30, &why) && why == bj::BALANCE_DRY, t, "a dry run");
  for (double slow : {0.05, 0.10, 0.15}) {
    check(
      bj::legRefused(0, -0.0180, false, slow, &why) && why == bj::BALANCE_COARSE, t,
      "a point below 0.30 m/s does not count");
  }
  check(bj::legRefused(3, -0.0600, true, 0.05, &why) && why == bj::BALANCE_SLIP, t, "a slip first");
  check(bj::legRefused(0, -0.0600, true, 0.05, &why) && why == bj::BALANCE_LIMIT, t, "the limit");
  check(bj::legRefused(0, -0.0180, true, 0.05, &why) && why == bj::BALANCE_DRY, t, "the dry run");
  check(
    bj::legRefused(0, std::nan(""), true, 0.05, &why) && why == bj::BALANCE_LIMIT, t,
    "not a number, before the dry run");
  // The slips are a count of 32 bits: 65536 of them are not none.
  check(
    bj::legRefused(65536U, -0.0180, false, 0.30, &why) && why == bj::BALANCE_SLIP, t,
    "65536 slips");
  // Which results ask for the calibration to be written: the two that store.
  for (int result = 0; result <= 8; result++) {
    check(
      bj::balanceStored(static_cast<bj::BalanceResult>(result)) ==
        (result == bj::BALANCE_LEARNED || result == bj::BALANCE_AGAIN),
      t, "a write is asked after the two results that store, and after no other");
  }
  check(bj::BALANCE_AGAIN == 5 && bj::BALANCE_COARSE == 7 && bj::BALANCE_FAR == 8, t, "numbers");
  // The limits of speed on the set-point as the base carries it, in single precision.
  check(
    bj::holdSpeed(static_cast<float>(0.04)) && bj::holdSpeed(-static_cast<float>(0.04)) &&
      bj::holdSpeed(0.0395) && !bj::holdSpeed(0.0394) && !bj::holdSpeed(0.02) &&
      bj::holdSpeed(0.50),
    t, "a hold from 0.04 m/s as the base carries it");
  check(
    bj::fuseSpeed(static_cast<float>(0.20)) && bj::fuseSpeed(-static_cast<float>(0.20)) &&
      bj::fuseSpeed(0.2003) && bj::fuseSpeed(0.2005) && bj::fuseSpeed(static_cast<float>(0.2005)) &&
      !bj::fuseSpeed(0.2006) && !bj::fuseSpeed(0.30) && bj::fuseSpeed(0.05),
    t, "the encoders up to 0.20 m/s as the base carries it, 0.2005 included");
  // Line 1025.
  char text[220];
  bj::TerrainProfile shown;
  shown.balance[0] = -0.01652;
  shown.balance_quality[0] = 30;
  shown.balance_legs[0] = 4;
  shown.balance[1] = -0.02290;
  shown.balance_quality[1] = 43;
  shown.balance_legs[1] = 2;
  check(
    bj::formatBalanceLine(
      text, sizeof(text), 0, 4, bj::BALANCE_LEARNED, -0.016669, bj::BALANCE_AGAIN, -0.023014,
      shown) > 0,
    t, "line 1025 written");
  check(
    std::string(text) ==
      "{\"T\":1025,\"ter\":0,\"i\":4,\"rf\":1,\"ef\":-1667,\"rb\":5,\"eb\":-2301,\"kf\":-1652,"
      "\"uf\":30,\"nf\":4,\"kb\":-2290,\"ub\":43,\"nb\":2,\"use\":1}",
    t, "text of line 1025");
  shown.balance_quality[1] = 30;
  shown.balance_legs[1] = 4;
  shown.balance_quality[0] = 35;
  shown.balance_legs[0] = 3;
  bj::formatBalanceLine(
    text, sizeof(text), 0, 5, bj::BALANCE_FAR, 0.0312, bj::BALANCE_LEARNED, -0.0228, shown);
  check(
    std::string(text) ==
      "{\"T\":1025,\"ter\":0,\"i\":5,\"rf\":8,\"ef\":3120,\"rb\":1,\"eb\":-2280,\"kf\":-1652,"
      "\"uf\":35,\"nf\":3,\"kb\":-2290,\"ub\":30,\"nb\":4,\"use\":2}",
    t, "line 1025: a leg held back, and the balance backward alone in use");
  shown.balance_quality[0] = 30;
  shown.balance_legs[0] = 4;
  bj::formatBalanceLine(
    text, sizeof(text), 0, 5, bj::BALANCE_COARSE, -0.02, bj::BALANCE_DRY, -0.02, shown);
  check(std::string(text).find("\"use\":3}") != std::string::npos, t, "both in use: 3");
  bj::formatBalanceLine(
    text, sizeof(text), 3, 1, bj::BALANCE_NOTHING, -0.5, bj::BALANCE_SLIP, 0.7,
    bj::TerrainProfile());
  check(
    std::string(text) ==
      "{\"T\":1025,\"ter\":3,\"i\":1,\"rf\":0,\"ef\":0,\"rb\":4,\"eb\":0,\"kf\":0,"
      "\"uf\":255,\"nf\":0,\"kb\":0,\"ub\":255,\"nb\":0,\"use\":0}",
    t, "line 1025 with nothing found and with a slip: no value");
  // What a leg found is written within 99999 in size, whatever it is.
  bj::formatBalanceLine(
    text, sizeof(text), 0, 4, bj::BALANCE_LIMIT, -1e30, bj::BALANCE_LIMIT, std::nan(""),
    bj::TerrainProfile());
  check(
    std::string(text).find("\"rf\":2,\"ef\":-99999,\"rb\":2,\"eb\":99999,") != std::string::npos, t,
    "a value beyond every limit, and one that is not a number, within the field");
  char small[32];
  check(
    bj::formatBalanceLine(
      small, sizeof(small), 0, 4, bj::BALANCE_LEARNED, -0.0167, bj::BALANCE_LEARNED, -0.0230,
      shown) < 0,
    t, "1025: buffer too small said");
}

// REQ: SPD-033 SPD-024
void ft_h44_gain_by_speed()
{
  const char * t = "FT-H44";
  // The share of the integral gain of command 2 that the regulator of a side uses, by the
  // size of its set-point (SPD-033).
  const double at[] = {0.0, 0.02, 0.05, 0.075, 0.10, 0.15, 0.20, 0.30, 0.50, 1.0};
  const double share[] = {1.0, 1.0, 1.0, 1.0, 0.75, 0.5, 0.375, 0.25, 0.25, 0.25};
  for (int i = 0; i < 10; i++) {
    check(std::fabs(bj::integralShare(at[i]) - share[i]) < 1e-9, t, "the share at a set-point");
    check(
      std::fabs(bj::integralShare(-at[i]) - share[i]) < 1e-9, t,
      "the same share for the set-point of the other sign");
  }
  bool rises = false;
  bool outside = false;
  double last = 1.0;
  for (int k = 0; k <= 1000; k++) {
    const double now = bj::integralShare(k * 0.001);
    rises = rises || now > last + 1e-12;
    outside = outside || now < 0.25 - 1e-12 || now > 1.0 + 1e-12;
    last = now;
  }
  check(!rises, t, "the share never rises with the size of the set-point");
  check(!outside, t, "the share stays from a quarter to one");

  // The set-points of the ramp at the start of a leg of a calibration (SPD-024).
  check(bj::riseSetpoint(0.50, 0) == bj::HOLD_SPEED_MIN, t, "0.50 m/s: the first is 0.04 m/s");
  check(bj::riseSetpoint(0.50, 60) == bj::HOLD_SPEED_MIN, t, "0.50 m/s: not below 0.04 m/s");
  check(std::fabs(bj::riseSetpoint(0.50, 100) - 0.05) < 1e-9, t, "0.50 m/s: 0.05 after 0.1 s");
  check(std::fabs(bj::riseSetpoint(0.50, 500) - 0.25) < 1e-9, t, "0.50 m/s: half after 0.5 s");
  check(std::fabs(bj::riseSetpoint(0.50, 980) - 0.49) < 1e-9, t, "0.50 m/s: 0.49 after 0.98 s");
  check(bj::riseSetpoint(0.50, 1000) == 0.50, t, "0.50 m/s: the speed after 1 s");
  check(bj::riseSetpoint(0.50, 60000) == 0.50, t, "0.50 m/s: the speed from then on");
  check(bj::riseSetpoint(0.30, 100) == bj::HOLD_SPEED_MIN, t, "0.30 m/s: 0.04 after 0.1 s");
  check(std::fabs(bj::riseSetpoint(0.30, 200) - 0.06) < 1e-9, t, "0.30 m/s: 0.06 after 0.2 s");
  check(bj::riseSetpoint(0.20, 0) == bj::HOLD_SPEED_MIN, t, "0.20 m/s: a ramp");
  check(bj::riseSetpoint(0.15, 0) == 0.15, t, "0.15 m/s: no ramp, the speed at once");
  check(bj::riseSetpoint(0.05, 0) == 0.05, t, "0.05 m/s: no ramp, the speed at once");

  // The set-points of the ramp at the end, by the travel left to the place of the stop
  // (SPD-024; FW-D-078): the square root of twice that travel times the speed over 1 s.
  check(bj::brakeSetpoint(0.50, 0.25) == 0.50, t, "0.50 m/s: the speed where the ramp begins");
  check(bj::brakeSetpoint(0.50, 0.40) == 0.50, t, "0.50 m/s: not above the speed");
  check(
    std::fabs(bj::brakeSetpoint(0.50, 0.0625) - 0.25) < 1e-9, t,
    "0.50 m/s: half the speed at a quarter of the travel of the ramp");
  check(std::fabs(bj::brakeSetpoint(0.50, 0.01) - 0.10) < 1e-9, t, "0.50 m/s: 0.10 at 10 mm");
  check(bj::brakeSetpoint(0.50, 0.001) == bj::HOLD_SPEED_MIN, t, "0.50 m/s: not below 0.04 m/s");
  check(bj::brakeSetpoint(0.50, 0.0) == 0.0, t, "0.50 m/s: zero at the place of the stop");
  check(bj::brakeSetpoint(0.50, -0.003) == 0.0, t, "0.50 m/s: zero past the place of the stop");
  check(bj::brakeSetpoint(0.30, 0.15) == 0.30, t, "0.30 m/s: the speed where the ramp begins");
  check(
    std::fabs(bj::brakeSetpoint(0.30, 0.0375) - 0.15) < 1e-9, t,
    "0.30 m/s: half the speed at a quarter of the travel of the ramp");
  bool falls = false;
  double before = 0.0;
  for (int k = 1; k <= 300; k++) {
    const double now = bj::brakeSetpoint(0.50, k * 0.001);
    falls = falls || now < before - 1e-12;
    before = now;
  }
  check(!falls, t, "the set-point never falls as the travel left grows");
  // Review of 45935e9, R99-15 and R99-10.
  check(bj::brakeSetpoint(0.02, 0.10) == 0.02, t, "a speed below 0.04 m/s: never above it");
  check(bj::brakeSetpoint(0.02, 0.001) == 0.02, t, "nor close to the place of the stop");
  check(bj::brakeSetpoint(0.50, std::nan("")) == 0.0, t, "a travel that is not a number: zero");
  check(bj::brakeSetpoint(std::nan(""), 0.10) == 0.0, t, "a speed that is not a number: zero");
  bj::Regulator regulator;
  regulator.setGains(20.0, 2000.0, 0.0);
  regulator.reset(0.0);
  const double with_gains = regulator.compute(0.10, 0.0, 0.075);
  regulator.setGains(20.0, std::nan(""), 0.0);
  regulator.setGains(std::nan(""), 2000.0, 0.0);
  regulator.reset(0.0);
  check(
    regulator.compute(0.10, 0.0, 0.075) == with_gains, t, "a gain that is not a number: refused");
  bj::TerrainProfile few;
  few.balance[0] = -0.018;
  few.balance_quality[0] = 1;
  few.balance_legs[0] = 1;
  check(!few.balanceUsable(0), t, "a balance with one leg is not used, whatever its uncertainty");
  few.balance_legs[0] = 3;
  check(!few.balanceUsable(0), t, "nor with three");
  few.balance_legs[0] = 4;
  few.balance_quality[0] = 30;
  check(few.balanceUsable(0), t, "with four legs and an uncertainty of 0.30 percent it is");
}

// REQ: SPD-024 SPD-029 SPD-030
void ft_h47_review_holes()
{
  const char * t = "FT-H47";
  // Review of 45935e9, R99-13: where the ramp at the end of a leg begins.
  check(bj::rampDistance(0.30) == 0.15, t, "the ramp of a leg at 0.30 m/s begins 0.15 m before");
  check(bj::rampDistance(0.50) == 0.25, t, "the one of a leg at 0.50 m/s 0.25 m before");
  check(bj::rampDistance(0.15) == 0.0, t, "a leg at 0.15 m/s has none");
  // R99-16: the two limits at which the encoders are dropped. The rover stands (no travel)
  // and the gyro says a rate: the error is that rate times the time of the step.
  bj::HeadingFusion at_limit;
  at_limit.begin(true, 0.0);
  at_limit.step(0.0625, 4.0, 0.0, 0.0);  // error 0.25 degrees: a bias of 0.25, the limit
  check(at_limit.dropped(), t, "a bias of the limit itself is at the limit");
  bj::HeadingFusion two_seconds;
  two_seconds.begin(true, 0.0);
  two_seconds.step(0.25, 2.0, 0.0, 0.0);  // error 0.5 degrees, not beyond the gate: 2 s at it
  check(two_seconds.dropped() && two_seconds.gates() == 0, t, "2 s at the limit: dropped");
  bj::HeadingFusion less;
  less.begin(true, 0.0);
  less.step(0.25, 1.75, 0.0, 0.0);
  check(!less.dropped(), t, "1.75 s: not dropped");
  // R99-11: far is told on the two values as line 1025 prints them, each in whole parts per
  // hundred thousand. A stored balance that prints 0 and a leg that prints 1801 are far.
  bj::TerrainProfile profile;
  profile.balance[0] = 0.000004;
  profile.balance_legs[0] = 4;
  profile.balance_quality[0] = bj::balanceLegsQuality(4);
  bj::BalanceFar far = {false, 0.0};
  check(
    bj::learnLegBalance(&profile, 0, 0.018008, &far) == bj::BALANCE_FAR && far.held, t,
    "0 and 1801 as printed are far");
  profile.balance[0] = 0.000004;
  profile.balance_legs[0] = 4;
  bj::BalanceFar near = {false, 0.0};
  check(
    bj::learnLegBalance(&profile, 0, 0.018004, &near) == bj::BALANCE_LEARNED, t,
    "0 and 1800 as printed are not");
  // R99-31: a second far leg that is far from the remembered one on either side does not
  // join it: it takes its place.
  for (double second : {0.049, 0.010}) {
    profile.balance[0] = -0.010;
    profile.balance_legs[0] = 4;
    bj::BalanceFar kept = {false, 0.0};
    check(
      bj::learnLegBalance(&profile, 0, 0.030, &kept) == bj::BALANCE_FAR && kept.value == 0.030, t,
      "a far leg is remembered");
    check(
      bj::learnLegBalance(&profile, 0, second, &kept) == bj::BALANCE_FAR && kept.held &&
        kept.value == second && profile.balance[0] == -0.010 && profile.balance_legs[0] == 4,
      t, "a second far leg far from the first, above or below, takes its place");
  }
}

int main()
{
  ft_h34_emergency_latch();
  ft_h01_timeout();
  ft_h02_input_select();
  ft_h03_windowed_speed();
  ft_h04_regulator();
  ft_h05_period_speed();
  ft_h06_capture_check();
  ft_h07_extended_line();
  ft_h10_consumption();
  ft_h11_screens();
  ft_h12_answers();
  ft_h18_start_phases();
  ft_h19_first_flash_faults();
  ft_h20_decoder();
  ft_h21_diagnostics();
  ft_h22_output_map();
  ft_h23_battery();
  ft_h25_adaptation();
  ft_h26_heading();
  ft_h28_record();
  ft_h29_calibration_logic();
  ft_h29_radio_handoff();
  ft_h36_fused_heading();
  ft_h37_side_balance();
  ft_h44_gain_by_speed();
  ft_h47_review_holes();
  std::printf("%d checks, %d failed\n", checks, failures);
  return failures;
}
