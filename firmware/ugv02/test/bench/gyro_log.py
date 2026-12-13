#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Read the gyro about the vertical from a log of feedback lines 1001 of the base.

Bench procedure FT-B21 of BJ-FTP-001 (BJ-FRS-SPD-017). This tool opens no
port and moves nothing: it reads a log written by a tool of this folder
(pass_times.py, record_answers.py), where each line is
"<seconds> RX <text received>".

Usage: gyro_log.py <log> [--rest=<from>,<to> --turn=<from>,<to>]
       gyro_log.py --self-test

With the log alone it prints, for the whole log taken as a rest: the lines
1001 per second, the new values of the IMU per second (a line that repeats
the six values of the line before it carries no new value: the motion
processor of the IMU gives a new value about 14 times per second), the mean
and the spread of the gyro in counts, the spread of the means of the blocks
of 5 s and the number of blocks with a spread above 4 counts.

With --rest and --turn (times of the log, seconds) it gives the sum of
FT-B21: the zero is the mean of the gyro in the rest; the angle turned is
the sum, over the lines of the turn, of the reading less the zero, times the
time to the line before, divided by 16.4 counts per degree per second. For a
turn by hand of 90 degrees the scale found is that angle over 90.

--self-test checks the sums of this file on made-up lines.
"""

import json
import math
import statistics
import sys

COUNTS_PER_DEGREE_PER_SECOND = 16.4
BLOCK_SECONDS = 5.0
BLOCK_SPREAD_LIMIT = 4.0
IMU_FIELDS = ('ax', 'ay', 'az', 'gx', 'gy', 'gz')


def parse(lines):
    """Return the list of (seconds, line 1001 as a dictionary) of the lines given."""
    rows = []
    for line in lines:
        parts = line.split(' RX ', 1)
        if len(parts) != 2 or not parts[1].startswith('{"T":1001'):
            continue
        try:
            rows.append((float(parts[0]), json.loads(parts[1])))
        except ValueError:
            continue
    return [row for row in rows if 'gz' in row[1]]


def new_values(rows):
    """Return the rows that do not repeat the six values of the row before them."""
    fresh = rows[:1]
    for before, row in zip(rows, rows[1:]):
        if any(before[1].get(k) != row[1].get(k) for k in IMU_FIELDS):
            fresh.append(row)
    return fresh


def rest_summary(rows):
    """Return the numbers of a rest: rates, mean, spread, blocks of 5 s."""
    seconds = rows[-1][0] - rows[0][0]
    readings = [row[1]['gz'] for row in rows]
    blocks = []
    block = []
    start = rows[0][0]
    for at, row in rows:
        if at - start >= BLOCK_SECONDS:
            blocks.append(block)
            block = []
            start = at
        block.append(row['gz'])
    means = [statistics.mean(b) for b in blocks]
    spreads = [statistics.pstdev(b) for b in blocks]
    return {
        'lines': len(rows),
        'seconds': seconds,
        'lines_per_second': (len(rows) - 1) / seconds,
        'new_per_second': (len(new_values(rows)) - 1) / seconds,
        'mean': statistics.mean(readings),
        'spread': statistics.pstdev(readings),
        'blocks': len(blocks),
        'spread_of_block_means': statistics.pstdev(means) if len(means) > 1 else math.nan,
        'blocks_not_steady': sum(1 for s in spreads if s > BLOCK_SPREAD_LIMIT),
    }


def between(rows, first, last):
    """Return the rows with a time from first to last, both included."""
    return [row for row in rows if first <= row[0] <= last]


def turn_degrees(rows, rest, turn):
    """Return (zero in counts, angle in degrees) of a turn after a rest (FT-B21)."""
    resting = between(rows, rest[0], rest[1])
    if len(resting) < 20:
        raise ValueError('fewer than 20 lines 1001 in the rest')
    zero = statistics.mean(row[1]['gz'] for row in resting)
    turning = [row for row in rows if turn[0] < row[0] <= turn[1]]
    if not turning:
        raise ValueError('no line 1001 in the turn')
    before = [row for row in rows if row[0] <= turn[0]]
    last = before[-1][0] if before else turning[0][0]
    total = 0.0
    for at, row in turning:
        total += (row['gz'] - zero) * (at - last)
        last = at
    return zero, total / COUNTS_PER_DEGREE_PER_SECOND


def interval(text):
    """Return the two times of an option value "<from>,<to>"."""
    first, last = (float(part) for part in text.split(','))
    if last <= first:
        raise ValueError('an interval ends before it begins: %s' % text)
    return first, last


def self_test():
    """Check the sums of this file on made-up lines; return the number of checks."""
    count = 0

    def check(condition, what):
        nonlocal count
        count += 1
        if not condition:
            raise SystemExit('gyro_log.py self-test FAILED: %s' % what)

    def line(at, gz, other=0):
        return '%9.3f RX {"T":1001,"ax":%d,"ay":0,"az":0,"gx":0,"gy":0,"gz":%d}' % (
            at, other, gz)

    # A rest of 20 s, a line every 50 ms, a new value every other line: 3 and 7 in turn.
    lines = [line(0.05 * i, 3 if (i // 2) % 2 == 0 else 7, other=i // 2) for i in range(401)]
    lines += ['    1.000 RX {"T":1010,"n":1}', 'not a line', '    2.000 RX {"T":1001,']
    rows = parse(lines)
    check(len(rows) == 401, 'only whole lines 1001 are taken')
    numbers = rest_summary(rows)
    check(abs(numbers['lines_per_second'] - 20.0) < 1e-6, 'lines per second')
    check(abs(numbers['new_per_second'] - 10.0) < 1e-6, 'new values per second')
    check(abs(numbers['mean'] - 5.0) < 0.01, 'mean')
    check(abs(numbers['spread'] - 2.0) < 0.01, 'spread')
    check(numbers['blocks'] == 4 and numbers['blocks_not_steady'] == 0, 'blocks of 5 s')
    check(numbers['spread_of_block_means'] < 0.05, 'spread of the means of the blocks')
    # One block handled: readings 40 counts to one side and the other.
    handled = [line(0.05 * i, 45 if i % 2 == 0 else -35, other=i) for i in range(401)]
    check(rest_summary(parse(handled))['blocks_not_steady'] == 4, 'blocks that are not steady')
    # A rest of 5 s at a zero of 5 counts, then a turn of 90 degrees in 3 s at 30 degrees
    # per second (492 counts above the zero), then a rest.
    turn = [line(0.05 * i, 5, other=i) for i in range(101)]
    turn += [line(5.0 + 0.05 * i, 5 + 492, other=200 + i) for i in range(1, 61)]
    turn += [line(8.0 + 0.05 * i, 5, other=400 + i) for i in range(1, 41)]
    zero, degrees = turn_degrees(parse(turn), (0.0, 5.0), (5.0, 9.0))
    check(abs(zero - 5.0) < 1e-9, 'the zero is the mean of the rest')
    check(abs(degrees - 90.0) < 1e-6, 'the angle of the turn')
    zero, degrees = turn_degrees(parse(turn), (0.0, 5.0), (5.0, 6.5))
    check(abs(degrees - 45.0) < 1e-6, 'half the turn')
    back = [text.replace('"gz":497', '"gz":-487') for text in turn]
    check(abs(turn_degrees(parse(back), (0.0, 5.0), (5.0, 9.0))[1] + 90.0) < 1e-6, 'the other way')
    for bad in ((0.0, 0.5), (20.0, 30.0)):
        try:
            turn_degrees(parse(turn), bad, (5.0, 9.0))
            check(False, 'a rest with too few lines is refused')
        except ValueError:
            check(True, 'refused')
    try:
        interval('5,5')
        check(False, 'an empty interval is refused')
    except ValueError:
        check(interval('1.5,2') == (1.5, 2.0), 'interval')
    return count


def main():
    """Run the tool."""
    arguments = sys.argv[1:]
    if '--self-test' in arguments:
        print('gyro_log.py self-test: %d checks, 0 failed' % self_test())
        return 0
    names = [a for a in arguments if not a.startswith('--')]
    options = dict(a[2:].split('=', 1) for a in arguments if a.startswith('--') and '=' in a)
    if len(names) != 1 or (('rest' in options) != ('turn' in options)):
        print(__doc__)
        return 2
    with open(names[0], errors='replace') as log:
        rows = parse(log)
    if len(rows) < 2:
        print('no lines 1001 with the gyro in %s' % names[0])
        return 1
    if 'rest' in options:
        zero, degrees = turn_degrees(rows, interval(options['rest']), interval(options['turn']))
        print('zero of the rest %.2f counts; angle of the turn %.2f degrees' % (zero, degrees))
        print('for a turn of 90 degrees: scale %.4f of 16.4 counts per degree per second'
              % (abs(degrees) / 90.0))
        return 0
    numbers = rest_summary(rows)
    print('lines 1001: %d in %.0f s, %.2f per second; new values of the IMU %.2f per second'
          % (numbers['lines'], numbers['seconds'], numbers['lines_per_second'],
             numbers['new_per_second']))
    print('gyro: mean %.2f counts, spread %.2f counts' % (numbers['mean'], numbers['spread']))
    print('blocks of 5 s: %d; spread of their means %.3f counts; not steady (above 4 counts): %d'
          % (numbers['blocks'], numbers['spread_of_block_means'], numbers['blocks_not_steady']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
