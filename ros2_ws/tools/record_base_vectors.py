#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Bench tool: record what the rover base sends, through the Blackjack Console.

It connects to the console (socket.io, long polling, standard library only),
runs a scenario (a list of timed steps, each with an optional command for the
base that is renewed at a fixed rate) and writes every line that crossed the
link, in both directions, to a JSON Lines file. The files are the test
vectors replayed by the component tests.

This is a bench tool, not a machine of the robot: its HTTP calls wait for the
answer. The rover must be on a stand, tracks off the ground.

Usage: record_base_vectors.py <console url> <output file> <scenario>
Scenario: steps separated by ';', each '<seconds>' or '<seconds>:<json>' or
'<seconds>:once:<json>' (sent once at the start of the step).
"""

import json
import sys
import time
import urllib.request

RENEW_PERIOD_S = 0.1
STOP_COMMAND = '{"T":13,"X":0,"Z":0}'


class Console:
    """Minimal socket.io client over Engine.IO long polling."""

    def __init__(self, url: str) -> None:
        self.base = url.rstrip('/') + '/socket.io/?EIO=4&transport=polling'
        opened = self._get(self.base)
        self.sid = json.loads(opened[1:])['sid']
        self.errors = 0
        self._post('40')
        self.poll()

    def _get(self, url: str, timeout: float = 8.0) -> str:
        with urllib.request.urlopen(url, timeout=timeout) as answer:
            return answer.read().decode('utf-8', 'replace')

    def _post(self, body: str) -> None:
        request = urllib.request.Request(
            '%s&sid=%s' % (self.base, self.sid),
            data=body.encode(),
            headers={'Content-Type': 'text/plain'},
        )
        urllib.request.urlopen(request, timeout=8.0).read()

    def emit(self, name: str, data: dict) -> None:
        """Send one socket.io event; a network error is counted, not raised."""
        try:
            self._post('42' + json.dumps([name, data]))
        except OSError:
            self.errors += 1

    def poll(self) -> list:
        """Return the events waiting on the server, answering its pings."""
        events = []
        try:
            answer = self._get('%s&sid=%s' % (self.base, self.sid))
        except OSError:
            self.errors += 1
            return events
        for packet in answer.split('\x1e'):
            if packet == '2':
                self._post('3')
            elif packet.startswith('42'):
                events.append(json.loads(packet[2:]))
        return events


def main() -> int:
    """Run the scenario and write the file."""
    url, path, scenario = sys.argv[1], sys.argv[2], sys.argv[3]
    print('connecting to %s' % url, flush=True)
    console = Console(url)
    frames = []
    replies = []
    for step in scenario.split(';') + ['1:' + STOP_COMMAND]:  # every run ends with a stop
        seconds, _, rest = step.partition(':')
        once = rest.startswith('once:')
        command = rest[5:] if once else rest
        print('step %s s, command %s' % (seconds, command or '-'), flush=True)
        end = time.monotonic() + float(seconds)
        next_send = 0.0
        sent_once = False
        while time.monotonic() < end:
            now = time.monotonic()
            if command and ((once and not sent_once) or (not once and now >= next_send)):
                console.emit('raw', {'json': command})
                sent_once = True
                next_send = now + RENEW_PERIOD_S
            for name, data in console.poll():
                if name == 'raw':
                    frames.extend(data['frames'])
                elif name == 'reply':
                    replies.append(data)
    with open(path, 'w') as out:
        for frame in frames:
            out.write(json.dumps(frame) + '\n')
    received = [f for f in frames if f['dir'] == 'RX']
    print(
        '%d lines written (%d received, %d sent), %d replies, %d network errors'
        % (len(frames), len(received), len(frames) - len(received), len(replies), console.errors)
    )
    return 0


if __name__ == '__main__':
    sys.exit(main())
