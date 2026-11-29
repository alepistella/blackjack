# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the lamp machine of the board, with a plain file as the LED."""

import os
import sys

import pytest

from blackjack_base.core.bj_emergency import BjEmergency
from blackjack_base.core.bj_log import BjLog
from blackjack_base.core.bj_states import BoardLampStates as S  # noqa: N814
from blackjack_base.core.bj_states import ST_IDLE
from blackjack_base.machines.board_lamp import BoardLamp

# Not run on Windows: the lamp of the board is a file of sysfs opened without blocking: Linux only.
pytestmark = pytest.mark.skipif(sys.platform == 'win32', reason='needs a Linux device')


class LampRig:
    """A lamp machine on a file, run every 20 ms."""

    def __init__(self, tmp_path: object, **values: object) -> None:
        self.path = os.path.join(str(tmp_path), 'brightness')
        with open(self.path, 'w') as handle:
            handle.write('0')
        self.log = BjLog(to_stdout=False)
        self.lamp = BoardLamp(self.log, 'test/LAMP', self.path, **values)
        self.now = 0.0

    def lit(self) -> bool:
        """Return True when the file says the lamp is on."""
        with open(self.path) as handle:
            return handle.read().strip() == '255'

    def run(self, seconds: float) -> list[bool]:
        """Run the machine and return what the file said after every pass."""
        seen = []
        for _ in range(round(seconds / 0.02)):
            self.now += 0.02
            self.lamp.loop_manager(self.now)
            seen.append(self.lit())
        return seen


def flashes_in(seen: list[bool]) -> int:
    """Count the times the lamp went from off to on."""
    return sum(1 for before, after in zip([False] + seen, seen) if after and not before)


@pytest.mark.req('BJ-SRS-PAD-016')
def test_a_request_gives_the_flashes_and_the_lamp_ends_off(tmp_path: object) -> None:
    """Five flashes of half a second, then IDLE with the lamp off."""
    rig = LampRig(tmp_path)
    assert flashes_in(rig.run(1.0)) == 0 and rig.lamp.state == ST_IDLE
    rig.lamp.request_flashes()
    seen = rig.run(6.0)
    assert flashes_in(seen) == 5 and not seen[-1]
    assert 0.44 <= seen.count(True) * 0.02 / 5 <= 0.56
    assert rig.lamp.state == ST_IDLE and not rig.lamp.lit


@pytest.mark.req('BJ-SRS-PAD-016')
def test_a_request_while_flashing_starts_the_flashes_again(tmp_path: object) -> None:
    """Two flashes done, asked again: five more follow."""
    rig = LampRig(tmp_path)
    rig.lamp.request_flashes()
    first = rig.run(1.7)
    rig.lamp.request_flashes()
    assert flashes_in(first) == 2 and rig.lamp.state == S.LAMP_OFF
    assert flashes_in([first[-1]] + rig.run(6.0)) == 5
    rig.lamp.request_flashes()
    rig.run(0.2)
    rig.lamp.request_flashes()  # asked again while lit: five more after this one
    assert rig.lamp.state == S.LAMP_ON
    assert flashes_in(rig.run(8.0)) == 6  # the one in course and five more


@pytest.mark.req('BJ-SRS-PAD-016')
def test_a_cancel_ends_the_flashes_in_either_half(tmp_path: object) -> None:
    """Cancelled while lit and while dark: the lamp goes off and stays off."""
    rig = LampRig(tmp_path)
    rig.lamp.request_flashes()
    rig.run(0.2)
    assert rig.lamp.state == S.LAMP_ON
    rig.lamp.cancel()
    assert flashes_in(rig.run(2.0)) == 0 and rig.lamp.state == ST_IDLE
    rig.lamp.request_flashes()
    rig.run(0.7)
    assert rig.lamp.state == S.LAMP_OFF
    rig.lamp.cancel()
    assert flashes_in(rig.run(2.0)) == 0 and rig.lamp.state == ST_IDLE
    rig.lamp.cancel()  # nothing to cancel: still off
    assert flashes_in(rig.run(0.5)) == 0


@pytest.mark.req('BJ-SRS-PAD-016', 'BJ-SRS-PAD-017')
def test_the_lamp_flashes_also_during_the_stop_latch(tmp_path: object) -> None:
    """A refusal during an emergency must be seen: the lamp does not stop on it."""
    rig = LampRig(tmp_path)
    rig.lamp.emergency = BjEmergency(rig.log)
    rig.lamp.emergency.request('test', 'test')
    rig.run(0.2)
    rig.lamp.request_flashes()
    assert flashes_in(rig.run(6.0)) == 5


@pytest.mark.req('BJ-SRS-PAD-016')
def test_a_lamp_without_a_file_or_with_one_that_fails_keeps_the_times(tmp_path: object) -> None:
    """No path, or a path that cannot be written: no error, the machine still runs."""
    log = BjLog(to_stdout=False)
    for path in ('', '/no/such/lamp/brightness'):
        lamp = BoardLamp(log, 'test/LAMP', path)
        lamp.request_flashes()
        now = 0.0
        for _ in range(300):
            now += 0.02
            lamp.loop_manager(now)
        assert lamp.state == ST_IDLE and lamp.path == ''
    assert any('cannot be written' in line for line in log.ring)


@pytest.mark.req('BJ-SRS-PAD-016', 'BJ-SRS-QLT-002')
def test_a_log_line_comes_before_every_write_and_a_stop_leaves_the_lamp_off(
    tmp_path: object,
) -> None:
    """The write may take time in the driver of the LED: it is announced. Stop: lamp off."""
    rig = LampRig(tmp_path, flashes=1)
    rig.lamp.request_flashes()
    rig.run(0.2)
    assert rig.lit() and any('lamp on: writing' in line for line in rig.log.ring)
    rig.lamp.release()
    assert not rig.lit() and any('lamp off: writing' in line for line in rig.log.ring)
    rig.lamp.release()  # already off: nothing written
    with pytest.raises(ValueError):
        BoardLamp(rig.log, 'test/LAMP', '', flashes=0)
    with pytest.raises(ValueError):
        BoardLamp(rig.log, 'test/LAMP', '', half_period_s=0.0)
