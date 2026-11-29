# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Tests of the first link: channel manager and driver board against the simulator.

Run from the package folder:   python3 -m unittest discover -s test -v
"""

import os
import sys
import time
from typing import Callable
import unittest

import pytest

# Not run on Windows: the serial port is driven through termios, which is POSIX
# only. The file must still be importable there, because a test plugin of ROS 2
# imports every test file while it collects: the two modules that need termios
# are imported on POSIX only, and every test of the file is skipped elsewhere.
POSIX = sys.platform != 'win32'
pytestmark = pytest.mark.skipif(not POSIX, reason='needs a Linux device')

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

from blackjack_base.core.bj_emergency import BjEmergency  # noqa: E402
from blackjack_base.core.bj_log import BjLog  # noqa: E402
from blackjack_base.core.bj_state_machine import BjStateMachine  # noqa: E402
from blackjack_base.core.bj_states import REASON_EMERGENCY  # noqa: E402
from blackjack_base.core.bj_states import REASON_ILLEGAL_TRANSITION  # noqa: E402
from blackjack_base.core.bj_states import ST_EMERGENCY  # noqa: E402
from blackjack_base.core.bj_states import ST_ERROR  # noqa: E402
from blackjack_base.core.bj_states import ST_FAILURE  # noqa: E402
from blackjack_base.core.bj_states import ST_IDLE  # noqa: E402
from blackjack_base.core.bj_states import Ugv02DriverBoardStates  # noqa: E402
from blackjack_base.core.bj_ticker import BjTicker  # noqa: E402
from blackjack_base.machines.ugv02_driver_board import Ugv02DriverBoard  # noqa: E402

if POSIX:
    from blackjack_base.channels.tty_channel_manager import TtyChannelManager  # noqa: E402, I100
    from sim_ugv02_board import SimUgv02Board  # noqa: E402, I100


def run_until(ticker: BjTicker, condition: Callable[[], bool], limit_s: float) -> bool:
    """Run the ticker until a condition holds or the limit expires."""
    deadline = time.monotonic() + limit_s
    ticker.run(until=lambda now: condition() or now > deadline)
    return condition()


class FirstLink(unittest.TestCase):
    """Tests of the driver board machine against a simulated board."""

    def setUp(self) -> None:
        """Create the machines of the test."""
        self.log = BjLog(to_stdout=bool(os.environ.get('BJ_LOG')))
        self.sim = SimUgv02Board(self.log)
        device = self.sim.open()
        self.link = TtyChannelManager(self.log, device, 115200, name='bj/TTY')
        self.board = Ugv02DriverBoard(
            self.log, self.link, name='bj/UGV02', feedback_interval_ms=20
        )
        self.raw = []
        self.link.taps.append(
            lambda direction, frame, user: self.raw.append((direction, frame, user))
        )
        self.emergency = BjEmergency(self.log)
        self.ticker = BjTicker(emergency=self.emergency)
        self.ticker.add(self.sim)
        self.ticker.add(self.link, self.link.wake_fd)
        self.ticker.add(self.board)

    def tearDown(self) -> None:
        """Release the machines of the test."""
        self.board.release()
        self.link.release()

    @pytest.mark.req('BJ-SRS-LNK-005')
    def test_reaches_idle_and_reads_telemetry_by_domain(self) -> None:
        """Reaches idle and reads telemetry by domain."""
        self.assertTrue(
            run_until(
                self.ticker,
                lambda: self.board.state == ST_IDLE and self.board.feedback_frames >= 5,
                3.0,
            )
        )
        self.assertEqual(
            sorted(self.board.telemetry), ['attitude', 'imu', 'motion', 'odometry', 'power']
        )
        self.assertEqual(self.board.telemetry['power'], {'v': 1190})
        self.assertEqual([c['T'] for c in self.sim.received[:3]], [143, 142, 131])
        self.assertEqual(self.board.error_count, 0)

    @pytest.mark.req('BJ-SRS-DRV-007')
    def test_velocity_command_reaches_the_board(self) -> None:
        """Velocity command reaches the board."""
        run_until(self.ticker, lambda: self.board.state == ST_IDLE, 3.0)
        self.assertTrue(self.board.request_velocity(0.1, 0.3))
        self.assertTrue(
            run_until(self.ticker, lambda: any(c.get('T') == 13 for c in self.sim.received), 1.0)
        )
        sent = [c for c in self.sim.received if c.get('T') == 13][0]
        self.assertEqual(sent, {'T': 13, 'X': 0.1, 'Z': 0.3})
        self.assertIn(('TX', b'{"T":13,"X":0.1,"Z":0.3}', 'bj/UGV02'), self.raw)

    @pytest.mark.req('BJ-SRS-DRV-006')
    def test_motion_request_times_out_to_zero_speed(self) -> None:
        """Motion request times out to zero speed."""
        self.board.command_timeout_s = 0.2
        run_until(self.ticker, lambda: self.board.state == ST_IDLE, 3.0)
        self.board.request_velocity(0.1, 0.0)
        self.assertTrue(
            run_until(self.ticker, lambda: {'T': 13, 'X': 0.0, 'Z': 0.0} in self.sim.received, 1.5)
        )

    @pytest.mark.req('BJ-SRS-QLT-003')
    def test_motion_is_a_state(self) -> None:
        """Motion is a state."""
        run_until(self.ticker, lambda: self.board.state == ST_IDLE, 3.0)
        states = set()
        self.board.request_velocity(0.1, 0.0)
        run_until(self.ticker, lambda: states.add(self.board.state) or False, 0.2)
        self.assertIn(Ugv02DriverBoardStates.MOVING, states)
        self.board.request_velocity(0.0, 0.0)
        zero = {'T': 13, 'X': 0.0, 'Z': 0.0}
        self.assertTrue(run_until(self.ticker, lambda: zero in self.sim.received, 1.0))
        self.assertTrue(run_until(self.ticker, lambda: self.board.state == ST_IDLE, 1.0))

    @pytest.mark.req('BJ-SRS-SAF-003', 'BJ-SRS-SAF-007', 'BJ-SRS-SAF-014')
    def test_emergency_stops_the_rover_and_release_restarts_from_init(self) -> None:
        """Emergency stops the rover and release restarts from init."""
        run_until(self.ticker, lambda: self.board.state == ST_IDLE, 3.0)
        self.board.request_velocity(0.2, 0.0)
        self.emergency.request('test', 'operator')
        self.assertTrue(run_until(self.ticker, lambda: {'T': 0} in self.sim.received, 1.0))
        self.assertEqual(self.board.state, ST_EMERGENCY)
        self.assertEqual(self.board.state_reason_id, REASON_EMERGENCY)
        self.assertEqual(self.board.ros_lifecycle(), 'inactive')
        self.assertEqual(self.link.state, ST_IDLE)  # the channel keeps running
        before = len(self.sim.received)
        self.board.request_velocity(0.2, 0.0)
        run_until(self.ticker, lambda: False, 0.7)
        after = self.sim.received[before:]
        self.assertEqual([c for c in after if c.get('T') == 13], [])
        self.assertIn({'T': 0}, after)  # the stop is repeated
        self.emergency.release('test')
        self.assertTrue(run_until(self.ticker, lambda: {'T': 999} in self.sim.received, 1.0))
        self.assertTrue(run_until(self.ticker, lambda: self.board.state == ST_IDLE, 3.0))
        self.assertEqual(self.board.error_count, 0)  # a restart, not an error
        self.assertIn('0 INIT', '\n'.join(self.log.ring))

    @pytest.mark.req('BJ-SRS-ODO-010')
    def test_query_gets_its_reply(self) -> None:
        """Query gets its reply."""
        run_until(self.ticker, lambda: self.board.state == ST_IDLE, 3.0)
        self.board.request_raw({'T': 126}, reply_type=1002)
        self.assertTrue(
            run_until(
                self.ticker, lambda: any(r[1] == {'T': 126} for r in self.board.replies), 1.5
            )
        )
        record = [r for r in self.board.replies if r[1] == {'T': 126}][0]
        self.assertEqual(record[2]['T'], 1002)

    @pytest.mark.req('BJ-SRS-LNK-006', 'BJ-SRS-LNK-012')
    def test_feedback_loss_is_a_lost_link_then_recovers(self) -> None:
        """Feedback loss is a lost link, with the base stopped; it ends when feedback is back."""
        self.board.link_lost_after_s = 0.3
        run_until(self.ticker, lambda: self.board.state == ST_IDLE, 3.0)
        self.sim.mute = True
        self.assertTrue(
            run_until(
                self.ticker, lambda: self.board.state == Ugv02DriverBoardStates.LINK_LOST, 1.5
            )
        )
        self.assertTrue(run_until(self.ticker, lambda: {'T': 0} in self.sim.received, 1.0))
        self.sim.mute = False
        self.assertTrue(run_until(self.ticker, lambda: self.board.state == ST_IDLE, 3.0))
        self.assertEqual(self.board.error_count, 0)


class RetryAndFailure(unittest.TestCase):
    """Tests of the error path, the log format and the placeholder states."""

    @pytest.mark.req('BJ-SRS-QLT-003')
    def test_missing_device_retries_three_times_then_failure(self) -> None:
        """Missing device retries three times then failure."""
        log = BjLog(to_stdout=bool(os.environ.get('BJ_LOG')))
        link = TtyChannelManager(log, '/dev/does-not-exist', 115200, name='bj/TTY')
        link.retry_interval_s = 0.05
        ticker = BjTicker()
        ticker.add(link)
        self.assertTrue(run_until(ticker, lambda: link.state == ST_FAILURE, 3.0))
        self.assertEqual(link.error_count, 4)  # three retries, the fourth error stops the machine
        retries = [line for line in log.ring if 'retry' in line and '-> 0 INIT' in line]
        self.assertEqual(len(retries), 3)
        before = len(log.ring)
        run_until(ticker, lambda: False, 0.2)
        self.assertEqual(link.state, ST_FAILURE)
        self.assertLessEqual(len(log.ring) - before, 1)
        link.reset()
        self.assertEqual(link.error_count, 0)

    @pytest.mark.req('BJ-SRS-LOG-001')
    def test_log_line_format(self) -> None:
        """Log line format."""
        log = BjLog(to_stdout=bool(os.environ.get('BJ_LOG')))
        line = log.write('bj/TTY', '20 IDLE', 'hello\tworld')
        fields = line.split('\t')
        self.assertEqual(len(fields), 4)
        self.assertRegex(fields[0], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$')
        self.assertEqual(fields[1:], ['bj/TTY', '20 IDLE', 'hello world'])

    @pytest.mark.req('BJ-SRS-QLT-003')
    def test_placeholder_state_reports_and_returns_to_idle(self) -> None:
        """Placeholder state reports and returns to idle."""
        log = BjLog(to_stdout=bool(os.environ.get('BJ_LOG')))
        sim = SimUgv02Board(log)
        link = TtyChannelManager(log, sim.open(), 115200, name='bj/TTY')
        ticker = BjTicker()
        ticker.add(sim)
        ticker.add(link, link.wake_fd)
        run_until(ticker, lambda: link.state == ST_IDLE, 2.0)
        link.change_machine_state(50, True)
        run_until(ticker, lambda: link.state == ST_IDLE, 1.0)
        self.assertTrue(
            any('50 FLUSH' in line and 'NOT YET IMPLEMENTED' in line for line in log.ring)
        )
        link.release()


class StatesInOneFile(unittest.TestCase):
    """D-111: state numbers are defined in core/bj_states.py and nowhere else."""

    @pytest.mark.req('BJ-SRS-QLT-005')
    def test_no_state_number_is_defined_outside_bj_states(self) -> None:
        """No state number is defined outside bj states."""
        import re

        root = os.path.join(os.path.dirname(__file__), '..', 'blackjack_base')
        found = []
        for folder, _, files in os.walk(root):
            for name in files:
                if name.endswith('.py') and name != 'bj_states.py':
                    for line in open(os.path.join(folder, name)):
                        if re.match(r'\s*ST_[A-Z_]+\s*=\s*\d+', line):
                            found.append(name + ': ' + line.strip())
        self.assertEqual(found, [])

    @pytest.mark.req('BJ-SRS-QLT-005')
    def test_numbers_follow_the_rules(self) -> None:
        """Numbers follow the rules."""
        from blackjack_base.core import bj_states as st

        for machine in st.ALL_MACHINES:
            values = [
                v
                for k, v in vars(machine).items()
                if k.isupper() and k != 'SKETCH' and isinstance(v, int)
            ]
            self.assertEqual(len(values), len(set(values)), machine.__name__)
            self.assertTrue(
                all(st.ST_SETUP < v < st.ST_FAILURE and v != st.ST_IDLE for v in values),
                machine.__name__,
            )

    @pytest.mark.req('BJ-SRS-QLT-005')
    def test_sketch_header_matches_the_python_file(self) -> None:
        """Sketch header matches the python file."""
        here = os.path.dirname(os.path.abspath(__file__))
        header = os.path.join(
            here, '..', '..', '..', '..', 'apps', 'blackjack-console', 'sketch', 'bj_states.hpp'
        )
        if not os.path.exists(header):
            self.skipTest('sketch folder not beside this package')
        sys.path.insert(0, os.path.join(here, '..', 'tools'))
        import export_states_header

        self.assertEqual(open(header).read(), export_states_header.render())


class ChangeMachineState(unittest.TestCase):
    """R18: one function changes the state; exit and enter actions only when asked."""

    def make(self) -> BjStateMachine:
        """Create a machine that records its exit and enter actions."""

        class Probe(BjStateMachine):
            """Machine that records its exit and enter actions."""

            def __init__(self, log: BjLog) -> None:
                super().__init__('PROBE', log, 0.01)
                self.calls = []

            def on_exit_state(self, state: int) -> None:
                """Record the exit action."""
                self.calls.append(('exit', state))

            def on_enter_state(self, state: int) -> None:
                """Record the enter action."""
                self.calls.append(('enter', state))

        return Probe(BjLog(to_stdout=bool(os.environ.get('BJ_LOG'))))

    @pytest.mark.req('BJ-SRS-QLT-004')
    def test_exit_then_set_then_enter(self) -> None:
        """Exit then set then enter."""
        probe = self.make()
        seen = []
        probe.on_enter_state = lambda state: seen.append(probe.state)
        probe.change_machine_state(ST_IDLE, True)
        self.assertEqual(probe.calls, [('exit', 0)])
        self.assertEqual(seen, [ST_IDLE])  # the new state is stored before the enter action
        self.assertEqual(probe.state, ST_IDLE)

    @pytest.mark.req('BJ-SRS-QLT-004')
    def test_no_actions_when_not_asked(self) -> None:
        """No actions when not asked."""
        probe = self.make()
        probe.change_machine_state(ST_IDLE, False)
        self.assertEqual(probe.calls, [])
        self.assertEqual(probe.state, ST_IDLE)

    @pytest.mark.req('BJ-SRS-QLT-004')
    def test_entered_state_in_is_set_on_every_change(self) -> None:
        """Entered state in is set on every change."""
        probe = self.make()
        probe.loop_manager = lambda now: None  # type: ignore[method-assign]
        probe._now = 12.5
        probe.change_machine_state(ST_IDLE, True)
        self.assertEqual(probe.entered_state_in, 12.5)
        self.assertEqual(probe.in_state_for(14.0), 1.5)

    @pytest.mark.req('BJ-SRS-QLT-003', 'BJ-SRS-LNK-013')
    def test_failure_restarts_from_init_after_its_time(self) -> None:
        """Failure restarts from init after its time."""
        probe = self.make()
        probe.failure_restart_s = 5.0
        probe.error_count = 4
        probe._now = 100.0
        probe.change_machine_state(ST_FAILURE, False)
        probe._state_failure(104.9)
        self.assertEqual(probe.state, ST_FAILURE)
        probe._now = 105.0
        probe._state_failure(105.0)
        self.assertEqual(probe.state, 0)
        self.assertEqual(probe.error_count, 0)

    @pytest.mark.req('BJ-SRS-QLT-004')
    def test_a_transition_outside_the_table_is_refused(self) -> None:
        """A transition outside the table is refused."""
        log = BjLog(to_stdout=False)
        link = TtyChannelManager(log, '/dev/null', 115200, name='bj/TTY')
        link.change_machine_state(30, True)  # INIT may only go to SETUP
        self.assertEqual(link.state, ST_ERROR)
        self.assertEqual(link.error_reason_id, REASON_ILLEGAL_TRANSITION)
        self.assertEqual(link.error_policy().max_retries, 0)
        link.loop_manager(1.0)
        self.assertEqual(link.state, ST_FAILURE)  # a defect of the code: no retry

    @pytest.mark.req('BJ-SRS-QLT-004')
    def test_every_machine_has_its_transition_table(self) -> None:
        """Every machine has its transition table."""
        from blackjack_base.channels.bridge_channel_manager import BridgeChannelManager
        from blackjack_base.channels.stdio_channel_manager import StdioChannelManager
        from blackjack_base.channels.webui_channel_manager import WebUiChannelManager
        from blackjack_base.core import bj_states as st
        from blackjack_base.machines.operator_console import OperatorConsole
        from blackjack_base.machines.ventuno_q_mcu import VentunoQMcu
        from blackjack_base.machines.web_console import WebConsole

        classes = (
            TtyChannelManager, BridgeChannelManager, StdioChannelManager, WebUiChannelManager,
            Ugv02DriverBoard, VentunoQMcu, WebConsole, OperatorConsole,
        )  # fmt: skip
        for cls in classes:
            self.assertIsInstance(cls.TRANSITIONS, dict, cls.__name__)
        for machine in st.ALL_MACHINES:
            declared = {
                v for k, v in vars(machine).items() if k.isupper() and isinstance(v, int)
            } | {st.ST_SETUP, st.ST_IDLE}
            for source, targets in machine.TRANSITIONS.items():
                self.assertIn(source, declared, machine.__name__)
                self.assertTrue(set(targets) <= declared, machine.__name__)

    @pytest.mark.req('BJ-SRS-QLT-004')
    def test_call_and_return(self) -> None:
        """Call and return."""
        probe = self.make()
        probe.change_machine_state(ST_IDLE, False)
        probe.call_machine_state(30, False)
        self.assertEqual(probe.return_state, ST_IDLE)
        probe.return_machine_state(False)
        self.assertEqual(probe.state, ST_IDLE)

    @pytest.mark.req('BJ-SRS-LCM-008')
    def test_ros_lifecycle_correspondence(self) -> None:
        """Ros lifecycle correspondence."""
        from blackjack_base.core.bj_states import ros_lifecycle_state

        expected = {0: 'unconfigured', 10: 'configuring', 15: 'configuring', 20: 'active',
                    50: 'active', 9000: 'inactive', 10000: 'finalized',
                    99999: 'errorprocessing'}  # fmt: skip
        for state, name in expected.items():
            self.assertEqual(ros_lifecycle_state(state), name)

    @pytest.mark.req('BJ-SRS-QLT-004')
    def test_state_is_assigned_in_the_base_class_only(self) -> None:
        """State is assigned in the base class only."""
        import re

        root = os.path.join(os.path.dirname(__file__), '..', 'blackjack_base')
        found = []
        for folder, _, files in os.walk(root):
            for name in files:
                if name.endswith('.py') and name != 'bj_state_machine.py':
                    for line in open(os.path.join(folder, name)):
                        if re.search(r'self\.state\s*=[^=]', line):
                            found.append(name + ': ' + line.strip())
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
