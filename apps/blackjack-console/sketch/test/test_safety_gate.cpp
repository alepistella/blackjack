// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Host tests of the safety logic of the sketch (BJ-SRS-QLT-011).

#include "../safety_gate.hpp"

#include "bj_test.hpp"

using bj::LineKind;
using bj::ParsedLine;
using bj::SafetyGate;
using Verdict = bj::SafetyGate::Verdict;

namespace
{

const char FORWARD[] = "{\"T\":13,\"X\":0.2,\"Z\":0}";
const char ZERO[] = "{\"T\":13,\"X\":0,\"Z\":0}";
const char STOP[] = "{\"T\":0}";
const char RESET[] = "{\"T\":999}";
const char FEEDBACK_ON[] = "{\"T\":131,\"cmd\":1}";

char g_out[SafetyGate::LINE_CHARS];

/// Offer one line to the gate.
Verdict offer(SafetyGate & gate, const char * line, uint32_t now)
{
  return gate.filter(line, now, g_out, sizeof(g_out));
}

/// One pass of the loop of the sketch, as BridgeLink does it.
/// \return true when zero speed was sent in this pass.
bool pass(SafetyGate & gate, uint32_t now)
{
  gate.poll(now);
  if (gate.zeroSpeedDue(now)) {
    gate.zeroSpeedQueued(now);
    return true;
  }
  return false;
}

/// Bring a gate to normal work: first zero sent, alive seen, not tripped.
void start(SafetyGate & gate, uint32_t now)
{
  pass(gate, now);
  gate.alive(now);
  pass(gate, now);
}

/// Count the zero speeds sent while time runs, one pass every 10 ms.
int zerosBetween(SafetyGate & gate, uint32_t from, uint32_t to)
{
  int zeros = 0;
  for (uint32_t now = from; now != to; now += 10) {
    if (pass(gate, now)) {
      zeros++;
    }
  }
  return zeros;
}

}  // namespace

// ---------------------------------------------------------------- reading a line

// This file is built and run on the host, with no part of the Arduino core.
// REQ: BJ-SRS-QLT-011 BJ-SRS-SAF-005 BJ-SRS-SAF-010
BJ_TEST(the_kind_of_a_line_comes_from_its_type)
{
  EXPECT(bj::parseLine(FORWARD).kind == LineKind::VELOCITY);
  EXPECT(bj::parseLine(STOP).kind == LineKind::STOP);
  EXPECT(bj::parseLine(RESET).kind == LineKind::STOP_RESET);
  EXPECT(bj::parseLine("{\"T\":126}").kind == LineKind::SETUP);
  EXPECT(bj::parseLine(FEEDBACK_ON).kind == LineKind::SETUP);
  EXPECT(bj::parseLine("{\"T\":142,\"cmd\":50}").kind == LineKind::SETUP);
  EXPECT(bj::parseLine("{\"T\":143,\"cmd\":0}").kind == LineKind::SETUP);
  EXPECT(bj::parseLine("{\"T\":1,\"L\":0.5,\"R\":0.5}").kind == LineKind::FORBIDDEN);
  EXPECT(bj::parseLine("{\"T\":11,\"L\":255,\"R\":255}").kind == LineKind::FORBIDDEN);
  EXPECT(bj::parseLine("{\"T\":130}").kind == LineKind::OTHER);
  EXPECT(bj::parseLine("{\"T\":-3}").kind == LineKind::OTHER);
}

// REQ: BJ-SRS-SAF-018
BJ_TEST(a_velocity_line_gives_its_two_speeds)
{
  const ParsedLine line = bj::parseLine(" { \"Z\" : -1.5e0 , \"X\" : 0.25 , \"T\" : 13 } \r");
  EXPECT(line.kind == LineKind::VELOCITY);
  EXPECT(line.type == 13);
  EXPECT(line.linear == 0.25);
  EXPECT(line.angular == -1.5);
  EXPECT(bj::parseLine("{\"T\":13,\"X\":2E-1,\"Z\":1e+0}").linear == 0.2);
  EXPECT(bj::parseLine("{\"T\":13,\"X\":0,\"Z\":10.5}").angular == 10.5);
}

