#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Record the events of the capture of the base with its diagnostics and write them as a table.

Bench procedure FT-B18 of BJ-FTP-001, for WV 0.96 BJ 0.4.0 or later.
WITH --x THIS TOOL MOVES THE WHEELS: rover on its stand, wheels off the
ground.

Usage: edge_trace.py <serial port> <prefix of the files to write> [--x=<m/s>]
           [--then=<m/s>] [--seconds=<n>] [--dump-ms=<n>] [--keepalive-test]

Opening the port restarts the board with this adapter, so the tool waits for
20 feedback lines 1001 (at most 60 s). Then it asks the version (152), turns
the extended feedback on (150), starts a recording (154 with 1) and keeps it
alive with command 155 every 0.5 s. With --x it sends {"T":13,"X":<x>,"Z":0}
every 0.25 s for the given seconds (3 when not given); without it nothing is
commanded and the wheels can be turned by hand for those seconds. With
--then a second speed is commanded for the same time right after the first
(a reversal when its sign is the other one). Then it
stops the wheels, stops the recording, waits 1.5 s, asks the diagnostic
counters (153), the events (154 with 3) and the counters again, so that the
longest pass before and after the dump is known, and leaves the diagnostics
(154 with 0). With --dump-ms the dump is asked with that time between two
lines (field ms; 0 is as fast as the port reports room, which holds the
loop, FW-OI-028); without it the base uses its own period. During the dump
the room that the port reports (field tx of the lines 1014) is collected. With --keepalive-test
it instead starts a new recording, sends
nothing for 2.5 s and asks the state with 155: the base must answer state
20, normal operation (DIA-008).

