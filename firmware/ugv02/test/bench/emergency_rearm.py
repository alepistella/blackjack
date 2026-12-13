# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Owner-present rearm for a bench tool that already owns the physical UART."""

from collections.abc import Callable
import json
import time
from typing import TextIO


def authorize_bench_motion(ask: Callable[[dict, int], dict | None]) -> None:
    """Request deliberate rearm and a separate keyed zero on the open UART."""
    if input('Confirm the stand is clear and the wheels have stopped. Type REARM: ') != 'REARM':
        raise SystemExit('rearm cancelled')
    reply = ask({'T': 168}, 1023)
    if reply is None or reply.get('ok') != 1 or reply.get('st') != 2:
        raise SystemExit('rearm refused or not answered')
    key = reply.get('key')
    if type(key) is not int or key <= 0:
        raise SystemExit('rearm did not return an armed state and key')
    if input('Verify the bridge is still cut. Type START to authorize zero drive: ') != 'START':
        raise SystemExit('keyed start cancelled')
    reply = ask({'T': 1, 'L': 0.0, 'R': 0.0, 'arm': key}, 1023)
    if reply is None or reply.get('ok') != 1 or reply.get('st') != 0:
        raise SystemExit('keyed start did not enable drive')


def authorize_serial_motion(port: object, log: TextIO) -> None:
    """Authorize on an existing serial recorder and preserve both exchanges."""
    def ask(command: dict, answer: int) -> dict | None:
        text = json.dumps(command, separators=(',', ':'))
        log.write('   authorization TX ' + text + '\n')
        port.write((text + '\n').encode('ascii'))
        port.flush()
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            raw = port.readline()
            if not raw:
                continue
            text = raw.decode('utf-8', errors='replace').rstrip()
            log.write('   authorization RX ' + text + '\n')
            try:
                line = json.loads(text)
            except ValueError:
                continue
            if isinstance(line, dict) and (line.get('T'), line.get('cmd')) == (
                answer, command['T']
            ):
                return line
        return None

    authorize_bench_motion(ask)
