#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Numbers of one run on the floor from a record of pass_times.py (bench procedure FT-B20).

Usage: run_stats.py <record .log> <set-point m/s>
Printed: firmware and adaptation in use; seconds of motion; travel of the two sides from the
counts with the travel per count of line 1018 at the set-point; mean of the windowed speed away
from the first and the last second, and falls below half the set-point; mean applied output and
supply; change of heading from the rate gyro of line 1001 (bias from the rest before and after
the run, 16.4 counts per degree per second; positive to the right) and curvature of the path;
the lines 1019 of the heading hold before and after the run, when the record has them.
"""

import json
import math
import re
import sys

NOMINAL_M = 3.14159265359 * 0.0800 / 660
SPEEDS = [0.02, 0.05, 0.10, 0.15, 0.30, 0.50]
GYRO_PER_DPS = 16.4


def at_speed(table, speed):
    """Return the value of a table of six points at a speed, straight lines between."""
    if speed <= SPEEDS[0]:
        return table[0]
    for i in range(1, len(SPEEDS)):
        if speed <= SPEEDS[i]:
            share = (speed - SPEEDS[i - 1]) / (SPEEDS[i] - SPEEDS[i - 1])
            return table[i - 1] + share * (table[i] - table[i - 1])
    return table[-1]


def mean(values):
    """Return the mean of a list, or not-a-number when it is empty."""
    return sum(values) / len(values) if values else float('nan')


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    setpoint = float(sys.argv[2])
    imu = []
    ext = []
    version = {}
    adapt = {}
    holds = []
    for text in open(sys.argv[1]):
        found = re.match(r'\s*([\d.]+) RX (\{.*\})', text)
        if not found:
            continue
        try:
            line = json.loads(found.group(2))
        except ValueError:
            continue
        when = float(found.group(1))
        if line.get('T') == 1001:
            imu.append((when, line['gz']))
        elif line.get('T') == 1010:
            ext.append((when, line))
        elif line.get('T') == 1011:
            version = line
        elif line.get('T') == 1018:
            adapt = line
        elif line.get('T') == 1019:
            holds.append(line)
    moving = [i for i in range(1, len(ext)) if ext[i][1]['cl'] != ext[i - 1][1]['cl']
              or ext[i][1]['cr'] != ext[i - 1][1]['cr']]
    if not moving:
        raise SystemExit('no motion in the record')
    start = ext[moving[0]][0] - 0.1
    end = ext[moving[-1]][0] + 0.3
    travel = [k / 10000.0 for k in adapt.get('k', [10000] * 6)]
    metres = NOMINAL_M * at_speed(travel, setpoint)
    left = (ext[-1][1]['cl'] - ext[0][1]['cl']) * metres
    right = (ext[-1][1]['cr'] - ext[0][1]['cr']) * metres
    core = [line for when, line in ext if start + 1.1 <= when <= end - 1.3]
    falls = [sum(1 for i in range(1, len(core)) if core[i][key] < setpoint / 2
                 <= core[i - 1][key]) for key in ('wl', 'wr')]
    before = [gz for when, gz in imu if when < start - 0.3]
    after = [gz for when, gz in imu if when > end + 0.5]
    bias = mean([mean(before), mean(after)] if len(after) > 5 else [mean(before)])
    turn = 0.0
    last = None
    for when, gz in imu:
        if start <= when <= end:
            if last is not None:
                turn += (gz - bias) * (when - last)
            last = when
    heading = -math.radians(turn / GYRO_PER_DPS)
    distance = (left + right) / 2
    print('firmware %s; terrain %s; travel per count over nominal at %s m/s: %.4f'
          % (version.get('fw'), adapt.get('c'), setpoint, at_speed(travel, setpoint)))
    print('motion %.1f s; travel by the counts: left %.3f m, right %.3f m, mean %.3f m'
          % (end - start, left, right, distance))
    print('windowed speed, mean: left %.4f, right %.4f m/s; falls below half: %d, %d'
          % (mean([c['wl'] for c in core]), mean([c['wr'] for c in core]), falls[0], falls[1]))
    print('applied output, mean: left %.1f, right %.1f; supply %.2f V'
          % (mean([c['ol'] for c in core]), mean([c['or'] for c in core]),
             mean([c['mv'] for c in core]) / 1000.0))
    print('gyro: bias before %.2f, after %.2f; heading change %.2f degrees to the right; '
          'curvature %.4f per metre; side shift expected at the end %.0f mm to the right'
          % (mean(before), mean(after), math.degrees(heading), heading / distance,
             heading * distance / 2 * 1000.0))
    for hold in holds:
        print('heading hold: state %s, hold %s, zero valid %s, zero %s, heading %s degrees, '
              'correction %s, table %s, saved %s'
              % (hold.get('st'), hold.get('hold'), hold.get('zv'), hold.get('zero'),
                 hold.get('th'), hold.get('u'), hold.get('tr'), hold.get('saved')))


main()
