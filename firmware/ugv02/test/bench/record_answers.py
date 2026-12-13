#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Record what the base prints at start and how it answers the queries that are safe at rest.

Usage: record_answers.py <serial port> <log file to write> [--blackjack] [--no-restart]
           [--start-seconds=<n>]

The same run is made on the factory firmware and on the changed firmware; the two
logs are then compared (BJ-FTP-001, FT-B02 and FT-B04). No command of this
tool moves the wheels or writes a setting: every one is a query. With
--blackjack the queries added by Blackjack (152, 153) and the switch of the
extended feedback (150, on and off again) are sent too.

The restart is made with the RTS line of the adapter, as the upload tool
does; --no-restart skips it and the text lines of the start are not recorded.
The queries are sent 12 s after the restart, or after the seconds given with
--start-seconds: WV 0.96 BJ 0.2.1 needs more, its start lasts 13 s longer.
Wheels off the ground, as for every bench procedure.
"""

import json
import sys
import time

import serial

BAUD = 115200
START_SECONDS = 12.0
ANSWER_SECONDS = 1.0
QUERIES = [
    {'T': 126},  # inertial unit data
    {'T': 128},  # inertial unit offset
    {'T': 130},  # one feedback line
    {'T': 139},  # speed rates
    {'T': 200},  # list of the files
    {'T': 302},  # hardware address
    {'T': 405},  # WiFi information
    {'T': 602},  # boot mission
]
BLACKJACK_QUERIES = [
    {'T': 152},
    {'T': 153},
    {'T': 150, 'cmd': 1},
    {'T': 150, 'cmd': 0},
    {'T': 153},
]


def record(port, log, zero, seconds, counts):
    """Copy the lines received for a time to the log; of lines 1001 and 1010 only the first two."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        raw = port.readline()
        if not raw:
            continue
        text = raw.decode('utf-8', errors='replace').rstrip('\r\n')
        for number in ('1001', '1010'):
            if text.startswith('{"T":%s,' % number):
                counts[number] = counts.get(number, 0) + 1
                copied = counts[number] <= 2
                break
        else:
            copied = True
        if copied:
            log.write('%9.3f RX %s\n' % (time.monotonic() - zero, text))


def main():
    arguments = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(arguments) != 2:
        raise SystemExit(__doc__)
    blackjack = '--blackjack' in sys.argv
    restart = '--no-restart' not in sys.argv
    start_seconds = START_SECONDS
    for option in sys.argv[1:]:
        if option.startswith('--start-seconds='):
            start_seconds = float(option.split('=', 1)[1])
    counts = {}
    with serial.Serial(arguments[0], BAUD, timeout=0.05) as port, open(arguments[1], 'w') as log:
        zero = time.monotonic()
        log.write(
            '# record_answers.py, port %s, blackjack queries %s, restart %s\n'
            % (arguments[0], blackjack, restart)
        )
        if restart:
            port.dtr = False
            port.rts = True
            time.sleep(0.1)
            port.rts = False
            log.write('%9.3f -- restart by the RTS line\n' % (time.monotonic() - zero))
            record(port, log, zero, start_seconds, counts)
        for query in QUERIES + (BLACKJACK_QUERIES if blackjack else []):
            text = json.dumps(query, separators=(',', ':'))
            port.write((text + '\n').encode('ascii'))
            log.write('%9.3f TX %s\n' % (time.monotonic() - zero, text))
            record(port, log, zero, ANSWER_SECONDS, counts)
        for number in sorted(counts):
            log.write(
                '# lines %s received: %d (the first two are copied above)\n'
                % (number, counts[number])
            )
    print('written', arguments[1], counts)


main()
