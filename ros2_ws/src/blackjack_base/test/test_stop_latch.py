# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the Linux copy of the stop latch and of the machine of the microcontroller."""

import json

import pytest

from blackjack_base.core.bj_emergency import BjEmergency
from blackjack_base.core.bj_log import BjLog
from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.machines.ventuno_q_mcu import VentunoQMcu
from driver_rig import FakeChannel

STEP_S = 0.02


class McuRig:
    """The machine of the microcontroller with a simulated sketch and clock."""

    def __init__(self) -> None:
        self.log = BjLog(to_stdout=False)
        self.topic = FakeChannel('MCU-LINK')
        self.emergency = BjEmergency(self.log, follows_sketch=True)
        self.mcu = VentunoQMcu(self.log, self.topic, start_animation='')
        self.mcu.emergency = self.emergency
        self.now = 50.0
        self.sketch_alive = True
        self.sketch_latch = False
        self.sketch_obeys = True
        self.status_period_s = 0.4
        self.commands: list[str] = []
        self._next_status = self.now

    def status(self) -> dict:
        """Return the status line of the sketch."""
        return {
            'fw': '0.6.0', 'up': int(self.now), 'anim': 'scan', 'bright': 5, 'rx': 10,
            'rxb': 900, 'tx': 4, 'rxdrop': 1, 'txdrop': 2, 'em': int(self.sketch_latch),
            'wd': 0, 'wdtrips': 3, 'notrel': 7, 'limited': 1, 'mto': 0, 'rejected': 0,
            'uart': 20, 'matrix': 20, 'bridge': 20,
        }  # fmt: skip

    def deliver(self, line: dict) -> None:
        """Give the machine one line as if it came from the sketch."""
        for user in self.topic.users:
            user.deliver(json.dumps(line).encode('utf-8'))

    def step(self) -> None:
        """Move the clock by one period, play the sketch, run the machine once."""
        self.now += STEP_S
        if self.sketch_alive and self.now >= self._next_status:
            self._next_status = self.now + self.status_period_s
            self.deliver(self.status())
        self.mcu.loop_manager(self.now)
        for user in self.topic.users:
            while user.tx:
                text = user.tx.popleft().decode('ascii')
                self.commands.append(text)
                if self.sketch_obeys and text.startswith('emergency '):
                    self.sketch_latch = text == 'emergency on'
                    self._next_status = self.now  # the sketch answers with a status at once

    def run(self, seconds: float) -> None:
        """Run for some simulated seconds."""
        for _ in range(round(seconds / STEP_S)):
            self.step()

    def start(self) -> None:
        """Bring the machine to IDLE."""
        for _ in range(1000):
            if self.mcu.state == ST_IDLE:
                break
            self.step()
        assert self.mcu.state == ST_IDLE, self.mcu.state_text()
        self.run(0.1)


# ---------------------------------------------------------------- the flag alone


@pytest.mark.req('BJ-SRS-SAF-015')
def test_the_copy_of_the_latch_is_set_until_it_is_read_from_the_sketch() -> None:
    """Unknown is taken as set; the first status of the sketch decides."""
    emergency = BjEmergency(BjLog(to_stdout=False), follows_sketch=True)
    assert emergency.active
    emergency.sketch_reports(False)
    assert not emergency.active
    emergency.sketch_reports(None)  # the status became too old
    assert emergency.active
    emergency.sketch_reports(True)
    assert emergency.active
    emergency.sketch_reports(False)
    assert not emergency.active


@pytest.mark.req('BJ-SRS-SAF-001', 'BJ-SRS-SAF-006')
def test_a_request_holds_at_once_and_a_release_waits_for_the_sketch() -> None:
    """The local copy is set without waiting; it is cleared only by the sketch."""
    emergency = BjEmergency(BjLog(to_stdout=False), follows_sketch=True)
    emergency.sketch_reports(False)
    emergency.request('test', 'asked')
    assert emergency.active and list(emergency.orders) == ['on']
    emergency.sketch_reports(False)  # a status older than the order
    assert emergency.active
    emergency.sketch_reports(True)
    emergency.release('test')
    assert list(emergency.orders) == ['on', 'off']
    assert emergency.active  # the sketch has not released yet
    emergency.sketch_reports(False)
    assert not emergency.active
    assert emergency.count == 1


@pytest.mark.req('BJ-SRS-SAF-001')
def test_a_latch_set_in_the_sketch_is_not_cleared_by_a_start_of_linux() -> None:
    """A new process reads the latch as set and sends no release by itself."""
    emergency = BjEmergency(BjLog(to_stdout=False), follows_sketch=True)
    emergency.sketch_reports(True)
    assert emergency.active
    assert list(emergency.orders) == []


@pytest.mark.req('BJ-SRS-SAF-006')
def test_without_a_sketch_the_flag_is_local() -> None:
    """The bench application with a serial port has no sketch: request and release act."""
    emergency = BjEmergency(BjLog(to_stdout=False))
    assert not emergency.active
    emergency.request('test', 'asked')
    assert emergency.active
    emergency.release('test')
    assert not emergency.active


