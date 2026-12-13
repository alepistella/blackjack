#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Take the distribution of the pass time of the loop of the base with its diagnostics.

Bench procedure FT-B14 of BJ-FTP-001 (BJ-FRS-TIM-003), for WV 0.96 BJ 0.5.0
or later. WITH --x THIS TOOL MOVES THE WHEELS: rover on its stand, wheels
off the ground.

Usage: pass_times.py <serial port> <prefix of the files to write> [--x=<m/s>]
           [--seconds=<n>] [--extended] [--input=<0 to 3>] [--pid=<P>,<I>,<D>,<limit>]
           [--terrain=<coefficient>] [--heading=<0, 1 or 2>]

Opening the port restarts the board with this adapter, so the tool waits for
20 feedback lines 1001 (at most 60 s) and 10 s more, so that the start is
over. With --extended it turns the extended feedback on (command 150); with
--input it selects that input of the regulator (command 151); with --pid it
sets the gains of the regulator and the limit of its integral (command 2 of
Waveshare; they last until the next start of the board); with --terrain it
sets the coefficient of the terrain of the adaptation of the sides (command
158; WV 0.96 BJ 0.9.2 or later), and it always asks the adaptation in use
(command 159, line 1018). With --heading it sends command 160 with that
value (0 hold off, 1 hold on, 2 to 4 factory values; WV 0.96 BJ 0.9.3 or later),
and it asks the state of the heading hold (command 161, line 1019) before
the motion and 3 s after its end. Then it starts
the statistics of the pass time (command 154 with 4), keeps them alive with
command 155 every 0.5 s for the given seconds (60 when not given), with --x
sending {"T":13,"X":<x>,"Z":0} every 0.25 s meanwhile, asks them (154 with
5, line 1016), stops the wheels and leaves the diagnostics.