// REQ: BJ-SRS-SAF-005 BJ-SRS-SAF-018
BJ_TEST(a_line_that_could_be_read_in_two_ways_is_invalid)
{
  const char * const lines[] = {
    "",
    "hello",
    "{",
    "{}",
    "[{\"T\":13}]",
    "{\"X\":0.1,\"Z\":0}",                       // no type
    "{\"T\":13}",                               // velocity with no speed
    "{\"T\":13,\"X\":0.1}",                      // no angular speed
    "{\"T\":13,\"X\":\"0.1\",\"Z\":0}",            // speed as text
    "{\"T\":\"13\",\"X\":0.1,\"Z\":0}",            // type as text
    "{\"T\":13.5,\"X\":0.1,\"Z\":0}",            // type not whole
    "{\"T\":1e1}",                              // type with an exponent
    "{\"T\":1E1}",                              // the same, capital letter
    "{\"T\":013,\"X\":0.1,\"Z\":0}",            // type with a leading zero
    "{\"T\":0,\"T\":13,\"X\":0.5,\"Z\":0}",        // type twice
    "{\"T\":13,\"X\":0,\"X\":0.5,\"Z\":0}",        // speed twice
    "{\"T\":13,\"X\":0,\"Z\":0,\"Z\":2}",          // speed twice
    "{\"T\":13,\"X\":0.1,\"Z\":0",               // not closed
    "{\"T\":13,\"X\":0.1,\"Z\":0}{\"T\":13}",      // two objects
    "{\"T\":13,\"X\":0.1,\"Z\":0} x",            // text after the object
    "{\"T\":13,\"X\":.1,\"Z\":0}",               // number with no digit before the point
    "{\"T\":13,\"X\":1.,\"Z\":0}",               // number with no digit after the point
    "{\"T\":13,\"X\":01,\"Z\":0}",               // leading zero
    "{\"T\":13,\"X\":-,\"Z\":0}",                // sign alone
    "{\"T\":13,\"X\":1e,\"Z\":0}",               // exponent with no digit
    "{\"T\":13,\"X\":NaN,\"Z\":0}",              // not a number
    "{\"T\":13 \"X\":0.1,\"Z\":0}",              // comma missing
    "{\"T\":13,}",                              // member missing
    "{\"T\" 13}",                               // colon missing
    "{T:13}",                                   // name without quotes
    "{\"T\":13,\"X\":0.1,\"Z\":0,\"n\":\"abc}",    // text not closed
    "{\"T\":0,\"a\":[1,2}",                      // list not closed
    "{\"T\":99999999999}",                      // type out of range
    "{\"T\":0,\"a\":[[[[[[1]]]]]]}",              // lists nested too deep
    "{\"T\":0,\"o\":{1:2}}",                    // inner object with a name that is not text
    "{\"T\":0,\"o\":{\"a\" 2}}",                 // inner object with no colon
    "{\"T\":0,\"a\":[1,x]}",                    // inner list with a value that is none
  };
  for (const char * line : lines) {
    if (bj::parseLine(line).kind != LineKind::INVALID) {
      bj_test::fail(__FILE__, __LINE__, line);
    }
  }
}

// REQ: BJ-SRS-SAF-005
BJ_TEST(members_that_are_not_read_are_skipped)
{
  const char line[] =
    "{\"n\":\"a \\\" } b\",\"l\":[1,[2,\"]\"],{\"T\":13}],\"o\":{\"T\":1,\"s\":\"}\"},"
    "\"b\":true,\"u\":null,\"T\":0}";
  EXPECT(bj::parseLine(line).kind == LineKind::STOP);
  EXPECT(bj::parseLine("{\"T\":130,\"X\":\"text\",\"Z\":[1]}").kind == LineKind::OTHER);
  EXPECT(bj::parseLine("{\"a\":[],\"o\":{ },\"T\":999}").kind == LineKind::STOP_RESET);
  EXPECT(bj::parseLine("\t{\n\"a\":-1.5,\"b\":false,\t\"T\":0\n}\n").kind == LineKind::STOP);
  EXPECT(bj::parseLine("{\"T\":13,\"X\":1e-99999,\"Z\":0}").linear == 0.0);
}

// REQ: BJ-SRS-SAF-018
BJ_TEST(a_velocity_line_is_written_with_three_decimals)
{
  char out[SafetyGate::LINE_CHARS];
  EXPECT(bj::writeVelocityLine(0.2, -1.5, out, sizeof(out)));
  EXPECT_TEXT(out, "{\"T\":13,\"X\":0.200,\"Z\":-1.500}");
  EXPECT(bj::writeVelocityLine(-0.0004, 0.0006, out, sizeof(out)));
  EXPECT_TEXT(out, "{\"T\":13,\"X\":0.000,\"Z\":0.001}");
  EXPECT(bj::writeVelocityLine(-0.05, 2.0, out, sizeof(out)));
  EXPECT_TEXT(out, "{\"T\":13,\"X\":-0.050,\"Z\":2.000}");
  char small[8];
  EXPECT(!bj::writeVelocityLine(0.2, 0.0, small, sizeof(small)));
  EXPECT_TEXT(small, "");
  EXPECT(!bj::writeVelocityLine(0.2, 0.0, small, 0));
}