# ---------------------------------------------------------------- with the machine


@pytest.mark.req('BJ-SRS-SAF-015', 'BJ-SRS-DIA-005')
def test_the_machine_reads_the_latch_and_the_counters_from_the_status() -> None:
    """Latch clear in the status: the copy is cleared. The status is kept whole."""
    rig = McuRig()
    assert rig.emergency.active
    rig.start()
    assert not rig.emergency.active
    assert rig.mcu.status['fw'] == '0.6.0'
    assert rig.mcu.status['wdtrips'] == 3 and rig.mcu.status['notrel'] == 7
    seen = []
    rig.mcu.listeners.append(lambda kind, payload: seen.append(kind))
    rig.run(1.0)
    assert seen.count('mcu') >= 2


@pytest.mark.req('BJ-SRS-SAF-015')
def test_a_status_older_than_one_second_sets_the_copy() -> None:
    """A silent sketch is an unknown latch: set within 1.0 s, cleared when it is back."""
    rig = McuRig()
    rig.start()
    rig.run(2.0)
    assert not rig.emergency.active  # a status every 0.4 s never gets 1.0 s old
    rig.sketch_alive = False
    silent_from = rig.now
    while not rig.emergency.active and rig.now - silent_from < 3.0:
        rig.step()
    assert 0.6 <= rig.now - silent_from <= 1.1
    rig.sketch_alive = True
    rig._next_status = rig.now
    rig.run(0.1)
    assert not rig.emergency.active


@pytest.mark.req('BJ-SRS-SAF-022', 'BJ-SRS-SAF-006')
def test_request_and_release_reach_the_sketch_as_orders() -> None:
    """One order per request, in the order they were given."""
    rig = McuRig()
    rig.start()
    rig.commands.clear()
    rig.emergency.request('test', 'asked')
    rig.run(0.3)
    assert rig.commands == ['emergency on']
    assert rig.sketch_latch and rig.emergency.active
    rig.emergency.release('test')
    rig.run(0.3)
    assert rig.commands == ['emergency on', 'emergency off']
    assert not rig.emergency.active


@pytest.mark.req('BJ-SRS-SAF-006')
def test_a_release_that_the_sketch_does_not_obey_releases_nothing() -> None:
    """The copy follows the sketch, not the order that was sent."""
    rig = McuRig()
    rig.start()
    rig.emergency.request('test', 'asked')
    rig.run(0.3)
    rig.sketch_obeys = False
    rig.emergency.release('test')
    rig.run(2.0)
    assert rig.emergency.active


@pytest.mark.req('BJ-SRS-SAF-015')
def test_a_sketch_with_no_latch_in_its_status_leaves_the_copy_set() -> None:
    """A firmware before 0.6.0 does not tell the latch: motion stays refused."""
    rig = McuRig()
    old = rig.status()
    del old['em']
    rig.status = lambda: old  # type: ignore[method-assign]
    rig.start()
    rig.run(1.0)
    assert rig.emergency.active
    assert sum(1 for line in rig.log.ring if 'no stop latch in the status' in line) == 1


@pytest.mark.req('BJ-SRS-LOG-005')
def test_a_log_line_of_the_sketch_is_given_with_its_fields() -> None:
    """Module, state, message and the clock of the sketch stay apart."""
    rig = McuRig()
    rig.start()
    seen = []
    rig.mcu.listeners.append(
        lambda kind, payload: seen.append(payload) if kind == 'sketch_log' else None
    )
    rig.deliver({'log': 'watchdog tripped', 'mod': 'BRIDGE', 'st': 20, 'ms': 4120})
    rig.step()
    assert seen == [
        {'module': 'SKETCH-BRIDGE', 'state': 20, 'message': 'watchdog tripped', 'uptime_ms': 4120}
    ]
    assert any('SKETCH-BRIDGE\t20\twatchdog tripped' in line for line in rig.log.ring)


@pytest.mark.req('BJ-SRS-MCU-001', 'BJ-SRS-MCU-002')
def test_animation_and_brightness_are_checked_and_sent() -> None:
    """A name out of the list and a level out of 0 to 7 are refused."""
    rig = McuRig()
    rig.start()
    rig.commands.clear()
    assert rig.mcu.request_animation('rain')
    assert rig.mcu.request_brightness(7)
    assert not rig.mcu.request_animation('disco')
    assert not rig.mcu.request_brightness(8)
    rig.run(0.3)
    assert rig.commands == ['anim rain', 'bright 7']


@pytest.mark.req('BJ-SRS-QLT-003', 'BJ-SRS-SAF-015')
def test_a_sketch_that_starts_late_is_found_without_an_operator() -> None:
    """Seen on the bench of 28 Nov 2026: no sketch at the start must not be the end."""
    rig = McuRig()
    rig.sketch_alive = False
    rig.run(40.0)  # three retries, FAILURE, restart, and again
    assert rig.emergency.active
    assert any('10000 FAILURE' in line for line in rig.log.ring)
    rig.sketch_alive = True
    rig._next_status = rig.now
    rig.run(12.0)
    assert rig.mcu.state == ST_IDLE and not rig.emergency.active
