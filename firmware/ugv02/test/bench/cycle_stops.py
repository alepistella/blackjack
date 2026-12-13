#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Try one stop of the calibration cycle of the base, with the rover on its stand.

Bench procedure FT-B22, part 1, of BJ-FTP-001 (BJ-FRS-SPD-024, SPD-025), for
WV 0.96 BJ 0.9.4 or later. THIS TOOL TURNS THE WHEELS: the rover on its
stand, wheels off the ground and free, nothing near them, a person at the
switch. Every cycle is a dry run (field `dry` 1): the base learns and stores
nothing.

Usage: cycle_stops.py <serial port> <prefix of the files to write>
           --cause=<see below> --expect=<result> [--state=<30, 40, 50, 60 or 70>]
           [--point=<0 to 5>] [--delay=<seconds>] [--after=<seconds>]
           [--within=<seconds>] [--still=<seconds>] [--gains=<P,I,D,L or keep>]
           [--before=<a command, as JSON, sent before the start>]
           [--then=<a command, as JSON, sent in the same write as the cause>]
       cycle_stops.py --self-test

One run is one case. The tool waits for the base as out_and_back.py does,
switches the extended feedback on (command 150), sends the gains (as that
tool), asks input 3, starts a dry cycle of 1000 mm at the point given (2,
0.10 m/s, when not given) and keeps it alive with command 164 every 0.2 s.
When line 1020 first says the state asked (30 PREPARE, 40 OUT, 50 REST_OUT,
60 BACK, 70 REST_BACK; the state is needed with every cause but none) it
waits the delay (0.5 s when not given) and makes the cause:

  --cause='{"T":1,"L":0,"R":0}'   any command, as JSON, sent once
  --cause=nokeepalive             command 164 is no longer sent
  --cause=none                    nothing: the cycle must end by itself

With --then a second command follows the cause in the same write to the port,
so that the base reads it in the pass after the one that ended the cycle, or
in the same one: the case of two commands sent back to back.

After the cause it goes on with command 164 (not with nokeepalive) for the
time given (15 s when not given), so that a base that would start its wheels
again is caught. It then prints and writes:

  result      field `res` of the line 1020 that ended the cycle
  zero after  time from the cause to the first line 1010 from which both
              outputs (`ol`, `or`) stay at zero to the end
  still after time from the cause to the last change of a count (`cl`, `cr`)
  again       YES when an output is not zero after it was zero

and PASS or FAIL: the result is the one expected (it is always asked: a
case with no expected result would pass in a rest whatever the base does),
both outputs are at zero within the limit (0.6 s when not given; with
nokeepalive the limit counts from the last command 164 and 0.5 s are
added), the counts are still within their limit (3 s when not given), and
nothing starts again. The outputs of line 1010 are those of the regulator
of the base: an output written directly by command 11 is not in them, and
for that cause it is the counts that say that the wheels stopped. With
--cause=none PASS asks only the result expected. At the
end it sends command 163 with 0 and command 0, and puts input 0 back.

