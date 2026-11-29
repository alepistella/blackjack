# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Check the coverage of the tests against the floors of BJ-SDP-PRC-002.

Reads the Cobertura reports written by the quality gate (coverage_*.xml in
the given folder) and a list of floors. A line of the list is a path and,
optionally, the least percentage of lines and of branches (100 and 100 when
they are not given). A path that ends with a slash is a folder: its files
are counted together. A path of the list that is missing from the reports is
an error as well: a file that was renamed must not leave the list silently.

Usage: coverage_floor.py <folder with coverage_*.xml> <list file>
"""

import glob
import os
import re
import sys
from typing import NamedTuple
import xml.etree.ElementTree as ElementTree

CONDITIONS = re.compile(r'\((\d+)/(\d+)\)')


class Counts(NamedTuple):
    """Lines and branches of one file or folder: covered and total."""

    lines_hit: int = 0
    lines: int = 0
    branches_hit: int = 0
    branches: int = 0

    def plus(self, other: 'Counts') -> 'Counts':
        """Return the sum of two counts."""
        return Counts(*(a + b for a, b in zip(self, other)))

    def line_percent(self) -> float:
        """Return the percentage of the lines that were run."""
        return 100.0 * self.lines_hit / self.lines if self.lines else 100.0

    def branch_percent(self) -> float:
        """Return the percentage of the branches that were taken."""
        return 100.0 * self.branches_hit / self.branches if self.branches else 100.0


class Floor(NamedTuple):
    """One line of the list: a path and its two least percentages."""

    path: str
    lines: float
    branches: float


def read_floors(path: str) -> list[Floor]:
    """Return the floors of the list file, comments and empty lines dropped."""
    floors = []
    with open(path, encoding='utf-8') as handle:
        for raw in handle:
            words = raw.split('#', 1)[0].split()
            if not words:
                continue
            lines = float(words[1]) if len(words) > 1 else 100.0
            branches = float(words[2]) if len(words) > 2 else 100.0
            floors.append(Floor(words[0], lines, branches))
    return floors


def read_reports(folder: str) -> dict[str, Counts]:
    """Return {file path: counts} from every report in the folder."""
    counts: dict[str, Counts] = {}
    for report in sorted(glob.glob(os.path.join(folder, 'coverage_*.xml'))):
        root = ElementTree.parse(report).getroot()
        source = root.findtext('sources/source') or ''
        prefix = os.path.basename(source.rstrip('/'))
        for module in root.iter('class'):
            name = os.path.join(prefix, module.get('filename', ''))
            one = Counts()
            for line in module.iter('line'):
                hit = int(line.get('hits', '0')) > 0
                found = CONDITIONS.search(line.get('condition-coverage', ''))
                taken, total = (int(found.group(1)), int(found.group(2))) if found else (0, 0)
                one = one.plus(Counts(int(hit), 1, taken, total))
            counts[name] = one
    return counts


def check(floors: list[Floor], counts: dict[str, Counts]) -> list[str]:
    """Return the findings: one text per path that is missing or below its floor."""
    findings = []
    for floor in floors:
        if floor.path.endswith('/'):
            parts = [one for name, one in counts.items() if name.startswith(floor.path)]
        else:
            parts = [counts[floor.path]] if floor.path in counts else []
        if not parts:
            findings.append('%s: not in the coverage reports' % floor.path)
            continue
        total = Counts()
        for one in parts:
            total = total.plus(one)
        if total.line_percent() < floor.lines or total.branch_percent() < floor.branches:
            findings.append(
                '%s: lines %.1f %% (floor %.0f), branches %.1f %% (floor %.0f)'
                % (
                    floor.path,
                    total.line_percent(),
                    floor.lines,
                    total.branch_percent(),
                    floor.branches,
                )
            )
        else:
            print(
                'ok  %-52s lines %5.1f %%  branches %5.1f %%'
                % (floor.path, total.line_percent(), total.branch_percent())
            )
    return findings


def main(arguments: list[str]) -> int:
    """Run the check; the exit status is the number of findings."""
    if len(arguments) != 2:
        print(__doc__)
        return 2
    floors = read_floors(arguments[1])
    findings = check(floors, read_reports(arguments[0]))
    for finding in findings:
        print(finding)
    print('coverage floor: %d paths, %d findings' % (len(floors), len(findings)))
    return len(findings)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
