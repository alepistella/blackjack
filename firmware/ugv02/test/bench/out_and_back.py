#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Run the calibration out and back of the base, one speed after the other.

Bench procedure FT-B22 of BJ-FTP-001 (BJ-FRS-SPD-022 to SPD-027), for WV 0.96
BJ 0.9.4 or later; steps and lines in BJ-FIC-001, chapter 6.4. THIS TOOL
MOVES THE WHEELS: the rover on its start line, the lane free for the leg plus
1 m beyond each end, a person at the rover. Ctrl-C stops the wheels (command
163 with 0, then command 0); with the tool gone the base commands the stop
by itself after 0.5 s, and the rover then rolls out (about 0.2 m from
0.5 m/s, to be measured in FT-B22).

Usage: out_and_back.py <serial port> <prefix of the files to write>
           --terrain=<0 to 4> [--points=<list, as 1,2,3,4,5>] [--mm=<leg>]
           [--target=<uncertainty>] [--cycles=<most cycles per speed>]
           [--no-tape] [--no-map] [--dry] [--trace] [--gains=<P,I,D,L or keep>]
           [--fused=<0 or 1>] [--one-way] [--straight=<mm>]
           [--balances=<forward>,<backward> or off] [--forget] [--write]
       out_and_back.py --self-test

Opening the port restarts the board with this adapter, so the tool waits for
20 feedback lines 1001 (at most 60 s). The owner confirms rearm and a
separate keyed zero in the same UART session, then the tool waits 11 s
for a fresh gyro zero. It sends the gains
of the speed regulator with command 2 (20,2000,0,255 when not given, the ones
of the base at power-on: from WV 0.96 BJ 0.9.8 the base uses the integral
gain given up to 0.075 m/s and a quarter of it, 500, from 0.30 m/s, which
is the 500 of the floor runs of the records before it; with
--gains=keep nothing is sent), chooses the
terrain (command 165) and input 3 (command 151), and for each point of the
list (0.02, 0.05, 0.10, 0.15, 0.30, 0.50 m/s for 0 to 5; 1 to 5 when the
list is not given) starts cycles with command 163, keeping each alive with
command 164 every 0.2 s, until both legs say `lrn` 1 and an uncertainty `q` at
or below the target (20 when not given), or the most cycles (8) are done.
Below 0.15 m/s the tool records a complete characterization pair without
testing any score target.
The uncertainty is how much the last leg still changed the value, with the
change of the zero of the gyro across the leg: it says that the value has
settled, not that it is true (BJ-FIC-001, 6.4). For each cycle the tool also
prints half the difference between the forward and the backward correction
and the constant error of the zero of the gyro that would give all of it
(positive when the gyro reads a rate to the left larger than the true one,
that is when the zero in use is too low): that error is the one thing the
uncertainty cannot see.
After the first cycle of a point it asks for two readings of the tape, in
millimetres: L, from the start line to where the rover stopped at the far
end; r, how far it stands from the start line now (positive when it stopped
short of it). From them it computes the forward and the backward travel per
count and sends them with command 162. With --no-tape nothing is asked and
the travel is left as it is. After the last point it fits the map of the
output of each direction to the legs and sends it with command 156, unless
--no-map is given or fewer than three points were run. At the end it puts
input 0 back. The readings of the tape are used only with the coefficient
of the terrain at 1.00 (command 158): with another value the tool stops
before it moves, because the sums of the travel hold for 1.00 only. With
--dry every cycle is a dry run (field `dry` 1): the base runs it whole and
learns and stores nothing, nothing is asked and nothing is sent to the
tables: the way to try the procedure with the rover on its stand. With
--trace command 161 is sent with every keepalive, so that the log holds
the heading of the hold, its correction and the bias found five times a
second during the legs (lines 1019), and the extended feedback is
switched on (command 150): line 1010 with the counts, the measured speeds
and the outputs of the two sides after each line 1001. It stays on until the
next power-on. With --fused the fused heading is switched off (0) or on
(1) with command 160 before the first cycle; it stays so until the next
power-on. With --one-way the tool stops the cycle when the record of the
leg forward comes, at the end of the rest that follows it, so that the
rover stays at the far end to be read on the floor; nothing is learned
from a cycle that is not completed. With --straight no cycle is run: the
tool drives one run with plain wheel commands (command 1, renewed every
0.2 s) at the speed of the first point, forward for a positive number of
millimetres and backward for a negative one, with the hold of the base,
and sets the wheels to zero when the mean of the counts of the two sides
says that travel; it needs --trace for the counts. It is the way to read
one direction alone on the floor; nothing is learned by the calibration.
With --balances two side balances, in parts per hundred thousand, are
given to the base for the motion forward and backward (command 160 with
7; WV 0.96 BJ 0.9.6 or later), or their use is ended with off (8); they
stay as given until the next power-on. With --write the two given are
written in place of the stored ones of the terrain (command 160 with 9; WV
0.96 BJ 0.9.7 or later). With --forget the tables of the correction and
the two side balances of the terrain are put back to the factory values
before anything else (command 160 with 2), so that the base finds them
again from nothing.

