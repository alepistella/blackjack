#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Check the record of a start of the changed firmware for the faults seen at the first flash.

Bench procedure FT-B17 of BJ-FTP-001 (BJ-FAD-001, chapter 4.8). The record is
the one written by record_answers.py with --blackjack. Checks:

1. no error line of the I2C driver; from WV 0.96 BJ 0.4.3, which asks the display for its
   acknowledge and prints the line "BJ display ready": the display answered and no error
   line of the I2C driver comes after that line (those before it are refused tries);
2. no other error line, except at most four of the encoder library of
   upstream about pull resistors on GPIO 34 and 35, which the reference has;
3. "DMP enabled!" not later than 2.0 s after "Device connected!";
4. the answer to command 126 carries a quaternion of norm 1 within 0.001;
5. the answer to command 128 carries a quaternion of norm 1 within 0.001;
6. the answer to command 152 carries the name of the version and the commit given;
7. the line "Arm module disabled." is there;
8. the first line 1001 comes not later than 25 s after the restart.

Usage: check_start_log.py <record> <name of the version> <commit>
Exit status 0 when every check passes, 1 otherwise.
"""

import json
import math
import re
import sys

ERROR = re.compile(r'E \(\d+\) ([A-Za-z0-9_.]+): (.*)')
PULL = re.compile(r'gpio_pull(down|up)_en\(\d+\): GPIO number error')
READY = re.compile(r'BJ display ready: (\d+) tries, (\d+) ms, answered (\d)')
DMP_SECONDS = 2.0
FIRST_FEEDBACK_SECONDS = 25.0
NORM_TOLERANCE = 0.001
PULL_LINES_ALLOWED = 4


def read(path):
    """Return the lines of the record as (time, direction, text)."""
    rows = []
    for line in open(path, encoding='utf-8', errors='replace'):
        match = re.match(r'\s*([0-9.]+) (RX|TX) (.*)', line.rstrip('\n'))
        if match:
            rows.append((float(match.group(1)), match.group(2), match.group(3)))
    return rows


def answer(rows, command, number):
    """Return the first JSON line with T equal to number received after the command."""
    sent = False
    for _time, direction, text in rows:
        if direction == 'TX' and text.replace(' ', '') == command:
            sent = True
        elif sent and direction == 'RX' and text.startswith('{"T":%d,' % number):
            try:
                return json.loads(text)
            except ValueError:
                return None
        elif sent and direction == 'TX':
            return None
    return None


def norm_of(line, keys):
    """Return the norm of the quaternion of an answer, or None when a part is missing."""
    if line is None or any(key not in line for key in keys):
        return None
    return math.sqrt(sum(float(line[key]) ** 2 for key in keys))


def time_of(rows, text):
    """Return the time of the first received line that holds the text."""
    for time, direction, line in rows:
        if direction == 'RX' and text in line:
            return time
    return None


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    rows = read(sys.argv[1])
    name, commit = sys.argv[2], sys.argv[3]
    results = []

    errors = [(t, ERROR.search(x)) for t, d, x in rows if d == 'RX' and ERROR.search(x)]
    bus = [(t, m.group(0)) for t, m in errors if m.group(1).startswith('i2c')]
    pulls = [(t, m.group(0)) for t, m in errors if PULL.search(m.group(2))]
    other = [(t, m.group(0)) for t, m in errors if (t, m.group(0)) not in bus + pulls]
    ready_time = time_of(rows, 'BJ display ready:')
    ready = [READY.search(x) for t, d, x in rows if d == 'RX' and READY.search(x)]
    if ready:
        # From WV 0.96 BJ 0.4.3: a refused try prints error lines before the line of the
        # display; only those after it are a fault (DSP-016).
        late = [entry for entry in bus if entry[0] > ready_time]
        answered = ready[0].group(3) == '1'
        results.append((
            '1 display answered, no error line of the I2C driver after it',
            answered and not late,
            '%s tries, %s ms, answered %s; %d error lines before, %d after'
            % (
                ready[0].group(1),
                ready[0].group(2),
                ready[0].group(3),
                len(bus) - len(late),
                len(late),
            ),
        ))
    else:
        results.append(('1 no error line of the I2C driver', not bus, '%d found' % len(bus)))
    results.append((
        '2 no other error line, at most %d of the encoder library' % PULL_LINES_ALLOWED,
        not other and len(pulls) <= PULL_LINES_ALLOWED,
        '%d other, %d about pull resistors' % (len(other), len(pulls)),
    ))

    connected, enabled = time_of(rows, 'Device connected!'), time_of(rows, 'DMP enabled!')
    lasted = None if connected is None or enabled is None else enabled - connected
    results.append((
        '3 motion processor enabled within %.1f s' % DMP_SECONDS,
        lasted is not None and lasted <= DMP_SECONDS,
        'not found' if lasted is None else '%.3f s' % lasted,
    ))

    for number, command, reply, keys in (
        (4, '{"T":126}', 1002, ('q0', 'q1', 'q2', 'q3')),
        (5, '{"T":128}', 129, ('qc0', 'qc1', 'qc2', 'qc3')),
    ):
        norm = norm_of(answer(rows, command, reply), keys)
        results.append((
            '%d quaternion of the answer to %s of norm 1' % (number, command),
            norm is not None and abs(norm - 1.0) <= NORM_TOLERANCE,
            'no answer' if norm is None else 'norm %.6f' % norm,
        ))

    version = answer(rows, '{"T":152}', 1011)
    results.append((
        '6 version and commit',
        version is not None and version.get('fw') == name and version.get('git') == commit,
        'no answer' if version is None else '%s, %s' % (version.get('fw'), version.get('git')),
    ))
    results.append((
        '7 line "Arm module disabled."',
        time_of(rows, 'Arm module disabled.') is not None,
        '',
    ))
    first = time_of(rows, '{"T":1001,')
    results.append((
        '8 first line 1001 within %.0f s' % FIRST_FEEDBACK_SECONDS,
        first is not None and first <= FIRST_FEEDBACK_SECONDS,
        'not found' if first is None else '%.3f s' % first,
    ))

    failed = 0
    for text, passed, detail in results:
        failed += not passed
        print('%s  %s%s' % ('PASS' if passed else 'FAIL', text, ': ' + detail if detail else ''))
    for when, text in bus + other:
        print('      %9.3f %s' % (when, text))
    print('%d checks, %d failed' % (len(results), failed))
    return 1 if failed else 0


sys.exit(main())