// ---------------------------------------------------------------- start

// REQ: BJ-SRS-SAF-016
BJ_TEST(the_gate_starts_tripped_and_asks_for_zero_speed_first)
{
  SafetyGate gate;
  EXPECT(gate.watchdogTripped());
  EXPECT(gate.watchdogTrips() == 0);
  EXPECT(!gate.emergency());
  EXPECT(gate.zeroSpeedDue(0));
  // Before the first zero nothing passes but the stop and its reset.
  EXPECT(offer(gate, FORWARD, 0) == Verdict::DISCARD);
  EXPECT(offer(gate, ZERO, 0) == Verdict::DISCARD);
  EXPECT(offer(gate, FEEDBACK_ON, 0) == Verdict::DISCARD);
  EXPECT(offer(gate, STOP, 0) == Verdict::RELAY);
  EXPECT(offer(gate, RESET, 0) == Verdict::RELAY);
  EXPECT(gate.linesNotRelayed() == 3);
  EXPECT(pass(gate, 5));
  EXPECT(offer(gate, FEEDBACK_ON, 6) == Verdict::RELAY);
  EXPECT(offer(gate, FORWARD, 6) == Verdict::DISCARD);  // still tripped: no alive yet
}

// REQ: BJ-SRS-SAF-016 BJ-SRS-SAF-009
BJ_TEST(an_alive_before_the_first_zero_does_not_open_the_gate)
{
  SafetyGate gate;
  gate.alive(0);
  gate.poll(1);
  EXPECT(gate.watchdogTripped());
  EXPECT(offer(gate, FORWARD, 1) == Verdict::DISCARD);
  EXPECT(gate.zeroSpeedDue(1));
  gate.zeroSpeedQueued(1);
  gate.poll(2);
  EXPECT(!gate.watchdogTripped());
  EXPECT(gate.watchdogTrips() == 0);
  EXPECT(offer(gate, FORWARD, 2) == Verdict::REWRITTEN);
}

// ---------------------------------------------------------------- limits

// REQ: BJ-SRS-SAF-018
BJ_TEST(a_velocity_line_is_limited_and_rewritten)
{
  SafetyGate gate;
  start(gate, 100);
  EXPECT(offer(gate, FORWARD, 110) == Verdict::REWRITTEN);
  EXPECT_TEXT(g_out, "{\"T\":13,\"X\":0.200,\"Z\":0.000}");
  EXPECT(gate.linesLimited() == 0);
  EXPECT(offer(gate, "{\"T\":13,\"X\":3,\"Z\":-9}", 120) == Verdict::REWRITTEN);
  EXPECT_TEXT(g_out, "{\"T\":13,\"X\":0.500,\"Z\":-5.800}");
  EXPECT(offer(gate, "{\"T\":13,\"X\":-1e300,\"Z\":1e999}", 130) == Verdict::REWRITTEN);
  EXPECT_TEXT(g_out, "{\"T\":13,\"X\":-0.500,\"Z\":5.800}");
  EXPECT(offer(gate, "{\"T\":13,\"X\":0.5,\"Z\":2.0}", 140) == Verdict::REWRITTEN);
  EXPECT_TEXT(g_out, "{\"T\":13,\"X\":0.500,\"Z\":2.000}");
  EXPECT(gate.linesLimited() == 2);
  EXPECT(offer(gate, "{\"T\":13,\"X\":0.1,\"Z\":6.5}", 150) == Verdict::REWRITTEN);
  EXPECT_TEXT(g_out, "{\"T\":13,\"X\":0.100,\"Z\":5.800}");
  EXPECT(gate.linesLimited() == 3);
  EXPECT(gate.linesNotRelayed() == 0);
}

// REQ: BJ-SRS-SAF-018
BJ_TEST(a_buffer_too_small_for_the_line_discards_it)
{
  SafetyGate gate;
  start(gate, 100);
  char small[8];
  EXPECT(gate.filter(FORWARD, 110, small, sizeof(small)) == Verdict::DISCARD);
  EXPECT(gate.linesNotRelayed() == 1);
}

