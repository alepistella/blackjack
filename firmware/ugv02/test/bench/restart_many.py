#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Restart the base many times and count the starts in which a transfer on the I2C bus fails.

Measure for FW-OI-032 (BJ-FTP-001, FT-B17): the first transfer to the display
is sometimes refused. No wheel is moved: nothing is sent to the base.

Usage: restart_many.py <serial port> <log file to write> <restarts> <seconds>
           [--by-open]

The base is restarted with the RTS line of the adapter, as the upload tool
does, then every line it sends is recorded for the given seconds, and so on
for the given number of restarts. With --by-open the port is closed and
opened again for every start instead, with no pulse on RTS: opening the port
restarts the board with this adapter, and it is how the other bench tools
start a run. The seconds decide in which state the
previous run is cut: with 3 it is still in its initialisation, with 25 its
loop runs. For each start the tool counts the error lines of the I2C driver
and reads the line "BJ display ready" of WV 0.96 BJ 0.4.3 or later, which
says after how many tries and how many milliseconds the display answered.
It prints and writes the totals.
"""

import re
import sys
import time

import serial

BAUD = 115200
READY = re.compile(r'BJ display ready: (\d+) tries, (\d+) ms, answered (\d)')


def main():
    by_open = '--by-open' in sys.argv
    if by_open:
        sys.argv.remove('--by-open')
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    restarts = int(sys.argv[3])
    seconds = float(sys.argv[4])
    port = serial.Serial()
    port.port = sys.argv[1]
    port.baudrate = BAUD
    port.timeout = 0.02
    port.dtr = False
    port.rts = False
    port.open()
    failed = 0
    tries = []
    waits = []
    unanswered = 0
    with port, open(sys.argv[2], 'w') as log:
        log.write(
            '# restart_many.py, port %s, %d restarts, %.1f s each, by %s\n'
            % (sys.argv[1], restarts, seconds, 'opening the port' if by_open else 'RTS')
        )
        for number in range(1, restarts + 1):
            if by_open:
                port.close()
                time.sleep(0.2)
                port.open()
            else:
                port.rts = True
                time.sleep(0.1)
                port.reset_input_buffer()
                port.rts = False
            zero = time.monotonic()
            log.write('== start %d\n' % number)
            errors = 0
            while time.monotonic() - zero < seconds:
                raw = port.readline()
                if not raw:
                    continue
                text = raw.decode('utf-8', errors='replace').rstrip('\r\n')
                if text.startswith('{"T":1001'):
                    continue
                log.write('%9.3f %s\n' % (time.monotonic() - zero, text))
                errors += 'i2c.master' in text
                ready = READY.search(text)
                if ready:
                    tries.append(int(ready.group(1)))
                    waits.append(int(ready.group(2)))
                    unanswered += ready.group(3) == '0'
            failed += errors > 0
            log.write('== start %d: %d error lines of the I2C driver\n' % (number, errors))
        summary = '%d starts, %d with error lines of the I2C driver' % (restarts, failed)
        if tries:
            summary += '; display ready line in %d starts: tries %d to %d, %d to %d ms' % (
                len(tries),
                min(tries),
                max(tries),
                min(waits),
                max(waits),
            )
            summary += ', starts with more than one try %d, not answered %d' % (
                sum(1 for value in tries if value > 1),
                unanswered,
            )
        log.write('# %s\n' % summary)
    print(summary)


main()
