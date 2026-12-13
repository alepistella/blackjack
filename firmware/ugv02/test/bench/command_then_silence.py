#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Send one motion command 13 to the base, then nothing, and record what the base sends.

Measure of the motion time-out of the firmware on the base alone, with no
host code of ours on the line (FW-OI-023 chapter 5; BJ-FTP-001, FT-B05).
THIS TOOL MOVES THE WHEELS: rover on its stand, wheels off the ground,
battery on, a hand on the battery switch.

Usage: command_then_silence.py <serial port> <log file to write> [<X in m/s>]
           [--before=<command>] ... [--after=<command>] ... [--seconds=<n>] [--legacy]

Opening the port restarts the board with this adapter (seen on 2026-12-09),
so the tool does not count on the state of the base: it waits until
the base has sent 20 feedback lines 1001 (at most 60 s: it gives up if they
do not come). For the latched base it prompts for rearm and keyed zero
before moving. Use --legacy only for a documented image without T168.
It then sends {"T":13,"X":<X>,"Z":0} once (X is 0.15 when not given), records every
line for 8 s with the time since the command, and prints: the time of the
last change of the odometers, the time of the last line 1001 with a speed
that is not zero and the time of the first line after it (the rest that
lasts; single lines with a speed at zero come while the wheels turn).
Each command given with --before (for instance {"T":150,"cmd":1} for the
extended feedback) is sent before the motion command, 0.5 s apart; with
--seconds the recording lasts that long in place of 8 s; with X 0 no wheel
moves and the tool is a recorder. Each command given with --after (for
instance {"T":153} for the diagnostic counters, which a restart clears) is
sent when the recording ends and its answer is recorded. Then the tool always sends
{"T":13,"X":0,"Z":0}, so that a firmware with
no time-out does not leave the wheels turning, and says whether the wheels
were still turning then.
"""

import json
import sys
import time

from emergency_rearm import authorize_serial_motion

import serial

BAUD = 115200
BEFORE_LINES = 20
BEFORE_SECONDS_MAX = 60.0
AFTER_SECONDS = 8.0


def main():
    arguments = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(arguments) not in (2, 3):
        raise SystemExit(__doc__)
    speed = float(arguments[2]) if len(arguments) == 3 else 0.15
    before_commands = [a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--before=')]
    after_commands = [a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--after=')]
    seconds = AFTER_SECONDS
    for option in sys.argv[1:]:
        if option.startswith('--seconds='):
            seconds = float(option.split('=', 1)[1])
    command = json.dumps({'T': 13, 'X': speed, 'Z': 0}, separators=(',', ':'))
    port = serial.Serial()
    port.port = arguments[0]
    port.baudrate = BAUD
    port.timeout = 0.02
    port.dtr = False
    port.rts = False
    port.open()
    sent = None
    last_change = None
    last_speed = None
    rest = None
    moved = False
    odometers = None
    lines = 0
    before = 0
    with port, open(arguments[1], 'w') as log:
        log.write('# command_then_silence.py, port %s, command %s\n' % (arguments[0], command))
        start = time.monotonic()
        while True:
            now = time.monotonic()
            if sent is None and now - start >= BEFORE_SECONDS_MAX:
                raise SystemExit('no feedback lines from the base: nothing sent')
            if sent is None and before >= BEFORE_LINES:
                if speed != 0 and '--legacy' not in sys.argv[1:]:
                    authorize_serial_motion(port, log)
                for extra in before_commands:
                    port.write((extra + '\n').encode('ascii'))
                    log.write('   before TX %s\n' % extra)
                    port.flush()
                    answer_until = time.monotonic() + 0.5
                    while time.monotonic() < answer_until:
                        early = port.readline()
                        if early:
                            early_text = early.decode('utf-8', errors='replace').rstrip('\r\n')
                            log.write('   before RX %s\n' % early_text)
                port.write((command + '\n').encode('ascii'))
                sent = time.monotonic()
                log.write('%9.3f TX %s\n' % (0.0, command))
            if sent is not None and now - sent >= seconds:
                break
            raw = port.readline()
            if not raw:
                continue
            text = raw.decode('utf-8', errors='replace').rstrip('\r\n')
            stamp = time.monotonic() - (sent if sent is not None else time.monotonic())
            feedback = text.startswith('{"T":1001,')
            if sent is None:
                before += feedback
                if before <= 2 or not feedback:
                    log.write('   before RX %s\n' % text)
                continue
            log.write('%9.3f RX %s\n' % (stamp, text))
            if not feedback:
                continue
            try:
                line = json.loads(text)
            except ValueError:
                continue
            lines += 1
            pair = (line.get('odl'), line.get('odr'))
            if odometers is not None and pair != odometers:
                last_change = stamp
                moved = True
            odometers = pair
            if line.get('L') != 0 or line.get('R') != 0:
                last_speed = stamp
                rest = None
            elif rest is None:
                rest = stamp
        for extra in after_commands:
            port.write((extra + '\n').encode('ascii'))
            log.write('%9.3f TX %s\n' % (time.monotonic() - sent, extra))
            port.flush()
            answer_until = time.monotonic() + 0.5
            while time.monotonic() < answer_until:
                late = port.readline()
                if late:
                    late_text = late.decode('utf-8', errors='replace').rstrip('\r\n')
                    if late_text.startswith(('{"T":1011', '{"T":1012', '{"T":1013')):
                        print(late_text)
                    log.write('%9.3f RX %s\n' % (time.monotonic() - sent, late_text))
        stop = json.dumps({'T': 13, 'X': 0, 'Z': 0}, separators=(',', ':'))
        port.write((stop + '\n').encode('ascii'))
        log.write('%9.3f TX %s\n' % (time.monotonic() - sent, stop))
        port.flush()
        time.sleep(0.3)
        turning = last_speed is not None and rest is None
        summary = 'lines 1001 after the command: %d; wheels moved: %s; last change of the ' % (
            lines,
            moved,
        )
        summary += 'odometers at %s s; last line with a speed at %s s; ' % (
            'none' if last_change is None else '%.3f' % last_change,
            'none' if last_speed is None else '%.3f' % last_speed,
        )
        summary += 'rest that lasts from %s s' % ('none' if rest is None else '%.3f' % rest)
        summary += '; wheels still turning at the end: %s' % turning
        log.write('# ' + summary + '\n')
    print(summary)


main()