// REQ: BJ-SRS-SAF-005
BJ_TEST(forbidden_and_invalid_lines_are_never_relayed)
{
  SafetyGate gate;
  start(gate, 100);
  EXPECT(offer(gate, "{\"T\":1,\"L\":0.5,\"R\":0.5}", 110) == Verdict::DISCARD);
  EXPECT(offer(gate, "{\"T\":11,\"L\":255,\"R\":255}", 110) == Verdict::DISCARD);
  EXPECT(offer(gate, "not a line", 110) == Verdict::DISCARD);
  EXPECT(gate.linesNotRelayed() == 3);
  EXPECT(offer(gate, "{\"T\":130}", 110) == Verdict::RELAY);
  EXPECT(offer(gate, FEEDBACK_ON, 110) == Verdict::RELAY);
}

// ---------------------------------------------------------------- stop latch

// REQ: BJ-SRS-SAF-005 BJ-SRS-SAF-010
BJ_TEST(the_stop_latch_leaves_only_the_allow_list)
{
  SafetyGate gate;
  start(gate, 100);
  gate.setEmergency(true);
  EXPECT(gate.emergency());
  EXPECT(offer(gate, FORWARD, 110) == Verdict::DISCARD);
  EXPECT(offer(gate, "{\"T\":130}", 110) == Verdict::DISCARD);
  EXPECT(offer(gate, "{\"T\":13,\"X\":0,\"Z\":0.5}", 110) == Verdict::DISCARD);  // a turn is motion
  EXPECT(gate.linesNotRelayed() == 3);
  EXPECT(offer(gate, STOP, 110) == Verdict::RELAY);
  EXPECT(offer(gate, RESET, 110) == Verdict::RELAY);
  EXPECT(offer(gate, "{\"T\":126}", 110) == Verdict::RELAY);
  EXPECT(offer(gate, FEEDBACK_ON, 110) == Verdict::RELAY);
  EXPECT(offer(gate, "{\"T\":142,\"cmd\":50}", 110) == Verdict::RELAY);
  EXPECT(offer(gate, "{\"T\":143,\"cmd\":0}", 110) == Verdict::RELAY);
  EXPECT(offer(gate, ZERO, 110) == Verdict::REWRITTEN);
  EXPECT_TEXT(g_out, "{\"T\":13,\"X\":0.000,\"Z\":0.000}");
  // A speed that is zero once written with three decimals is a zero speed.
  EXPECT(offer(gate, "{\"T\":13,\"X\":0.0004,\"Z\":0}", 110) == Verdict::REWRITTEN);
  EXPECT(gate.linesNotRelayed() == 3);
}

// REQ: BJ-SRS-SAF-006
BJ_TEST(the_stop_latch_is_released_only_by_its_release)
{
  SafetyGate gate;
  start(gate, 100);
  gate.setEmergency(true);
  // Alive messages, time, a trip of the watchdog and its recovery do not release it.
  for (uint32_t now = 100; now < 5000; now += 100) {
    gate.alive(now);
    pass(gate, now);
  }
  zerosBetween(gate, 5000, 8000);
  gate.alive(8000);
  pass(gate, 8000);
  EXPECT(!gate.watchdogTripped());
  EXPECT(gate.emergency());
  EXPECT(offer(gate, FORWARD, 8010) == Verdict::DISCARD);
  gate.setEmergency(false);
  EXPECT(!gate.emergency());
  EXPECT(offer(gate, FORWARD, 8020) == Verdict::REWRITTEN);
}

// ---------------------------------------------------------------- watchdog

// REQ: BJ-SRS-SAF-009 BJ-SRS-SAF-021
BJ_TEST(the_watchdog_trips_after_one_second_without_alive)
{
  SafetyGate gate;
  start(gate, 100);
  EXPECT(offer(gate, FORWARD, 110) == Verdict::REWRITTEN);
  gate.poll(1099);
  EXPECT(!gate.watchdogTripped());
  EXPECT(!gate.zeroSpeedDue(1099));
  gate.poll(1100);
  EXPECT(gate.watchdogTripped());
  EXPECT(gate.watchdogTrips() == 1);
  EXPECT(gate.zeroSpeedDue(1100));  // zero speed at once, not after the period
  gate.zeroSpeedQueued(1100);
  EXPECT(offer(gate, FORWARD, 1110) == Verdict::DISCARD);
  EXPECT(offer(gate, STOP, 1110) == Verdict::RELAY);
  EXPECT(offer(gate, ZERO, 1110) == Verdict::REWRITTEN);
}