Files: <prefix>.log, every line received with its time; <prefix>_bins.csv,
one row per bin. Printed and written at the end of the log: passes, least,
median, 99.9th percentile, longest and mean pass. Median and percentile are
the upper edge of the bin in which they fall (bins of 250 us).
"""

import csv
import json
import sys
import time

import serial

BAUD = 115200
BEFORE_LINES = 20
BEFORE_SECONDS_MAX = 60.0
SETTLE_SECONDS = 10.0
KEEPALIVE_SECONDS = 0.5
MOTION_SECONDS = 0.25


def percentile(bins, first, width, total, fraction):
    """Return the upper edge of the bin in which the given fraction of the passes falls."""
    wanted = fraction * total
    seen = 0
    for offset, count in enumerate(bins):
        seen += count
        if seen >= wanted:
            return (first + offset + 1) * width
    return (first + len(bins)) * width


def main():
    arguments = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(arguments) != 2:
        raise SystemExit(__doc__)
    speed = None
    seconds = 60.0
    regulator = None
    extended = '--extended' in sys.argv[1:]
    gains = None
    terrain = None
    heading = None
    for option in sys.argv[1:]:
        if option.startswith('--x='):
            speed = float(option.split('=', 1)[1])
        if option.startswith('--seconds='):
            seconds = float(option.split('=', 1)[1])
        if option.startswith('--input='):
            regulator = int(option.split('=', 1)[1])
        if option.startswith('--heading='):
            heading = int(option.split('=', 1)[1])
        if option.startswith('--terrain='):
            terrain = float(option.split('=', 1)[1])
        if option.startswith('--pid='):
            gains = [float(value) for value in option.split('=', 1)[1].split(',')]
            if len(gains) != 4:
                raise SystemExit(__doc__)
    port = serial.Serial()
    port.port = arguments[0]
    port.baudrate = BAUD
    port.timeout = 0.02
    port.dtr = False
    port.rts = False
    port.open()
    start = time.monotonic()
    last = {}
    with port, open(arguments[1] + '.log', 'w') as log:
        log.write(
            '# pass_times.py, port %s, x %s, seconds %s, extended %s, input %s, gains %s, '
            'terrain %s, heading %s\n'
            % (arguments[0], speed, seconds, extended, regulator, gains, terrain, heading)
        )

        def send(command):
            text = json.dumps(command, separators=(',', ':'))
            port.write((text + '\n').encode('ascii'))
            port.flush()
            log.write('%9.3f TX %s\n' % (time.monotonic() - start, text))

        def listen(duration, keepalive=False, motion=None):
            end = time.monotonic() + duration
            alive = 0.0
            moved = 0.0
            while time.monotonic() < end:
                now = time.monotonic()
                if keepalive and now - alive >= KEEPALIVE_SECONDS:
                    send({'T': 155})
                    alive = now
                if motion is not None and now - moved >= MOTION_SECONDS:
                    send(motion)
                    moved = now
                raw = port.readline()
                if not raw:
                    continue
                text = raw.decode('utf-8', errors='replace').rstrip('\r\n')
                log.write('%9.3f RX %s\n' % (time.monotonic() - start, text))
                if text.startswith('{'):
                    try:
                        line = json.loads(text)
                    except ValueError:
                        continue
                    last[line.get('T')] = line

        seen = 0
        while seen < BEFORE_LINES:
            if time.monotonic() - start > BEFORE_SECONDS_MAX:
                raise SystemExit('no feedback lines from the base: nothing sent')
            seen += port.readline().startswith(b'{"T":1001')
        listen(SETTLE_SECONDS)
        send({'T': 152})
        if extended:
            send({'T': 150, 'cmd': 1})
        if regulator is not None:
            send({'T': 151, 'cmd': regulator})
        if gains is not None:
            send({'T': 2, 'P': gains[0], 'I': gains[1], 'D': gains[2], 'L': gains[3]})
        if terrain is not None:
            send({'T': 158, 'c': terrain})
        send({'T': 159})
        if heading is not None:
            send({'T': 160, 'cmd': heading})
        send({'T': 161})
        listen(0.5)
        send({'T': 154, 'cmd': 4})
        listen(0.3, keepalive=True)
        started = last.get(1014)
        if started is None or started.get('st') != 60:
            raise SystemExit('statistics not started: %s' % started)
        motion = None if speed is None else {'T': 13, 'X': speed, 'Z': 0}
        listen(seconds, keepalive=True, motion=motion)
        send({'T': 154, 'cmd': 5})
        listen(0.5, keepalive=True, motion=motion)
        if motion is not None:
            send({'T': 13, 'X': 0, 'Z': 0})
        send({'T': 153})
        listen(3.0, keepalive=True)
        send({'T': 161})
        listen(0.5, keepalive=True)
        send({'T': 154, 'cmd': 0})
        listen(1.5)
        if regulator:
            send({'T': 151, 'cmd': 0})
        send({'T': 150, 'cmd': 0})
        listen(0.3)
        times = last.get(1016)
        if times is None:
            raise SystemExit('no line 1016 received')
        version = last.get(1011, {})
        total = times['n']
        bins = times['b']
        median = percentile(bins, times['f'], times['w'], total, 0.5)
        high = percentile(bins, times['f'], times['w'], total, 0.999)
        summary = (
            'firmware %s; x %s, extended %s, input %s, supply %.2f V: %d passes in %.0f s; '
            'least %d us, median not above %d us, 99.9th percentile not above %d us, '
            'longest %d us, mean %.1f us; longest pass since the start of the board %s us'
            % (
                version.get('fw'),
                speed,
                extended,
                regulator,
                last.get(1001, {}).get('v', 0) / 100.0,
                total,
                seconds,
                times['min'],
                median,
                high,
                times['max'],
                times['sum'] / total if total else 0.0,
                last.get(1012, {}).get('pmax'),
            )
        )
        log.write('# %s\n' % summary)
    with open(arguments[1] + '_bins.csv', 'w', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['bin', 'from_us', 'to_us', 'passes'])
        for offset, count in enumerate(bins):
            index = times['f'] + offset
            upper = '' if index == 63 else (index + 1) * times['w']
            writer.writerow([index, index * times['w'], upper, count])
    print(summary)


main()