Files: <prefix>.log, every line sent and received with its time.
--self-test opens no port: it checks the sums of this file.
"""

import json
import sys
import time

from emergency_rearm import authorize_bench_motion

BAUD = 115200
BEFORE_LINES = 20
BEFORE_SECONDS_MAX = 60.0
SETTLE_SECONDS = 10.0
KEEPALIVE_SECONDS = 0.2
KEEPALIVE_LIMIT_SECONDS = 0.5
STATES = (30, 40, 50, 60, 70)


def parse_gains(text):
    """Return the command 2 for gains given as P,I,D,L, None for keep; ValueError if wrong."""
    if text == 'keep':
        return None
    values = [float(part) for part in text.split(',')]
    if len(values) != 4 or any(value < 0.0 for value in values):
        raise ValueError('gains are four numbers of zero or more: P,I,D,L')
    return {'T': 2, 'P': values[0], 'I': values[1], 'D': values[2], 'L': values[3]}


def one_write(commands):
    """Return the bytes of several commands as lines of one write to the port."""
    return ''.join(
        json.dumps(command, separators=(',', ':')) + '\n' for command in commands).encode('ascii')


def analyse(samples, cause):
    """
    Return (zero after, still after, again) for the lines 1010 of one case.

    samples: (time, left output, right output, left count, right count) in
    the order received; cause: time of the cause. zero after: seconds from
    the cause to the first sample from which both outputs stay at zero to
    the end, None when the last sample is not at zero or none came after the
    cause. still after: seconds from the cause to the last sample whose
    counts differ from the one before it, 0.0 when no count changed after
    the cause. again: True when, after the cause, a sample with both outputs
    at zero is followed by one that is not.
    """
    after = [sample for sample in samples if sample[0] >= cause]
    if not after:
        return None, 0.0, False
    zero_from = None
    again = False
    seen_zero = False
    for when, left, right, _, _ in after:
        if left == 0 and right == 0:  # both sides: one side at zero is not a stop
            seen_zero = True
            if zero_from is None:
                zero_from = when
        else:
            if seen_zero:
                again = True
            zero_from = None
    still = 0.0
    before = [sample for sample in samples if sample[0] < cause]
    previous = before[-1] if before else after[0]
    for sample in after:
        if sample[3:] != previous[3:]:
            still = sample[0] - cause
        previous = sample
    return (None if zero_from is None else zero_from - cause), still, again


def verdict(result, zero_after, still_after, again, expect, within, still, cause):
    """Return None when the case passes, else the reason it fails."""
    if result != expect:
        return 'result %s, expected %s' % (result, expect)
    if cause == 'none':
        return None
    if still_after > still:
        return 'counts still moving %.2f s after the cause, limit %.2f s' % (still_after, still)
    if again:
        return 'an output left zero after it was at zero'
    if zero_after is None:
        return 'the outputs are not at zero at the end'
    if zero_after > within:
        return 'outputs at zero after %.2f s, limit %.2f s' % (zero_after, within)
    return None


def self_test():
    """Check the sums of this file against values computed by hand; return the count."""
    done = 0

    def check(condition, what):
        nonlocal done
        if not condition:
            raise SystemExit('SELF-TEST FAILED: ' + what)
        done += 1

    run = [(0.0, 30, 31, 0, 0), (0.1, 30, 31, 25, 26), (0.2, 30, 31, 50, 52),
           (0.3, 0, 0, 70, 73), (0.4, 0, 0, 74, 77), (0.5, 0, 0, 74, 77), (5.0, 0, 0, 74, 77)]
    zero, still, again = analyse(run, 0.15)
    check(abs(zero - 0.15) < 1e-9, 'outputs at zero 0.15 s after the cause')
    check(abs(still - 0.25) < 1e-9, 'counts still 0.25 s after the cause')
    check(not again, 'nothing starts again')
    check(verdict(22, zero, still, again, 22, 0.6, 3.0, 'x') is None, 'a case that passes')
    check(verdict(21, zero, still, again, 22, 0.6, 3.0, 'x') is not None, 'another result fails')
    check(verdict(None, zero, still, again, 22, 0.6, 3.0, 'x') is not None,
          'no end of the cycle at all fails')
    check(verdict(22, zero, still, again, 22, 0.1, 3.0, 'x') is not None,
          'beyond the limit fails')
    check(verdict(22, zero, still, again, 22, 0.15 + 1e-9, 3.0, 'x') is None,
          'at the limit passes')
    check(verdict(22, zero, still, again, 22, 0.6, 0.2, 'x') is not None,
          'counts that move too long fail')
    restart = run + [(8.0, 30, 31, 80, 83), (8.1, 0, 0, 90, 93)]
    zero, still, again = analyse(restart, 0.15)
    check(again and abs(zero - 7.95) < 1e-9, 'wheels that start again are seen')
    check(abs(still - 7.95) < 1e-9, 'and their counts')
    check(verdict(22, zero, 0.0, again, 22, 9.0, 3.0, 'x') is not None, 'starting again fails')
    running = run[:3]
    zero, still, again = analyse(running, 0.05)
    check(zero is None and not again, 'outputs never at zero')
    check(verdict(22, zero, still, again, 22, 0.6, 3.0, 'x') is not None,
          'never at zero fails')
    check(verdict(2, None, 9.0, False, 2, 0.6, 3.0, 'none') is None, 'no cause: only the result')
    check(verdict(21, None, 0.0, False, 21, 0.6, 3.0, 'nokeepalive') is not None,
          'any cause but none is judged on the outputs too')
    check(verdict(23, None, 0.0, False, 2, 0.6, 3.0, 'none') is not None,
          'no cause, another result')
    check(analyse(run, 9.0) == (None, 0.0, False), 'no line after the cause')
    zero, still, again = analyse(run, 1.0)
    check(zero == 4.0 and still == 0.0 and not again, 'a cause in a rest: nothing moves')
    one_side = [(0.0, 30, 31, 0, 0), (0.2, 0, 31, 50, 52), (0.4, 0, 31, 50, 99),
                (0.6, 0, 0, 50, 120), (0.8, 0, 0, 50, 120)]
    zero, still, again = analyse(one_side, 0.1)
    check(abs(zero - 0.5) < 1e-9, 'one output at zero is not both')
    check(abs(still - 0.5) < 1e-9, 'the right count alone still moving is seen')
    check(not again, 'and that is not starting again')
    left_side = [(0.0, 30, 31, 0, 0), (0.2, 30, 0, 50, 52), (0.4, 30, 0, 99, 52),
                 (0.6, 0, 0, 120, 52), (0.8, 0, 0, 120, 52)]
    zero, still, again = analyse(left_side, 0.1)
    check(abs(zero - 0.5) < 1e-9, 'the left output alone not at zero is not a stop')
    check(abs(still - 0.5) < 1e-9, 'the left count alone still moving is seen')
    check(verdict(22, 0.1, 3.0, False, 22, 0.6, 3.0, 'x') is None,
          'counts still exactly at their limit pass')
    zero, still, again = analyse(run, 0.3)
    check(zero == 0.0 and abs(still - 0.1) < 1e-9, 'a line at the very time of the cause counts')
    check(parse_gains('20,500,0,255') == {'T': 2, 'P': 20.0, 'I': 500.0, 'D': 0.0, 'L': 255.0},
          'gains as a command')
    check(parse_gains('keep') is None, 'gains kept')
    check(one_write([{'T': 111, 'cmd': 1000}, {'T': 0}]) == b'{"T":111,"cmd":1000}\n{"T":0}\n',
          'two commands as two lines of one write')
    refused = False
    try:
        parse_gains('20,-500,0,255')
    except ValueError:
        refused = True
    check(refused, 'gains below zero refused')
    check(verdict(22, 0.25, 0.0, False, 22, 0.25, 3.0, 'x') is None, 'exactly at the limit passes')
    moving = [(0.0, 30, 31, 0, 0), (0.1, 30, 31, 25, 26), (0.3, 0, 0, 40, 41), (0.5, 0, 0, 40, 41)]
    zero, still, again = analyse(moving, 0.2)
    check(abs(still - 0.1) < 1e-9, 'a count that changed across the cause is seen')
    return done


def main():
    if '--self-test' in sys.argv[1:]:
        print('cycle_stops.py self-test: %d checks, 0 failed' % self_test())
        return
    arguments = [a for a in sys.argv[1:] if not a.startswith('--')]
    options = dict(a[2:].split('=', 1) for a in sys.argv[1:] if a.startswith('--') and '=' in a)
    if len(arguments) != 2 or 'cause' not in options or 'expect' not in options:
        raise SystemExit(__doc__)
    cause = options['cause']
    if cause != 'none' and 'state' not in options:
        raise SystemExit(__doc__)
    state = int(options['state']) if 'state' in options else None
    expect = int(options['expect'])
    still_limit = float(options.get('still', '3'))
    point = int(options.get('point', '2'))
    delay = float(options.get('delay', '0.5'))
    after = float(options.get('after', '15'))
    within = float(options.get('within', '0.6'))
    if (state is not None and state not in STATES) or not 0 <= point <= 5:
        raise SystemExit(__doc__)
    injected = None
    if cause not in ('nokeepalive', 'none'):
        injected = json.loads(cause)
        if not isinstance(injected, dict) or 'T' not in injected:
            raise SystemExit('the cause is not a command: ' + cause)
    then = json.loads(options['then']) if 'then' in options else None
    if then is not None and (injected is None or not isinstance(then, dict) or 'T' not in then):
        raise SystemExit('--then is a command, and needs a cause that is a command')
    before = json.loads(options['before']) if 'before' in options else None
    if before is not None and (not isinstance(before, dict) or 'T' not in before):
        raise SystemExit('--before is not a command: ' + options['before'])
    try:
        gains = parse_gains(options.get('gains', '20,500,0,255'))
    except ValueError as error:
        raise SystemExit('%s\n%s' % (error, __doc__))

    import serial  # here, so that the self-test needs no serial port library

    port = serial.Serial()
    port.port = arguments[0]
    port.baudrate = BAUD
    port.timeout = 0.02
    port.dtr = False
    port.rts = False
    port.open()
    start = time.monotonic()
    samples = []
    ends = []
    answers = {}
    status = {'state': None, 'alive': True, 'last_alive': 0.0}
    with port, open(arguments[1] + '.log', 'w') as log:
        log.write('# cycle_stops.py, port %s, state %s, cause %s, expect %s, point %d\n'
                  % (arguments[0], state, cause, expect, point))

        def send(command):
            text = json.dumps(command, separators=(',', ':'))
            port.write((text + '\n').encode('ascii'))
            port.flush()
            log.write('%9.3f TX %s\n' % (time.monotonic() - start, text))

        def listen(duration, until=None):
            """Read lines for a time, keeping the cycle alive; stop when until() says so."""
            end = time.monotonic() + duration
            while time.monotonic() < end:
                now = time.monotonic()
                if status['alive'] and now - status['last_alive'] >= KEEPALIVE_SECONDS:
                    send({'T': 164})
                    status['last_alive'] = now
                raw = port.readline()
                if not raw:
                    continue
                now = time.monotonic()
                text = raw.decode('utf-8', errors='replace').rstrip('\r\n')
                log.write('%9.3f RX %s\n' % (now - start, text))
                if not text.startswith('{'):
                    continue
                try:
                    line = json.loads(text)
                except ValueError:
                    continue
                kind = line.get('T')
                if kind == 1010:
                    samples.append(
                        (now, line.get('ol'), line.get('or'), line.get('cl'), line.get('cr')))
                elif kind == 1020:
                    status['state'] = line.get('st')
                    if line.get('cmd') == 0:
                        ends.append(line)
                answers[(kind, line.get('cmd'))] = line
                if until is not None and until():
                    return True
            return False

        def ask(command, kind):
            """Send a command and wait for the line that answers it; stop when refused."""
            key = (kind, command['T'])
            answers.pop(key, None)
            send(command)
            listen(1.0, until=lambda: key in answers)
            line = answers.get(key)
            if line is None or line.get('ok') != 1:
                raise SystemExit('command %s refused or not answered: %s' % (command, line))
            return line

        failure = 'the tool ended before the case was made'
        try:
            seen = 0
            while seen < BEFORE_LINES:
                if time.monotonic() - start > BEFORE_SECONDS_MAX:
                    raise SystemExit('no feedback lines from the base: nothing sent')
                seen += port.readline().startswith(b'{"T":1001')
            status['alive'] = False
            if '--legacy' not in sys.argv[1:]:
                authorize_bench_motion(ask)
            listen(SETTLE_SECONDS)
            send({'T': 152})
            send({'T': 150, 'cmd': 1})
            if gains:
                send(gains)
            listen(0.3)
            ask({'T': 151, 'cmd': 3}, 1013)
            if before is not None:
                send(before)
                listen(0.3)
            ask({'T': 163, 'cmd': 1, 'i': point, 'mm': 1000, 'dry': 1}, 1020)
            status['alive'] = True
            status['last_alive'] = time.monotonic()
            if cause != 'none':
                reached = listen(120.0, until=lambda: status['state'] == state or bool(ends))
                if not reached or ends:
                    raise SystemExit('the cycle did not reach state %d: %s' % (state, ends))
                listen(delay)
            moment = time.monotonic()
            limit = within
            if cause == 'nokeepalive':
                status['alive'] = False
                moment = status['last_alive']
                limit = within + KEEPALIVE_LIMIT_SECONDS
            elif injected is not None and then is not None:
                both = one_write([injected, then])
                port.write(both)
                port.flush()
                log.write('%9.3f TX %s\n' % (
                    time.monotonic() - start, both.decode('ascii').replace('\n', ' ').strip()))
            elif injected is not None:
                send(injected)
            log.write('%9.3f # cause: %s\n' % (moment - start, cause))
            if cause == 'none':
                listen(300.0, until=lambda: bool(ends))
            listen(after)
            result = ends[-1].get('res') if ends else None
            zero_after, still_after, again = analyse(samples, moment)
            failure = verdict(
                result, zero_after, still_after, again, expect, limit, still_limit, cause)
            print('result      %s' % result)
            print('zero after  %s' % ('never' if zero_after is None else '%.2f s' % zero_after))
            print('still after %.2f s' % still_after)
            print('again       %s' % ('YES' if again else 'no'))
            print('PASS' if failure is None else 'FAIL: ' + failure)
            log.write('# result %s, zero after %s, still after %.2f, again %s, %s\n'
                      % (result, zero_after, still_after, again,
                         'PASS' if failure is None else 'FAIL: ' + failure))
        finally:
            status['alive'] = False
            send({'T': 163, 'cmd': 0})
            send({'T': 0})
            for _ in range(5):
                listen(1.0)
                answers.pop((1013, 151), None)
                send({'T': 151, 'cmd': 0})
                listen(0.5, until=lambda: (1013, 151) in answers)
                if answers.get((1013, 151), {}).get('ok') == 1:
                    break
            else:
                print('INPUT 3 IS STILL IN USE: the base did not take input 0')
            send({'T': 150, 'cmd': 0})
            listen(0.2)
    if failure is not None:
        raise SystemExit(1)


main()
