# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Configuration of pytest for the package: marker of the requirements and test vectors."""

import ctypes
import json
import pathlib
import sys

import pytest

VECTORS = pathlib.Path(__file__).resolve().parent / 'vectors' / '2026-11-27'

# The rover computer runs Linux. Six test files drive the parts that talk to
# Linux devices or to Linux processes: the serial port, the terminal of the
# bench console, the joystick device, the lamp of the board, the gamepad node
# and the whole launch. Each of them skips itself on Windows and says why at
# its top. The models, the state machines, the driver of the base, the stop
# latch, the supervisor, the log and the other nodes are tested on Windows.


@pytest.fixture(scope='session', autouse=True)
def windows_timer_resolution():  # noqa: ANN201
    """Give the 5 ms ROS test ticker a suitable Windows wait resolution, then restore it."""
    if sys.platform != 'win32':
        yield
        return
    # Default Windows waits can be rounded to about 16 ms, slower than the
    # 5 ms ticker exercised here. Request 1 ms for this test process only.
    # This is a test-environment prerequisite, not a real-time guarantee.
    # https://learn.microsoft.com/windows/win32/api/timeapi/nf-timeapi-timebeginperiod
    timers = ctypes.WinDLL('winmm')
    timers.timeBeginPeriod.argtypes = [ctypes.c_uint]
    timers.timeBeginPeriod.restype = ctypes.c_uint
    timers.timeEndPeriod.argtypes = [ctypes.c_uint]
    timers.timeEndPeriod.restype = ctypes.c_uint
    assert timers.timeBeginPeriod(1) == 0, 'Windows 1 ms timer request failed'
    try:
        yield
    finally:
        assert timers.timeEndPeriod(1) == 0, 'Windows timer resolution was not restored'


def pytest_configure(config: pytest.Config) -> None:
    """Register the marker that links a test to the requirements it verifies."""
    config.addinivalue_line('markers', 'req(*identifiers): requirements verified by the test')


def load_vector(name: str) -> list:
    """Return the lines of one recording of the real base as (direction, seconds, object)."""
    lines = []
    for raw in (VECTORS / (name + '.jsonl')).read_text(encoding='utf-8').splitlines():
        frame = json.loads(raw)
        clock = frame['t'][11:23]
        seconds = int(clock[0:2]) * 3600 + int(clock[3:5]) * 60 + float(clock[6:])
        try:
            lines.append((frame['dir'], seconds, json.loads(frame['text'])))
        except ValueError:
            lines.append((frame['dir'], seconds, None))
    return lines


@pytest.fixture
def vector():  # noqa: ANN201
    """Give the tests the loader of the recordings."""
    return load_vector