// REQ: BJ-SRS-SAF-009
BJ_TEST(zero_speed_is_sent_every_half_second_while_tripped)
{
  SafetyGate gate;
  start(gate, 100);
  // Trip at 1100; zeros at 1100, 1600, 2100, 2600, 3100, 3600.
  EXPECT(zerosBetween(gate, 110, 4100) == 6);
  EXPECT(gate.watchdogTrips() == 1);
}

// REQ: BJ-SRS-SAF-009 BJ-SRS-SAF-021
BJ_TEST(alive_messages_close_the_trip_and_every_trip_is_counted)
{
  SafetyGate gate;
  start(gate, 100);
  zerosBetween(gate, 110, 2000);
  EXPECT(gate.watchdogTripped());
  gate.alive(2000);
  EXPECT(!pass(gate, 2000));
  EXPECT(!gate.watchdogTripped());
  EXPECT(offer(gate, FORWARD, 2010) == Verdict::REWRITTEN);
  // Alive at 5 Hz keeps it closed.
  for (uint32_t now = 2000; now < 6000; now += 10) {
    if (now % 200 == 0) {
      gate.alive(now);
      offer(gate, FORWARD, now);
    }
    EXPECT(!pass(gate, now));
  }
  EXPECT(gate.watchdogTrips() == 1);
  zerosBetween(gate, 6000, 8000);
  EXPECT(gate.watchdogTrips() == 2);
}

// REQ: BJ-SRS-SAF-009
BJ_TEST(the_roll_over_of_the_clock_does_not_trip_the_watchdog)
{
  SafetyGate gate;
  const uint32_t before = 0xFFFFFF00u;
  start(gate, before);
  gate.alive(before + 200);
  EXPECT(!pass(gate, before + 300));  // 0x0000002C after the roll-over
  EXPECT(!gate.watchdogTripped());
  gate.poll(before + 1200);
  EXPECT(gate.watchdogTripped());
}

// ---------------------------------------------------------------- motion line not renewed

// REQ: BJ-SRS-SAF-019
BJ_TEST(a_motion_line_not_renewed_for_one_second_gives_zero_speed)
{
  SafetyGate gate;
  start(gate, 100);
  EXPECT(offer(gate, FORWARD, 200) == Verdict::REWRITTEN);
  int zeros = 0;
  uint32_t first = 0;
  for (uint32_t now = 200; now < 3000; now += 10) {
    if (now % 200 == 0) {
      gate.alive(now);  // Linux is alive, only the motion line is missing
    }
    if (pass(gate, now)) {
      zeros++;
      first = first == 0 ? now : first;
    }
  }
  EXPECT(zeros == 1);  // once: after it the last motion line is zero
  EXPECT(first == 1200);
  EXPECT(gate.motionTimeouts() == 1);
  EXPECT(!gate.watchdogTripped());
}

// REQ: BJ-SRS-SAF-019
BJ_TEST(renewed_motion_lines_and_zero_lines_give_no_time_out)
{
  SafetyGate gate;
  start(gate, 100);
  for (uint32_t now = 100; now < 4000; now += 10) {
    if (now % 100 == 0) {
      gate.alive(now);
      EXPECT(offer(gate, FORWARD, now) == Verdict::REWRITTEN);
    }
    EXPECT(!pass(gate, now));
  }
  EXPECT(offer(gate, ZERO, 4000) == Verdict::REWRITTEN);
  for (uint32_t now = 4000; now < 8000; now += 10) {
    if (now % 100 == 0) {
      gate.alive(now);
    }
    EXPECT(!pass(gate, now));
  }
  EXPECT(gate.motionTimeouts() == 0);
}

// REQ: BJ-SRS-SAF-019 BJ-SRS-SAF-005
BJ_TEST(motion_lines_discarded_by_the_stop_latch_do_not_renew_the_motion)
{
  SafetyGate gate;
  start(gate, 100);
  EXPECT(offer(gate, FORWARD, 200) == Verdict::REWRITTEN);
  gate.setEmergency(true);
  int zeros = 0;
  for (uint32_t now = 200; now < 2000; now += 10) {
    if (now % 100 == 0) {
      gate.alive(now);
      EXPECT(offer(gate, FORWARD, now) == Verdict::DISCARD);
    }
    if (pass(gate, now)) {
      zeros++;
    }
  }
  EXPECT(zeros == 1);
  EXPECT(gate.motionTimeouts() == 1);
}

int main()
{
  return bj_test::runAll();
}