Files: <prefix>.log, every line received with its time; <prefix>_events.csv,
one row per event (columns in evidence/data/README). The summary is printed
and written at the end of the log.
"""

import csv
import json
import sys
import time

from emergency_rearm import authorize_bench_motion

import serial

BAUD = 115200
BEFORE_LINES = 20
BEFORE_SECONDS_MAX = 60.0
KEEPALIVE_SECONDS = 0.5
MOTION_SECONDS = 0.25
EVENT_DIGITS = 14


class Base:
    """Serial port of the base, with a log of everything sent and received."""

    def __init__(self, name, log):
        self.port = serial.Serial()
        self.port.port = name
        self.port.baudrate = BAUD
        self.port.timeout = 0.02
        self.port.dtr = False
        self.port.rts = False
        self.port.open()
        self.log = log
        self.start = time.monotonic()
        self.last = {}
        self.events = {}
        self.alive = 0.0

    def stamp(self):
        """Return the seconds since the port was opened."""
        return time.monotonic() - self.start

    def send(self, command):
        """Send one command, given as a dictionary."""
        text = json.dumps(command, separators=(',', ':'))
        self.port.write((text + '\n').encode('ascii'))
        self.port.flush()
        self.log.write('%9.3f TX %s\n' % (self.stamp(), text))

    def read(self):
        """Read one line; return it parsed, or None when none came or it is not JSON."""
        raw = self.port.readline()
        if not raw:
            return None
        text = raw.decode('utf-8', errors='replace').rstrip('\r\n')
        self.log.write('%9.3f RX %s\n' % (self.stamp(), text))
        if not text.startswith('{'):
            return None
        try:
            line = json.loads(text)
        except ValueError:
            return None
        kind = line.get('T')
        self.last[kind] = line
        if kind == 1015:
            data = line['d']
            for index in range(len(data) // EVENT_DIGITS):
                self.events[line['i'] + index] = data[
                    index * EVENT_DIGITS:(index + 1) * EVENT_DIGITS
                ]
        return line

    def listen(self, seconds, keepalive=True, motion=None, until=None):
        """Read for some seconds; keep the diagnostics alive and repeat a motion command."""
        end = time.monotonic() + seconds
        moved = 0.0
        while time.monotonic() < end:
            now = time.monotonic()
            if keepalive and now - self.alive >= KEEPALIVE_SECONDS:
                self.send({'T': 155})
                self.alive = now
            if motion is not None and now - moved >= MOTION_SECONDS:
                self.send(motion)
                moved = now
            line = self.read()
            if until is not None and line is not None and until(line):
                return True
        return False

    def ask(self, command, answer, seconds=1.0, keepalive=True):
        """Send a command and return the first line of the given kind that follows."""
        found = []

        def wanted(line):
            own = answer not in (1014, 1023) or line.get('cmd') == command['T']
            if line.get('T') == answer and own:
                found.append(line)
            return bool(found)

        self.send(command)
        if command['T'] in (154, 155):
            self.alive = time.monotonic()
        self.listen(seconds, keepalive=keepalive, until=wanted)
        return found[0] if found else None


def counts(line):
    """Return counts and captured counts of an extended line, or None."""
    if line is None:
        return None
    return {key: line[key] for key in ('cl', 'cr', 'nl', 'nr')}


def table(events, tick_hz):
    """Return the rows of the table of the events, in their order."""
    rows = []
    wraps = 0
    previous = None
    first = None
    for index in sorted(events):
        text = events[index]
        ticks = int(text[0:8], 16)
        flags = int(text[12:14], 16)
        if previous is not None and ticks < previous and previous - ticks > 0x80000000:
            wraps += 1
        previous = ticks
        whole = ticks + wraps * 0x100000000
        if first is None:
            first = whole
        accepted = (flags >> 4) & 1
        rows.append(
            {
                'i': index,
                'ticks': ticks,
                't_s': '%.7f' % ((whole - first) / tick_hz),
                'side': 'right' if flags & 1 else 'left',
                'edge': 'rising' if flags & 2 else 'falling',
                'level_a': (flags >> 2) & 1,
                'level_b': (flags >> 3) & 1,
                'accepted': accepted,
                'step': (1 if flags & 32 else -1) if accepted else 0,
                'count16': int(text[8:12], 16),
            }
        )
    return rows


def describe(rows, side):
    """Return a text with the numbers of one side."""
    own = [row for row in rows if row['side'] == side]
    if not own:
        return '%s: no event' % side
    times = [float(row['t_s']) for row in own]
    gaps = sorted(later - earlier for earlier, later in zip(times, times[1:]))
    accepted = sum(row['accepted'] for row in own)
    rising = sum(1 for row in own if row['edge'] == 'rising')
    up = sum(1 for row in own if row['step'] == 1)
    down = sum(1 for row in own if row['step'] == -1)
    text = '%s: %d events, %d accepted (%d up, %d down), %d rejected, %d reported rising' % (
        side,
        len(own),
        accepted,
        up,
        down,
        len(own) - accepted,
        rising,
    )
    if gaps:
        text += '; shortest time between two events %.1f us, median %.1f us' % (
            gaps[0] * 1e6,
            gaps[len(gaps) // 2] * 1e6,
        )
        text += '; closer than 100 us: %d' % sum(1 for gap in gaps if gap < 100e-6)
    return text


def main():
    arguments = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(arguments) != 2:
        raise SystemExit(__doc__)
    speed = None
    then = None
    dump_ms = None
    seconds = 3.0
    keepalive_test = '--keepalive-test' in sys.argv[1:]
    for option in sys.argv[1:]:
        if option.startswith('--x='):
            speed = float(option.split('=', 1)[1])
        if option.startswith('--then='):
            then = float(option.split('=', 1)[1])
        if option.startswith('--dump-ms='):
            dump_ms = int(option.split('=', 1)[1])
        if option.startswith('--seconds='):
            seconds = float(option.split('=', 1)[1])
    summary = []
    with open(arguments[1] + '.log', 'w') as log:
        log.write(
            '# edge_trace.py, port %s, x %s, then %s, seconds %s\n'
            % (arguments[0], speed, then, seconds)
        )
        base = Base(arguments[0], log)
        with base.port:
            seen = 0
            while seen < BEFORE_LINES:
                if base.stamp() > BEFORE_SECONDS_MAX:
                    raise SystemExit('no feedback lines from the base: nothing sent')
                line = base.read()
                seen += line is not None and line.get('T') == 1001
            version = base.ask({'T': 152}, 1011, keepalive=False)
            if version is None:
                raise SystemExit('no answer to command 152: not a Blackjack firmware')
            summary.append('firmware %s of %s' % (version['fw'], version['git']))
            if (speed or then or keepalive_test) and '--legacy' not in sys.argv[1:]:
                authorize_bench_motion(base.ask)
            base.send({'T': 150, 'cmd': 1})
            base.listen(0.5, keepalive=False)
            summary.append('supply %.2f V' % (base.last[1001]['v'] / 100.0))
            started = base.ask({'T': 154, 'cmd': 1}, 1014, keepalive=False)
            if started is None or started['ok'] != 1 or started['st'] != 30:
                raise SystemExit('recording not started: %s' % started)
            base.listen(0.2)
            before = counts(base.last.get(1010))
            motion = None if speed is None else {'T': 13, 'X': speed, 'Z': 0}
            base.listen(seconds, motion=motion)
            if then is not None:
                base.listen(seconds, motion={'T': 13, 'X': then, 'Z': 0})
            if motion is not None or then is not None:
                base.send({'T': 13, 'X': 0, 'Z': 0})
            stopped = base.ask({'T': 154, 'cmd': 2}, 1014)
            base.listen(1.5)
            after = counts(base.last.get(1010))
            state = base.ask({'T': 155}, 1014)
            summary.append(
                'recording: %d events stored, %d not stored; stop accepted: %s'
                % (state['n'], state['lost'], stopped is not None and stopped['ok'] == 1)
            )
            longest = base.ask({'T': 153}, 1012)
            dump = {'T': 154, 'cmd': 3}
            if dump_ms is not None:
                dump['ms'] = dump_ms
            rooms = []

            def dumped(line):
                if line.get('T') == 1014 and line.get('st') == 50 and 'tx' in line:
                    rooms.append(line['tx'])
                return line.get('T') == 1014 and line.get('cmd') == 3

            began = time.monotonic()
            base.send(dump)
            done = base.listen(40.0, until=dumped)
            took = time.monotonic() - began
            end = base.last.get(1014, {})
            summary.append(
                'dump complete: %s, %d events received in %.1f s, period asked %s ms'
                % (done, len(base.events), took, 'not given' if dump_ms is None else dump_ms)
            )
            if 'wmax' in end:
                summary.append(
                    'dump: longest write of a line %d us; room reported by the port during '
                    'the dump, %d readings: least %s, most %s'
                    % (
                        end['wmax'],
                        len(rooms),
                        min(rooms) if rooms else 'none',
                        max(rooms) if rooms else 'none',
                    )
                )
            counters = base.ask({'T': 153}, 1012)
            summary.append(
                'differences counted since the start of the board: left %d, right %d'
                % (counters['dl'], counters['dr'])
            )
            summary.append(
                'longest pass since the start of the board: %d us before the dump, %d us after'
                % (longest['pmax'], counters['pmax'])
            )
            if before is not None and after is not None:
                for side, count, captured in (('left', 'cl', 'nl'), ('right', 'cr', 'nr')):
                    summary.append(
                        '%s: count %d to %d, captured count %d to %d, difference %d to %d'
                        % (
                            side,
                            before[count],
                            after[count],
                            before[captured],
                            after[captured],
                            before[count] - before[captured],
                            after[count] - after[captured],
                        )
                    )
            if keepalive_test:
                again = base.ask({'T': 154, 'cmd': 1}, 1014, keepalive=False)
                base.listen(2.5, keepalive=False)
                late = base.ask({'T': 155}, 1014, keepalive=False)
                summary.append(
                    'keepalive test: recording started in state %s; after 2.5 s of silence the '
                    'state is %s (20 expected)' % (again and again['st'], late and late['st'])
                )
            left = base.ask({'T': 154, 'cmd': 0}, 1014, keepalive=False)
            summary.append('diagnostics left: state %s' % (left and left['st']))
            base.send({'T': 150, 'cmd': 0})
            base.listen(0.3, keepalive=False)
        rows = table(base.events, version['cap'])
        with open(arguments[1] + '_events.csv', 'w', newline='') as out:
            writer = csv.DictWriter(
                out,
                fieldnames=[
                    'i',
                    'ticks',
                    't_s',
                    'side',
                    'edge',
                    'level_a',
                    'level_b',
                    'accepted',
                    'step',
                    'count16',
                ],
            )
            writer.writeheader()
            writer.writerows(rows)
        summary.append(describe(rows, 'left'))
        summary.append(describe(rows, 'right'))
        if rows:
            summary.append('time covered by the events: %s s' % rows[-1]['t_s'])
        for text in summary:
            log.write('# %s\n' % text)
    print('\n'.join(summary))


main()
