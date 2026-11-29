# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Tests of the console composition with a simulated Bridge, sketch and browser.

Run from the package folder:   python3 -m unittest discover -s test -v
"""

import json
import os
import sys
import time
from typing import Any
from typing import Callable
import unittest

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from blackjack_base.apps.console_app import build  # noqa: E402
from blackjack_base.core.bj_log import BjLog  # noqa: E402
from blackjack_base.core.bj_states import ST_FAILURE  # noqa: E402
from blackjack_base.core.bj_states import ST_IDLE  # noqa: E402


class FakeBridge:
    """Stands for the Router Bridge with the sketch and the rover base behind it."""

    def __init__(self) -> None:
        self.handlers = {}
        self.to_rover = []
        self.animation = 'off'
        self.brightness = 5
        self.emergency = False
        self.alive = 0
        self.speed = 0  # counts per feedback line; the page shows L and R from it
        self.feedback = True
        self._last = 0.0
        self._odl = 0.0

    def provide(self, name: str, handler: Callable[[float], None]) -> None:
        """Register a handler, as the Bridge does."""
        self.handlers[name] = handler

    def unprovide(self, name: str) -> None:
        """Forget a handler, as the Bridge does."""
        self.handlers.pop(name, None)

    def notify(self, name: str, text: str) -> None:
        """Receive a line from Linux, as the sketch does."""
        if name == 'bj_uart_tx':
            self.to_rover.append(json.loads(text))
        elif name == 'bj_mcu_cmd':
            if text.startswith('anim '):
                self.animation = text[5:]
            elif text.startswith('bright '):
                self.brightness = int(text[7:])
            elif text.startswith('emergency '):
                self.emergency = text == 'emergency on'
            elif text == 'alive':
                self.alive += 1
                return  # five times a second: the sketch sends no status for it
            self._status()

    def _status(self) -> None:
        """Send one status line of the sketch to Linux."""
        if 'bj_mcu_status' not in self.handlers:
            return  # nobody provides the method yet: the router drops the line
        self.handlers['bj_mcu_status'](
            json.dumps(
                {
                    'fw': '0.6.0',
                    'up': 1,
                    'em': int(self.emergency),
                    'wd': 0,
                    'wdtrips': 0,
                    'anim': self.animation,
                    'bright': self.brightness,
                    'rx': 0,
                    'tx': 0,
                    'rxdrop': 0,
                    'txdrop': 0,
                }
            )
        )

    def pump(self, now: float) -> None:
        """Produce the feedback and the status lines that are due."""
        if now - self._last >= 0.05:
            self._last = now
            self._status()
            if self.feedback and 'bj_uart_rx' in self.handlers:
                self._odl += self.speed  # whole centimetres, as the board counts them
                self.handlers['bj_uart_rx'](
                    json.dumps(
                        {
                            'T': 1001,
                            'L': 0.19 * self.speed,
                            'R': 0.19 * self.speed,
                            'mx': -30,
                            'my': -317,
                            'mz': 220,
                            'r': 0.0,
                            'p': 0.0,
                            'y': 0.0,
                            'q0': 1.0,
                            'q1': 0.0,
                            'q2': 0.0,
                            'q3': 0.0,
                            'ax': 0,
                            'ay': 0,
                            'az': 8190,
                            'gx': 0,
                            'gy': 0,
                            'gz': 0,
                            'odl': int(self._odl),
                            'odr': int(self._odl),
                            'v': 1210,
                        }
                    )
                )


class FakeUi:
    """Stands for the WebUI brick and the page behind it."""

    def __init__(self) -> None:
        self.handlers = {}
        self.sent = []
        self.connect = None

    def on_message(self, kind: str, handler: Callable[[float], None]) -> None:
        """Register a message handler."""
        self.handlers[kind] = handler

    def on_connect(self, handler: Callable[[float], None]) -> None:
        """Register the connection handler."""
        self.connect = handler

    def on_disconnect(self, handler: Callable[[float], None]) -> None:
        """Register the disconnection handler."""
        pass

    def send_message(self, kind: str, payload: Any) -> None:
        """Keep a message sent to the page."""
        json.dumps(payload)  # must be JSON-compatible
        self.sent.append((kind, payload))

    def last(self, kind: str) -> Any:
        """Return the last message of one kind sent to the page."""
        found = [p for k, p in self.sent if k == kind]
        return found[-1] if found else None


class ConsoleApp(unittest.TestCase):
    """Tests of the console composition against simulations."""

    def setUp(self) -> None:
        """Create the machines of the test."""
        self.bridge = FakeBridge()
        self.ui = FakeUi()
        self.app = build(self.bridge, self.ui, namespace='bj01', log=BjLog(to_stdout=False))

    def run_for(self, seconds: float, condition: Callable[[], bool] = lambda: False) -> bool:
        """Run the ticker for some seconds or until a condition holds."""
        end = time.monotonic() + seconds
        while time.monotonic() < end and not condition():
            self.bridge.pump(time.monotonic())
            self.app['ticker'].step()
        return condition()

    def start(self) -> None:
        """Run until every machine is in IDLE, then connect a page."""
        self.assertTrue(
            self.run_for(
                3.0,
                lambda: (
                    self.app['board'].state == ST_IDLE
                    and self.app['mcu'].state == ST_IDLE
                    and self.app['console'].state == ST_IDLE
                ),
            )
        )
        self.ui.connect('client-1')

    @pytest.mark.req('BJ-SRS-LNK-005', 'BJ-SRS-CON-011', 'BJ-SRS-SAF-008', 'BJ-SRS-SAF-015')
    def test_start_configures_board_and_matrix(self) -> None:
        """Start configures board and matrix."""
        self.start()
        # Until the latch is read from the sketch it is taken as set: the base is
        # stopped first, then the stop is reset and the link is configured.
        self.assertTrue(
            self.run_for(1.0, lambda: any(c['T'] == 131 for c in self.bridge.to_rover))
        )
        kinds = [c['T'] for c in self.bridge.to_rover]
        self.assertEqual(kinds[0], 0)
        self.assertEqual([k for k in kinds if k in (999, 143, 142, 131)][:4], [999, 143, 142, 131])
        self.assertTrue(self.run_for(1.0, lambda: self.bridge.alive >= 3))
        self.assertTrue(self.run_for(1.0, lambda: self.bridge.animation == 'scan'))
        self.assertEqual(self.app['mcu'].status.get('fw'), '0.6.0')

    @pytest.mark.req('BJ-SRS-CON-001', 'BJ-SRS-DIA-001')
    def test_page_gets_state_telemetry_logs_and_raw(self) -> None:
        """Page gets state telemetry logs and raw."""
        self.bridge.speed = 1  # the base travels: the pose must follow
        self.start()
        self.assertTrue(
            self.run_for(
                2.0, lambda: all(self.ui.last(k) for k in ('state', 'telemetry', 'log', 'raw'))
            )
        )
        state = self.ui.last('state')
        self.assertEqual(state['namespace'], 'bj01')
        self.assertEqual(state['mode'], 'DIRECT')
        self.assertEqual(
            sorted(m['name'] for m in state['machines']),
            ['bj01/BRIDGE', 'bj01/CONSOLE', 'bj01/MCU', 'bj01/UGV02', 'bj01/WEBUI'],
        )
        telemetry = self.ui.last('telemetry')
        self.assertEqual(
            sorted(telemetry['domains']), ['attitude', 'imu', 'motion', 'odometry', 'power']
        )
        self.assertGreater(telemetry['pose']['x'], 0.0)
        self.assertAlmostEqual(telemetry['pose']['y'], 0.0, places=6)
        self.assertEqual(len(self.ui.last('log')['lines'][0].split('\t')), 4)
        self.assertIn(self.ui.last('raw')['frames'][0]['dir'], ('RX', 'TX'))

    @pytest.mark.req('BJ-SRS-CON-001')
    def test_commands_from_the_page(self) -> None:
        """Commands from the page."""
        self.start()
        self.ui.handlers['velocity']('client-1', {'x': 0.1, 'z': -0.2})
        self.assertTrue(
            self.run_for(1.0, lambda: {'T': 13, 'X': 0.1, 'Z': -0.2} in self.bridge.to_rover)
        )
        self.ui.handlers['raw']('client-1', {'json': '{"T":132,"IO4":255,"IO5":0}'})
        self.assertTrue(
            self.run_for(1.0, lambda: {'T': 132, 'IO4': 255, 'IO5': 0} in self.bridge.to_rover)
        )
        self.ui.handlers['estop']('client-1', {})
        self.assertTrue(self.run_for(1.0, lambda: {'T': 0} in self.bridge.to_rover))
        self.ui.handlers['anim']('client-1', {'name': 'rain'})
        self.assertTrue(self.run_for(1.0, lambda: self.bridge.animation == 'rain'))
        self.ui.handlers['bright']('client-1', {'level': 2})
        self.assertTrue(self.run_for(1.0, lambda: self.bridge.brightness == 2))
        self.ui.handlers['raw']('client-1', {'json': 'not json'})
        self.assertTrue(
            self.run_for(
                1.0,
                lambda: any(
                    'rejected' in line
                    for p in [x for k, x in self.ui.sent if k == 'log']
                    for line in p['lines']
                ),
            )
        )

    @pytest.mark.req('BJ-SRS-LOG-005')
    def test_sketch_log_lines_enter_the_application_log(self) -> None:
        """Sketch log lines enter the application log."""
        self.start()
        self.bridge.handlers['bj_mcu_status'](
            json.dumps(
                {
                    'log': 'calling Bridge.begin(), library call that waits for the router',
                    'mod': 'MAIN',
                    'st': 0,
                    'ms': 412,
                }
            )
        )
        self.assertTrue(
            self.run_for(
                1.5,
                lambda: any(
                    'bj01/SKETCH-MAIN\t0\tcalling Bridge.begin()' in line
                    for p in [x for k, x in self.ui.sent if k == 'log']
                    for line in p['lines']
                ),
            )
        )
        self.assertEqual(self.app['mcu'].status.get('fw'), '0.6.0')

    @pytest.mark.req('BJ-SRS-CON-001')
    def test_restart_brings_a_failed_machine_back(self) -> None:
        """Restart brings a failed machine back."""
        self.start()
        board = self.app['board']
        board.failure_restart_s = None  # stay in FAILURE until the operator acts
        board.error_count = 99
        board.fail('failure forced by the test')
        self.assertTrue(self.run_for(1.0, lambda: board.state == ST_FAILURE))
        self.ui.handlers['restart']('client-1', {})
        self.assertTrue(self.run_for(3.0, lambda: board.state == ST_IDLE))

    @pytest.mark.req('BJ-SRS-CON-011', 'BJ-SRS-SAF-022', 'BJ-SRS-SAF-004')
    def test_emergency_from_the_page_reaches_rover_and_sketch(self) -> None:
        """Emergency from the page reaches rover and sketch."""
        self.start()
        self.ui.handlers['estop']('client-1', {})
        self.assertTrue(self.run_for(1.0, lambda: {'T': 0} in self.bridge.to_rover))
        self.assertTrue(self.run_for(1.0, lambda: self.bridge.emergency))
        self.assertTrue(self.run_for(1.5, lambda: (self.ui.last('state') or {}).get('emergency')))
        states = {m['name']: m for m in self.ui.last('state')['machines']}
        self.assertEqual(states['bj01/UGV02']['lifecycle'], 'inactive')
        self.assertEqual(states['bj01/BRIDGE']['lifecycle'], 'active')
        self.ui.handlers['reset']('client-1', {})
        self.assertTrue(self.run_for(1.0, lambda: {'T': 999} in self.bridge.to_rover))
        self.assertTrue(self.run_for(1.0, lambda: not self.bridge.emergency))
        self.assertTrue(self.run_for(3.0, lambda: self.app['board'].state == ST_IDLE))

    @pytest.mark.req('BJ-SRS-CON-001', 'BJ-SRS-CON-005', 'BJ-SRS-CON-010', 'BJ-SRS-LNK-003')
    def test_mode_ros_leaves_the_link_and_mode_direct_takes_it_again(self) -> None:
        """Refused while the rover moves; at rest: zero speed, methods given back; and back."""
        self.start()
        self.bridge.speed = 1  # the base reports motion
        self.assertTrue(
            self.run_for(1.0, lambda: self.app['board'].telemetry.get('motion', {}).get('L'))
        )
        self.ui.handlers['mode']('client-1', {'mode': 'ROS'})
        self.assertTrue(
            self.run_for(
                1.5, lambda: 'not at rest' in (self.ui.last('state') or {}).get('mode_message', '')
            )
        )
        self.assertEqual(self.ui.last('state')['mode'], 'DIRECT')
        self.bridge.speed = 0
        self.assertTrue(
            self.run_for(1.0, lambda: not self.app['board'].telemetry.get('motion', {}).get('L'))
        )
        self.ui.handlers['mode']('client-1', {'mode': 'ROS'})
        self.assertTrue(
            self.run_for(3.0, lambda: (self.ui.last('state') or {}).get('mode') == 'ROS')
        )
        velocity = [c for c in self.bridge.to_rover if c['T'] == 13]
        self.assertEqual(velocity[-1], {'T': 13, 'X': 0.0, 'Z': 0.0})
        self.assertEqual(self.bridge.handlers, {})
        sent = len(self.bridge.to_rover)
        alive = self.bridge.alive
        self.run_for(0.5)
        self.assertEqual((len(self.bridge.to_rover), self.bridge.alive), (sent, alive))
        self.ui.handlers['mode']('client-1', {'mode': 'sideways'})
        self.assertTrue(
            self.run_for(
                1.5, lambda: 'not one of' in (self.ui.last('state') or {}).get('mode_message', '')
            )
        )
        self.ui.handlers['mode']('client-1', {'mode': 'direct'})
        self.assertTrue(self.run_for(6.0, lambda: self.app['board'].state == ST_IDLE))
        self.assertEqual(sorted(self.bridge.handlers), ['bj_mcu_status', 'bj_uart_rx'])
        self.assertEqual(self.ui.last('state')['mode'], 'DIRECT')

    @pytest.mark.req('BJ-SRS-CON-001', 'BJ-SRS-LNK-002')
    def test_started_in_mode_ros_the_application_does_not_take_the_link(self) -> None:
        """Nothing is asked to the router until the page asks for mode DIRECT."""
        self.app = build(
            self.bridge, self.ui, namespace='bj01', log=BjLog(to_stdout=False), start_mode='ROS'
        )
        self.run_for(1.0)
        self.assertEqual(self.bridge.handlers, {})
        self.assertEqual(self.bridge.to_rover, [])
        self.ui.connect('client-1')
        self.assertTrue(
            self.run_for(1.5, lambda: (self.ui.last('state') or {}).get('mode') == 'ROS')
        )
        self.ui.handlers['mode']('client-1', {'mode': 'DIRECT'})
        self.assertTrue(self.run_for(6.0, lambda: self.app['board'].state == ST_IDLE))

    @pytest.mark.req('BJ-SRS-SAF-013')
    def test_namespace_change_renames_the_modules(self) -> None:
        """Namespace change renames the modules."""
        self.start()
        self.ui.handlers['namespace']('client-1', {'name': 'bj02'})
        self.assertTrue(
            self.run_for(1.5, lambda: (self.ui.last('state') or {}).get('namespace') == 'bj02')
        )
        self.assertTrue(
            all(m['name'].startswith('bj02/') for m in self.ui.last('state')['machines'])
        )


if __name__ == '__main__':
    unittest.main()
