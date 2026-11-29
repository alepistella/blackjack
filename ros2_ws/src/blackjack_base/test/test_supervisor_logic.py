# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the rule of the supervisor, with simulated nodes and clock."""

import pytest

from blackjack_base.ros.supervisor_logic import LOCKOUT
from blackjack_base.ros.supervisor_logic import RELEASED
from blackjack_base.ros.supervisor_logic import Request
from blackjack_base.ros.supervisor_logic import RUN
from blackjack_base.ros.supervisor_logic import Supervisor

AFTER = {'configure': 'inactive', 'activate': 'active', 'deactivate': 'inactive'}


class Nodes:
    """Two managed nodes that obey, and a clock."""

    def __init__(self) -> None:
        self.supervisor = Supervisor()
        self.states: dict[str, str | None] = {'mcu': 'unconfigured', 'base_driver': 'unconfigured'}
        self.now = 0.0
        self.asked: list[Request] = []
        self.obey = True

    def run(self, seconds: float) -> None:
        """Run the supervisor every 0.5 s; the nodes do what is asked at once."""
        for _ in range(round(seconds / 0.5)):
            self.now += 0.5
            request = self.supervisor.step(self.now, self.states)
            if request is not None:
                self.asked.append(request)
                if self.obey:
                    self.states[request.node] = AFTER[request.transition]
                    self.supervisor.result(request, True)


@pytest.mark.req('BJ-SRS-LCM-003')
def test_the_nodes_are_brought_to_active_in_their_order() -> None:
    """Node mcu first, base_driver after it, with no action of an operator."""
    nodes = Nodes()
    nodes.run(3.0)
    assert nodes.asked == [
        Request('mcu', 'configure'),
        Request('mcu', 'activate'),
        Request('base_driver', 'configure'),
        Request('base_driver', 'activate'),
    ]
    assert nodes.supervisor.operational(nodes.states)
    nodes.run(5.0)
    assert len(nodes.asked) == 4


@pytest.mark.req('BJ-SRS-LCM-003')
def test_a_node_that_is_not_there_yet_holds_the_ones_after_it() -> None:
    """Unknown state: nothing is asked to it, and the driver waits for mcu."""
    nodes = Nodes()
    nodes.states['mcu'] = None
    nodes.run(3.0)
    assert nodes.asked == []
    nodes.states['mcu'] = 'unconfigured'
    nodes.run(3.0)
    assert nodes.supervisor.operational(nodes.states)


@pytest.mark.req('BJ-SRS-LCM-004')
def test_a_node_that_leaves_active_is_brought_back_three_times_then_lockout() -> None:
    """The fourth leave in 60 s stops the attempts until an operator acts."""
    nodes = Nodes()
    nodes.run(3.0)
    for _ in range(3):
        nodes.states['base_driver'] = 'inactive'  # it left by itself
        nodes.run(2.0)
        assert nodes.states['base_driver'] == 'active'
    assert nodes.supervisor.mode == RUN
    nodes.states['base_driver'] = 'unconfigured'
    asked = len(nodes.asked)
    nodes.run(10.0)
    assert nodes.supervisor.mode == LOCKOUT
    assert 'base_driver left the active state 4 times' in nodes.supervisor.lockout_reason
    assert len(nodes.asked) == asked
    assert not nodes.supervisor.operational(nodes.states)
    nodes.supervisor.release_link()
    nodes.supervisor.take_link()
    assert nodes.supervisor.mode == LOCKOUT  # only a restart releases it


@pytest.mark.req('BJ-SRS-LCM-004')
def test_leaves_far_apart_in_time_do_not_lock() -> None:
    """Four leaves, one every 30 s: never more than three inside 60 s."""
    nodes = Nodes()
    nodes.run(3.0)
    for _ in range(4):
        nodes.states['mcu'] = 'inactive'
        nodes.run(30.0)
    assert nodes.supervisor.mode == RUN and nodes.supervisor.operational(nodes.states)


@pytest.mark.req('BJ-SRS-LCM-007')
def test_a_restart_releases_the_lockout_and_cycles_the_nodes() -> None:
    """Every node goes through inactive, so that its machines restart from INIT."""
    nodes = Nodes()
    nodes.run(3.0)
    for _ in range(4):
        nodes.states['base_driver'] = 'inactive'
        nodes.run(2.0)
    assert nodes.supervisor.mode == LOCKOUT
    nodes.states['base_driver'] = 'active'  # as if it had come back meanwhile
    nodes.asked.clear()
    nodes.supervisor.restart()
    nodes.run(4.0)
    assert nodes.asked == [
        Request('base_driver', 'deactivate'),
        Request('mcu', 'deactivate'),
        Request('mcu', 'activate'),
        Request('base_driver', 'activate'),
    ]
    assert nodes.supervisor.mode == RUN and nodes.supervisor.operational(nodes.states)
    assert nodes.supervisor.restarts == []


@pytest.mark.req('BJ-SRS-LCM-012')
def test_release_and_take_of_the_link() -> None:
    """Released: driver first, then mcu, and they stay inactive. Taken: active again."""
    nodes = Nodes()
    nodes.run(3.0)
    nodes.asked.clear()
    nodes.supervisor.release_link()
    nodes.run(10.0)
    assert nodes.asked == [Request('base_driver', 'deactivate'), Request('mcu', 'deactivate')]
    assert nodes.supervisor.mode == RELEASED
    assert set(nodes.states.values()) == {'inactive'}
    assert nodes.supervisor.restarts == []  # asked leaves are not counted
    nodes.supervisor.take_link()
    nodes.run(3.0)
    assert nodes.supervisor.operational(nodes.states)


@pytest.mark.req('BJ-SRS-LCM-003')
def test_a_transition_with_no_result_is_asked_again_after_its_time() -> None:
    """One transition in flight at a time; a lost one does not stop the supervisor."""
    nodes = Nodes()
    nodes.obey = False
    nodes.run(4.0)
    assert nodes.asked == [Request('mcu', 'configure')]
    nodes.run(2.0)
    assert nodes.asked == [Request('mcu', 'configure')] * 2
    nodes.supervisor.result(Request('base_driver', 'activate'), True)  # not the one in flight
    nodes.obey = True
    nodes.run(8.0)
    assert nodes.supervisor.operational(nodes.states)


@pytest.mark.req('BJ-SRS-LCM-012', 'BJ-SRS-LNK-002')
def test_started_released_the_supervisor_waits_for_take_link() -> None:
    """Nothing is asked to the nodes until the link is handed over."""
    nodes = Nodes()
    nodes.supervisor = Supervisor(start_released=True)
    nodes.run(10.0)
    assert nodes.asked == [] and nodes.supervisor.mode == RELEASED
    nodes.supervisor.take_link()
    nodes.run(3.0)
    assert nodes.supervisor.operational(nodes.states)