Files: <prefix>.log, every line sent and received with its time;
<prefix>_legs.csv, one row per leg. --self-test opens no port: it checks the
sums of this file and prints their count.
"""

import csv
import json
import math
import sys
import time

from emergency_rearm import authorize_bench_motion

BAUD = 115200
BEFORE_LINES = 20
BEFORE_SECONDS_MAX = 60.0
SETTLE_SECONDS = 11.0
KEEPALIVE_SECONDS = 0.2
SPEEDS = (0.02, 0.05, 0.10, 0.15, 0.30, 0.50)
HOLD_ANSWER = 1.6
LEG_MIN_MM = 1000
LEG_MAX_MM = 3000
SCALE_MIN = 9000
SCALE_MAX = 10500
MAP_REFERENCE_MV = 11320.0
MAP_OFFSET_MAX = 60.0
MAP_SLOPE_MAX = 600.0
COUNT_MM = math.pi * 80.0 / 660.0
LEG_FIELDS = (
    'ter', 'i', 'd', 'nl', 'nr', 'mm', 'ro', 'ms', 'vl', 'vr', 'ol', 'or', 'mv', 'u', 'du', 'hr',
    'ys', 'zs', 'lrn', 'q', 'th', 'gy', 'gb', 'ge', 'fz',
)


def parse_gains(text):
    """Return the command 2 for gains given as P,I,D,L, None for keep; ValueError if wrong."""
    if text == 'keep':
        return None
    values = [float(part) for part in text.split(',')]
    if len(values) != 4 or any(value < 0.0 for value in values):
        raise ValueError('gains are four numbers of zero or more: P,I,D,L')
    return {'T': 2, 'P': values[0], 'I': values[1], 'D': values[2], 'L': values[3]}


def check_readings(tape_mm, remainder_mm, leg_mm):
    """Return None when the two readings of the tape can be true, else what is wrong."""
    if not 0.5 * leg_mm <= tape_mm <= 1.5 * leg_mm:
        return 'the travel read is not between half and one and a half times the leg'
    if abs(remainder_mm) > 0.2 * leg_mm:
        return 'the distance from the start line is more than a fifth of the leg'
    return None


def new_scales(k_forward, k_backward, tape_mm, remainder_mm, out_mm, back_mm):
    """
    Return the new forward and backward travel per count, in parts per ten thousand.

    k_forward and k_backward are the values the base used (parts per ten
    thousand), out_mm and back_mm the travels it summed for the two legs.
    None in place of a value that falls outside the limits of command 162.
    """
    forward = round(k_forward * tape_mm / out_mm)
    backward = round(k_backward * (tape_mm - remainder_mm) / back_mm)
    return (
        forward if SCALE_MIN <= forward <= SCALE_MAX else None,
        backward if SCALE_MIN <= backward <= SCALE_MAX else None,
    )


def scale_uncertainty(reading_mm, leg_mm):
    """Return the 1-sigma uncertainty of the two scales as shares, for a reading error."""
    forward = math.hypot(reading_mm, COUNT_MM) / leg_mm
    backward = math.hypot(math.hypot(reading_mm, reading_mm), COUNT_MM) / leg_mm
    return forward, backward


def fit_map(points):
    """
    Return offset and slope of the line of the output against the speed, or None.

    points: (speed in m/s, mean output, mean supply in mV) of one side in one
    direction. The output is brought to the supply of the map (11320 mV).
    Least squares; None with fewer than three points or outside the limits
    of command 156.
    """
    if len(points) < 3:
        return None
    speeds = [speed for speed, _, _ in points]
    outputs = [output * supply / MAP_REFERENCE_MV for _, output, supply in points]
    mean_speed = sum(speeds) / len(speeds)
    mean_output = sum(outputs) / len(outputs)
    spread = sum((speed - mean_speed) ** 2 for speed in speeds)
    if spread == 0.0:
        return None
    slope = sum((s - mean_speed) * (o - mean_output) for s, o in zip(speeds, outputs)) / spread
    offset = mean_output - slope * mean_speed
    if not (0.0 <= offset <= MAP_OFFSET_MAX and 0.0 < slope <= MAP_SLOPE_MAX):
        return None
    return round(offset, 1), round(slope, 1)


def zero_error_dps(forward, backward, speed):
    """
    Return half the difference of two corrections and the zero error that would give it.

    forward and backward are the corrections of the two legs in parts per ten
    thousand. A constant error b of the zero of the gyro moves the forward
    value by -b / (speed x 1.6 per metre) and the backward one by the
    opposite (BJ-FST-001, chapter 19): half the difference is what such an
    error would leave, and b, in degrees per second, the error that would
    give all of it. A true difference between the directions gives it too.
    """
    half = 0.5 * (forward - backward)
    return half, math.degrees(-half * 1e-4 * speed * HOLD_ANSWER)


def trial_target(speed: float, configured: int) -> int | None:
    """Return the trial threshold only for speeds at or above 0.15 m/s."""
    return configured if speed >= 0.15 else None


def decide(legs, target):
    """Return 'next' when the cycle needs no repeat, else 'repeat'; legs are two lines 1021."""
    if len(legs) != 2:
        return 'repeat'
    if target is None:
        return 'next'
    if all(leg['lrn'] in (0, 3) for leg in legs):
        return 'next'  # no hold at this speed, or a dry run: a repeat would teach nothing
    if all(leg['lrn'] == 1 and leg['q'] <= target for leg in legs):
        return 'next'
    return 'repeat'


def matching_legs(legs: list[dict], terrain: int, point: int) -> bool:
    """Check that the two records match the ordered legs of the current cycle."""
    return len(legs) == 2 and all(
        leg.get('ter') == terrain and leg.get('i') == point and leg.get('d') == direction
        for direction, leg in enumerate(legs)
    )


BALANCE_RESULTS = {
    0: 'nothing found', 1: 'stored', 2: 'beyond its limit', 3: 'dry run', 4: 'slip',
    5: 'far twice: the stored one replaced', 7: 'leg too slow to count',
    8: 'far: held back'}


def balance_text(line: dict) -> str:
    """Return what line 1025 says of the side balance, of WV 0.96 BJ 0.9.7 or of those before."""
    if 'rf' not in line:
        # One balance for both directions, WV 0.96 BJ 0.9.4 to 0.9.6.
        return (
            '  side balance: result %d, found %.3f %% (uncertainty %.2f %%, zero of '
            'the gyro %.3f deg/s off in motion); stored %.3f %% (uncertainty %s, '
            'cycles %d), used by the fused heading: %s'
            % (line.get('res', 0), line.get('eps', 0) / 1000.0,
               line.get('sg', 0) / 100.0, line.get('gb', 0) / 1000.0,
               line.get('bal', 0) / 1000.0,
               'none' if line.get('bq') == 255 else '%.2f %%' % (line.get('bq', 0) / 100.0),
               line.get('bn', 0), 'yes' if line.get('use') else 'no'))
    parts = []
    for name, way, bit in (('forward', 'f', 1), ('backward', 'b', 2)):
        result = line.get('r' + way, 0)
        stored = 'none'
        if line.get('u' + way) != 255:
            stored = '%.3f %% (uncertainty %.2f %%, %d legs)' % (
                line.get('k' + way, 0) / 1000.0, line.get('u' + way, 0) / 100.0,
                line.get('n' + way, 0))
        parts.append(
            '%s: leg %.3f %% (%d, %s); stored %s, used: %s'
            % (name, line.get('e' + way, 0) / 1000.0, result,
               BALANCE_RESULTS.get(result, 'not known'), stored,
               'yes' if line.get('use', 0) & bit else 'no'))
    return '  side balance ' + '\n  side balance '.join(parts)


def score_outcome(legs: list[dict], target: int | None) -> str:
    """Describe the result without treating a dry run or absent score as passed."""
    if target is None:
        return 'characterization'
    if any(leg['lrn'] != 1 for leg in legs):
        return 'unavailable'
    return 'met' if decide(legs, target) == 'next' else 'missed'


def cycle_wait_seconds(leg_mm: int, speed: float) -> float:
    """Allow both maximum legs, all three full rest phases and delivery margin."""
    leg_limit = 2.0 * leg_mm / 1000.0 / speed + 3.0
    return 2 * leg_limit + 3 * (10.0 + 16.0) + 6.0


def self_test():
    """Check the sums of this file against values computed by hand; return the count."""
    done = 0

    def check(condition, what):
        nonlocal done
        if not condition:
            raise SystemExit('SELF-TEST FAILED: ' + what)
        done += 1

    # A rover whose true travel per count is 0.9800 forward and 0.9700 backward, run by a
    # base that uses 0.9765 both ways, on legs it believes to be 1002 mm.
    believed = 1002.0
    tape = believed * 0.9800 / 0.9765
    back = believed * 0.9700 / 0.9765
    check(cycle_wait_seconds(1000, 0.5) == 98.0, 'allows rest loss in PREPARE and both roll-outs')
    check(cycle_wait_seconds(3000, 0.05) == 330.0, 'allows two 3 m legs at 0.05 m/s')
    check(new_scales(9765, 9765, tape, tape - back, believed, believed) == (9800, 9700),
          'known scales given back')
    check(new_scales(9765, 9765, 1002.0, 0.0, 1002.0, 1002.0) == (9765, 9765), 'no change')
    check(new_scales(9800, 9700, 1000.0, 0.0, 1000.0, 1000.0) == (9800, 9700), 'second cycle')
    check(new_scales(9765, 9765, 900.0, 0.0, 1000.0, 1000.0) == (None, None), 'below the limit')
    check(new_scales(9765, 9765, 1000.0, -100.0, 1000.0, 1000.0) == (9765, None), 'one limit')
    check(check_readings(1003.0, 4.0, 1000.0) is None, 'readings that can be')
    check(check_readings(400.0, 0.0, 1000.0) is not None, 'a travel too short')
    check(check_readings(1600.0, 0.0, 1000.0) is not None, 'a travel too long')
    check(check_readings(1000.0, 250.0, 1000.0) is not None, 'a remainder too large')
    forward, backward = scale_uncertainty(1.0, 1000.0)
    check(abs(forward - 0.00107) < 0.00001, 'uncertainty forward, 1 mm')
    check(abs(backward - 0.00146) < 0.00001, 'uncertainty backward, 1 mm')
    forward, backward = scale_uncertainty(3.0, 1000.0)
    check(abs(forward - 0.00302) < 0.00001 and abs(backward - 0.00426) < 0.00001, '3 mm')
    # A map of 11.5 + 205.8 x speed, seen at a supply of 12.0 V: the outputs are smaller by
    # 11320 / 12000, and the fit gives the line of the map back.
    seen = [(v, (11.5 + 205.8 * v) * 11320.0 / 12000.0, 12000.0) for v in SPEEDS]
    check(fit_map(seen) == (11.5, 205.8), 'line of the map given back')
    check(fit_map(seen[:2]) is None, 'two points are not a map')
    check(fit_map([(0.1, 30.0, 11320.0)] * 3) is None, 'one speed is not a map')
    check(fit_map([(v, 70.0 + 10.0 * v, 11320.0) for v in SPEEDS]) is None, 'offset too high')
    check(fit_map([(v, 5.0 + 700.0 * v, 11320.0) for v in SPEEDS]) is None, 'slope too high')
    good = {'lrn': 1, 'q': 18}
    check(decide([good, good], 20) == 'next', 'both legs within the target')
    check(decide([good, {'lrn': 1, 'q': 21}], 20) == 'repeat', 'one leg above the target')
    check(decide([good, {'lrn': 1, 'q': 250}], None) == 'next',
          'a complete characterization pair has no score verdict')
    pair = [{'ter': 2, 'i': 3, 'd': side} for side in range(2)]
    check(matching_legs(pair, 2, 3), 'forward/backward pair for this cycle')
    check(not matching_legs(pair[::-1], 2, 3), 'wrong order is not a cycle pair')
    check(not matching_legs(pair, 1, 3), 'wrong terrain cannot be learned')
    check(not matching_legs(pair, 2, 4), 'wrong speed cannot be learned')
    check(score_outcome([good, good], 20) == 'met', 'target met')
    check(score_outcome([good, {'lrn': 1, 'q': 251}], 20) == 'missed', 'target missed')
    check(score_outcome([good, good], None) == 'characterization', 'no lower-speed verdict')
    check(decide([good], None) == 'repeat', 'a characterization pair must be complete')
    check(trial_target(0.10, 20) is None, 'no target below 0.15 m/s')
    check(trial_target(0.15, 20) == 20, 'target begins at 0.15 m/s')
    check(decide([good, {'lrn': 2, 'q': 255}], 20) == 'repeat', 'a leg that taught nothing')
    check(decide([{'lrn': 0, 'q': 255}] * 2, 20) == 'next', 'no hold: no repeat')
    check(decide([good], 20) == 'repeat', 'a cycle with one leg only')
    check(abs(COUNT_MM - 0.3808) < 0.0001, 'travel of one count')
    half, error = zero_error_dps(300, 200, 0.10)
    check(half == 50.0 and abs(error + 0.0458) < 0.0001, 'zero error behind a difference')
    half, error = zero_error_dps(240, 240, 0.30)
    check(half == 0.0 and error == 0.0, 'no difference, no zero error')
    check(decide([{'lrn': 3, 'q': 255}] * 2, 20) == 'next', 'a dry run is not repeated')
    check('ro' in LEG_FIELDS and len(LEG_FIELDS) == 25, 'fields of the record of a leg')
    check(decide([good, {'lrn': 1, 'q': 20}], 20) == 'next', 'the target itself is within it')
    check(decide([{'lrn': 0, 'q': 255}, {'lrn': 2, 'q': 255}], 20) == 'repeat',
          'one leg with no hold does not end the repeats')
    check(check_readings(1000.0, -250.0, 1000.0) is not None, 'a remainder too large, beyond')
    check(check_readings(1000.0, -150.0, 1000.0) is None, 'a remainder beyond the line')
    check(parse_gains('20,500,0,255') == {'T': 2, 'P': 20.0, 'I': 500.0, 'D': 0.0, 'L': 255.0},
          'gains as a command')
    check(parse_gains('keep') is None, 'gains kept')
    for wrong in ('20,500', '20,-1,0,255', 'a,b,c,d'):
        try:
            parse_gains(wrong)
        except ValueError:
            continue
        check(False, 'gains that are wrong are refused')
    check(True, 'gains that are wrong are refused')
    # Line 1025 of WV 0.96 BJ 0.9.7: a result and a value for each leg, two stored balances.
    new = balance_text({'T': 1025, 'ter': 0, 'i': 4, 'rf': 1, 'ef': -1667, 'rb': 8, 'eb': -4500,
                        'kf': -1652, 'uf': 30, 'nf': 4, 'kb': -2290, 'ub': 43, 'nb': 2, 'use': 1})
    check('forward: leg -1.667 % (1, stored); stored -1.652 % (uncertainty 0.30 %, 4 legs), '
          'used: yes' in new, 'line 1025 with two balances, forward')
    check('backward: leg -4.500 % (8, far: held back); stored -2.290 % (uncertainty 0.43 %, '
          '2 legs), used: no' in new, 'line 1025 with two balances, backward')
    check('stored none' in balance_text({'rf': 0, 'rb': 0, 'uf': 255, 'ub': 255}),
          'line 1025 with no balance stored')
    # The line of the versions before, with one balance.
    old = balance_text({'T': 1025, 'res': 7, 'eps': -895, 'sg': 91, 'gb': 24, 'bal': -1560,
                        'bq': 9, 'bn': 4, 'use': 1})
    check('result 7, found -0.895 %' in old and 'stored -1.560 % (uncertainty 0.09 %, cycles 4)'
          in old, 'line 1025 of the versions with one balance')
    return done


def main():
    if '--self-test' in sys.argv[1:]:
        print('out_and_back.py self-test: %d checks, 0 failed' % self_test())
        return
    arguments = [a for a in sys.argv[1:] if not a.startswith('--')]
    options = dict(a[2:].split('=', 1) for a in sys.argv[1:] if a.startswith('--') and '=' in a)
    if len(arguments) != 2 or 'terrain' not in options:
        raise SystemExit(__doc__)
    terrain = int(options['terrain'])
    points = [int(p) for p in options.get('points', '1,2,3,4,5').split(',')]
    leg_mm = int(options.get('mm', '1000'))
    target = int(options.get('target', '20'))
    most = int(options.get('cycles', '8'))
    dry = '--dry' in sys.argv[1:]
    trace = '--trace' in sys.argv[1:]
    one_way = '--one-way' in sys.argv[1:]
    try:
        gains = parse_gains(options.get('gains', '20,2000,0,255'))
    except ValueError as error:
        raise SystemExit('%s\n%s' % (error, __doc__))
    tape = '--no-tape' not in sys.argv[1:] and not dry
    with_map = '--no-map' not in sys.argv[1:] and not dry
    if (
        not 0 <= terrain <= 4 or any(not 0 <= p <= 5 for p in points)
        or not LEG_MIN_MM <= leg_mm <= LEG_MAX_MM
    ):
        raise SystemExit(__doc__)

    import serial  # here, so that the self-test needs no serial port library

    port = serial.Serial()
    port.port = arguments[0]
    port.baudrate = BAUD
    port.timeout = 0.02
    port.dtr = False
    port.rts = False
    port.open()
    start = time.monotonic()
    last = {}
    legs = []
    with port, open(arguments[1] + '.log', 'w') as log:
        log.write(
            '# out_and_back.py, port %s, terrain %d, points %s, leg %d mm, target %d, '
            'most cycles %d, tape %s, map %s, dry %s, gains %s\n'
            % (arguments[0], terrain, points, leg_mm, target, most, tape, with_map, dry,
               gains if gains else 'kept')
        )

        def send(command):
            text = json.dumps(command, separators=(',', ':'))
            port.write((text + '\n').encode('ascii'))
            port.flush()
            log.write('%9.3f TX %s\n' % (time.monotonic() - start, text))

        def listen(duration, keepalive=False, until=None):
            """Read lines for a time; with until, stop when that function says so."""
            end = time.monotonic() + duration
            alive = 0.0
            while time.monotonic() < end:
                now = time.monotonic()
                if keepalive and now - alive >= KEEPALIVE_SECONDS:
                    send({'T': 164})
                    if trace:
                        send({'T': 161})
                    alive = now
                raw = port.readline()
                if not raw:
                    continue
                text = raw.decode('utf-8', errors='replace').rstrip('\r\n')
                log.write('%9.3f RX %s\n' % (time.monotonic() - start, text))
                if not text.startswith('{'):
                    continue
                try:
                    line = json.loads(text)
                except ValueError:
                    continue
                last[line.get('T')] = line
                if line.get('T') == 1021:
                    legs.append(line)
                if line.get('T') == 1025:
                    # What the cycle found of the side balance (BJ-FRS-SPD-030).
                    print(balance_text(line))
                if until is not None and until(line):
                    return True
            return False

        def ask(command, answer):
            """Send a command and wait for its answer line; stop the tool when it is refused."""
            last.pop(answer, None)
            send(command)
            # The answer is the line that names this command: a line 1020 that answers a
            # keepalive sent before is not the answer to a start.
            wanted = command.get('T')
            listen(1.0, until=lambda line: line.get('T') == answer
                   and line.get('cmd', wanted) == wanted)
            line = last.get(answer)
            if line is not None and line.get('cmd', wanted) != wanted:
                line = None
            if line is None or line.get('ok') != 1:
                raise SystemExit('command %s refused or not answered: %s' % (command, line))
            return line

        def stop():
            send({'T': 163, 'cmd': 0})
            send({'T': 0})

        try:
            seen = 0
            while seen < BEFORE_LINES:
                if time.monotonic() - start > BEFORE_SECONDS_MAX:
                    raise SystemExit('no feedback lines from the base: nothing sent')
                seen += port.readline().startswith(b'{"T":1001')
            if '--legacy' not in sys.argv[1:]:
                authorize_bench_motion(ask)
            listen(SETTLE_SECONDS)
            send({'T': 152})
            if trace:
                send({'T': 150, 'cmd': 1})  # line 1010 after each line 1001
            if gains:
                send(gains)  # command 2 has no answer; it is in the log
                listen(0.2)
            ask({'T': 165, 'ter': terrain}, 1022)
            ask({'T': 151, 'cmd': 3}, 1013)
            if '--forget' in sys.argv[1:]:
                ask({'T': 160, 'cmd': 2}, 1019)
            if options.get('balances') == 'off':
                ask({'T': 160, 'cmd': 8}, 1019)
            elif 'balances' in options:
                forward, backward = (int(part) for part in options['balances'].split(','))
                ask({'T': 160, 'cmd': 7, 'bf': forward, 'bb': backward}, 1019)
            if '--write' in sys.argv[1:]:
                ask({'T': 160, 'cmd': 9}, 1019)
            if options.get('fused') in ('0', '1'):
                ask({'T': 160, 'cmd': 6 if options['fused'] == '1' else 5}, 1019)
            ask({'T': 161}, 1019)
            scales = ask({'T': 159}, 1018)
            if tape and scales.get('c') != 1.0:
                raise SystemExit(
                    'the coefficient of the terrain is %s, not 1.00: the readings of the tape '
                    'cannot be used; send command 158 with 1.0, or give --no-tape'
                    % scales.get('c'))
            for direction in (0, 1):
                ask({'T': 157, 'd': direction}, 1017)
            if 'straight' in options:
                want_mm = float(options['straight'])
                speed = math.copysign(SPEEDS[points[0]], want_mm)
                table = scales['kb' if want_mm < 0 else 'kf']
                per_count_mm = COUNT_MM * table[points[0]] / 1e4
                last.pop(1010, None)
                listen(0.3)
                begin = last.get(1010)
                if begin is None:
                    raise SystemExit('no line 1010: give --trace with --straight')

                def travelled():
                    now_line = last.get(1010, begin)
                    return 0.5 * per_count_mm * (
                        abs(now_line['cl'] - begin['cl']) + abs(now_line['cr'] - begin['cr']))

                limit = time.monotonic() + 1.5 * abs(want_mm) / 1000.0 / abs(speed) + 5.0
                while travelled() < abs(want_mm) and time.monotonic() < limit:
                    send({'T': 1, 'L': speed, 'R': speed})
                    if trace:
                        send({'T': 161})
                    listen(KEEPALIVE_SECONDS)
                send({'T': 1, 'L': 0.0, 'R': 0.0})
                log.write('# straight: set-points to zero at %.0f mm by the counts\n'
                          % travelled())
                listen(3.0)
                end = ask({'T': 161}, 1019)
                print('straight: %.0f mm asked at %.2f m/s, %.0f mm by the counts; hold: '
                      'heading %.2f deg, bias %.3f deg/s, encoders %d (1 used, 2 dropped), '
                      'slips %d' % (want_mm, speed, travelled(), end.get('th', 0.0),
                                    end.get('gb', 0) / 1000.0, end.get('fz', 0),
                                    end.get('ge', 0)))
                raise SystemExit(0)
            used = {}
            for point in points:
                point_target = trial_target(SPEEDS[point], target)
                if point_target is None:
                    print('point %d: characterization only' % point)
                for cycle in range(1, most + 1):
                    first = len(legs)
                    start_command = {
                        'T': 163, 'cmd': 1, 'i': point, 'mm': leg_mm, 'dry': int(dry)}
                    try:
                        answer = ask(start_command, 1020)
                    except SystemExit:
                        # Result 15: the base was writing its flash in that pass (after a
                        # command 162 or 156 of this tool). Once more, a second later.
                        if last.get(1020, {}).get('res') != 15:
                            raise
                        listen(1.0)
                        answer = ask(start_command, 1020)
                    log.write('# point %d, cycle %d started: %s\n' % (point, cycle, answer))
                    limit = cycle_wait_seconds(leg_mm, SPEEDS[point])
                    if one_way:
                        listen(
                            limit, keepalive=True,
                            until=lambda line: line.get('T') == 1021 and line.get('d') == 0)
                        stop()
                        log.write('# one way: stopped at the record of the leg forward\n')
                        print('one way: ' + json.dumps(
                            legs[-1] if len(legs) > first else None, separators=(',', ':')))
                        raise SystemExit(0)
                    ended = listen(
                        limit, keepalive=True,
                        until=lambda line: line.get('T') == 1020 and line.get('cmd') == 0)
                    end = last.get(1020, {})
                    if not ended or end.get('res') != 2:
                        raise SystemExit('cycle not completed: %s' % end)
                    cycle_legs = legs[first:]
                    if not matching_legs(cycle_legs, terrain, point):
                        raise SystemExit('wrong or incomplete leg records for the current cycle')
                    verdict = score_outcome(cycle_legs, point_target)
                    print('  score trial: ' + verdict)
                    log.write('# score trial: ' + verdict + '\n')
                    used[point] = cycle_legs
                    print('point %d (%.2f m/s), cycle %d:' % (point, SPEEDS[point], cycle))
                    for leg in cycle_legs:
                        print(
                            '  %s  travel %d mm (roll-out %d), correction %d (change %d), '
                            'uncertainty %s, lrn %d; heading %.2f deg, by the gyro alone %.2f, '
                            'bias %.3f deg/s, slips %d, encoders %d (1 used, 2 dropped)'
                            % ('back' if leg['d'] else 'out ', leg['mm'], leg['ro'], leg['u'],
                               leg['du'], leg['q'], leg['lrn'], leg.get('th', 0) / 100.0,
                               leg.get('gy', 0) / 100.0, leg.get('gb', 0) / 1000.0,
                               leg.get('ge', 0), leg.get('fz', 0))
                        )
                    if len(cycle_legs) == 2 and all(leg['lrn'] in (1, 3) for leg in cycle_legs):
                        half, error = zero_error_dps(
                            cycle_legs[0]['u'], cycle_legs[1]['u'], SPEEDS[point])
                        print(
                            '  half the difference forward less backward: %.0f; a constant '
                            'zero error of %.3f deg/s would give all of it' % (half, error))
                    if cycle == 1 and tape and len(cycle_legs) == 2:
                        read_mm = float(input('  L, start line to the far stop, mm: '))
                        left_mm = float(
                            input('  r, from the start line now (+ short of it), mm: '))
                        port.reset_input_buffer()  # the lines that came while waiting
                        wrong = check_readings(read_mm, left_mm, leg_mm)
                        if wrong:
                            raise SystemExit('readings refused: ' + wrong)
                        forward, backward = new_scales(
                            scales['kf'][point], scales['kb'][point], read_mm, left_mm,
                            cycle_legs[0]['mm'], cycle_legs[1]['mm'])
                        if forward is None or backward is None:
                            raise SystemExit('a scale outside 9000 to 10500: nothing sent')
                        ask({'T': 162, 'd': 0, 'i': point, 'k': forward}, 1018)
                        scales = ask({'T': 162, 'd': 1, 'i': point, 'k': backward}, 1018)
                        sure = scale_uncertainty(1.0, leg_mm)
                        print(
                            '  travel per count: forward %d, backward %d (with a reading within '
                            '1 mm: %.2f and %.2f percent)'
                            % (forward, backward, 100.0 * sure[0], 100.0 * sure[1])
                        )
                    if decide(cycle_legs, point_target) == 'next':
                        break
            if with_map and len(used) >= 3:
                for direction in (0, 1):
                    lines = []
                    for speed_key, output_key in (('vl', 'ol'), ('vr', 'or')):
                        lines.append(fit_map([
                            (leg[speed_key] / 1000.0, leg[output_key], leg['mv'])
                            for cycle_legs in used.values() for leg in cycle_legs
                            if leg['d'] == direction and leg[speed_key] > 0
                        ]))
                    if None in lines:
                        print('map of direction %d not sent: the fit is outside the limits' %
                              direction)
                        continue
                    ask({'T': 156, 'd': direction, 'al': lines[0][0], 'bl': lines[0][1],
                         'ar': lines[1][0], 'br': lines[1][1]}, 1017)
            listen(3.0)
            for command, answer in (({'T': 166}, 1022), ({'T': 161}, 1019), ({'T': 159}, 1018),
                                    ({'T': 157, 'd': 0}, 1017), ({'T': 157, 'd': 1}, 1017)):
                print(json.dumps(ask(command, answer), separators=(',', ':')))
        finally:
            stop()
            # Input 0 is taken only at rest: wait for the rover to roll out, ask, and say so
            # when the base still refuses.
            back = None
            for _ in range(5):
                listen(1.0)
                last.pop(1013, None)
                send({'T': 151, 'cmd': 0})
                listen(0.5, until=lambda line: line.get('T') == 1013)
                back = last.get(1013)
                if back is not None and back.get('ok') == 1:
                    break
            if back is None or back.get('ok') != 1:
                print('INPUT 3 IS STILL IN USE: the base did not take input 0 (%s)' % back)
            # The legs are written also when the tool ends on an error or on Ctrl-C.
            with open(arguments[1] + '_legs.csv', 'w', newline='') as out:
                writer = csv.writer(out)
                writer.writerow(LEG_FIELDS)
                for leg in legs:
                    writer.writerow([leg.get(name) for name in LEG_FIELDS])


main()
