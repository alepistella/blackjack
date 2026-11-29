# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the coverage floor tool."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import coverage_floor  # noqa: E402, I100

pytestmark = pytest.mark.req('BJ-SDP-PRC-002')

REPORT = """<?xml version="1.0" ?>
<coverage><sources><source>/work/src/pkg/pkg</source></sources><packages><package><classes>
<class filename="models/full.py"><lines>
<line number="1" hits="1"/>
<line number="2" hits="3" branch="true" condition-coverage="100% (2/2)"/>
</lines></class>
<class filename="models/half.py"><lines>
<line number="1" hits="1"/><line number="2" hits="0"/>
<line number="3" hits="1" branch="true" condition-coverage="50% (1/2)"/><line number="4" hits="1"/>
</lines></class>
</classes></package></packages></coverage>
"""


def write(tmp_path: pathlib.Path, floors: str) -> tuple[str, str]:
    """Write one report and one list of floors; return the two paths."""
    (tmp_path / 'coverage_pkg.xml').write_text(REPORT, encoding='utf-8')
    (tmp_path / 'floors.txt').write_text(floors, encoding='utf-8')
    return str(tmp_path), str(tmp_path / 'floors.txt')


def test_a_file_fully_covered_passes(tmp_path: pathlib.Path) -> None:
    """Lines and branches at 100 % give no finding."""
    assert coverage_floor.main(list(write(tmp_path, 'pkg/models/full.py\n'))) == 0


def test_a_file_below_its_floor_is_a_finding(tmp_path: pathlib.Path) -> None:
    """The default floor is 100 % of lines and of branches."""
    assert coverage_floor.main(list(write(tmp_path, '# list\npkg/models/half.py\n'))) == 1


def test_a_folder_is_counted_as_a_whole(tmp_path: pathlib.Path) -> None:
    """Five lines of six and three branches of four: 83 % and 75 %."""
    assert coverage_floor.main(list(write(tmp_path, 'pkg/models/ 80 75  # note\n'))) == 0
    assert coverage_floor.main(list(write(tmp_path, 'pkg/models/ 90 75\n'))) == 1
    assert coverage_floor.main(list(write(tmp_path, 'pkg/models/ 80 80\n'))) == 1


def test_a_path_missing_from_the_reports_is_a_finding(tmp_path: pathlib.Path) -> None:
    """A file renamed or removed does not leave the list silently."""
    assert coverage_floor.main(list(write(tmp_path, 'pkg/models/gone.py\npkg/other/\n'))) == 2


def test_the_tool_explains_itself_without_arguments() -> None:
    """Called with the wrong number of arguments it prints its usage."""
    assert coverage_floor.main([]) == 2
