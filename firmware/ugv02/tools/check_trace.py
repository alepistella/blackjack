#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Check the traceability of the firmware documents.

Reads BJ-FRS-001 (requirements, their parents and methods), BJ-FHA-001
(hazards and the requirements that answer them) and BJ-FTP-001 (host tests,
bench procedures, inspections). Prints the matrix requirement to verification
and returns 1 when a rule of BJ-FTP-001 chapter 3 is broken.

Usage: check_trace.py [folder of the documents]
"""

import pathlib
import re
import sys

GROUPS = 'CMP SAF EXT SPD CAP PWR TIM SER DSP DIA BLD'.split()
SHORT = re.compile(r'\b(%s)-(\d{3})\b' % '|'.join(GROUPS))


def expand(text: str) -> set:
    """Return the requirements named in a cell, ranges "X-001 to X-004" included."""
    found = set()
    for group, first, last in re.findall(r'\b([A-Z]{3})-(\d{3}) to (?:[A-Z]{3}-)?(\d{3})\b', text):
        if group in GROUPS:
            found |= {'%s-%03d' % (group, n) for n in range(int(first), int(last) + 1)}
    found |= {'%s-%s' % pair for pair in SHORT.findall(text)}
    return found


def rows(text: str, first_cell: str) -> list:
    """Return the cells of every table row whose first cell matches the pattern."""
    result = []
    for line in text.splitlines():
        if not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        if re.fullmatch(first_cell, cells[0]):
            result.append(cells)
    return result


def main() -> int:
    root = (
        pathlib.Path(sys.argv[1])
        if len(sys.argv) > 1
        else pathlib.Path(__file__).resolve().parent.parent
    )

    def read(name):
        return next(root.glob('%s/%s_*.md' % (name, name))).read_text(encoding='utf-8')

    frs, fha, ftp = read('BJ-FRS-001'), read('BJ-FHA-001'), read('BJ-FTP-001')
    errors = []

    requirements = {}
    for cells in rows(frs, r'BJ-FRS-[A-Z]{3}-\d{3}'):
        identifier = cells[0][len('BJ-FRS-'):]
        if identifier in requirements:
            errors.append('requirement written twice: ' + identifier)
        requirements[identifier] = {
            'parents': set(re.findall(r'\bFH-\d{2}\b', cells[2])),
            'methods': set(re.findall(r'\b[TDAI]\b', cells[3])),
            'text': cells[1],
        }
        if ' shall ' not in cells[1]:
            errors.append('no "shall" in ' + identifier)
        if not cells[2]:
            errors.append('no parent for ' + identifier)

    stated = re.search(r'^(\d+) requirements: (.*?)\.', frs, flags=re.M)
    counts = {group: sum(1 for r in requirements if r.startswith(group)) for group in GROUPS}
    if not stated or int(stated.group(1)) != len(requirements):
        errors.append('count of chapter 9 is not %d' % len(requirements))
    else:
        for group, number in re.findall(r'([A-Z]{3}) (\d+)', stated.group(2)):
            if counts.get(group) != int(number):
                errors.append('count of %s in chapter 9 is not %d' % (group, counts.get(group, 0)))

    hazards = {}
    for cells in rows(fha, r'FH-\d{2}'):
        hazards[cells[0]] = expand(cells[6])
    for cells in rows(fha, r'F\d+|'):
        if len(cells) == 8 and cells[1] != 'Function':
            for name in expand(cells[7]):
                if name not in requirements:
                    errors.append('failure mode names a requirement that does not exist: ' + name)
    for hazard, named in hazards.items():
        for name in named:
            if name not in requirements:
                errors.append('%s names a requirement that does not exist: %s' % (hazard, name))
            elif hazard not in requirements[name]['parents']:
                errors.append('%s names %s, which does not name it as a parent' % (hazard, name))
    for identifier, entry in requirements.items():
        for hazard in entry['parents']:
            if hazard not in hazards:
                errors.append('%s has a parent that does not exist: %s' % (identifier, hazard))
            elif identifier not in hazards[hazard]:
                errors.append(
                    '%s names %s as a parent, which does not name it' % (identifier, hazard)
                )

    host, bench, inspected = {}, {}, {}
    for cells in rows(ftp, r'FT-H\d{2}'):
        host[cells[0]] = expand(cells[2])
    for cells in rows(ftp, r'FT-B\d{2}'):
        bench[cells[0]] = expand(cells[2])
    for cells in rows(ftp, r'(?:(?:%s)-\d{3}(?:, )?)+' % '|'.join(GROUPS)):
        if len(cells) == 3 and cells[1] in ('A', 'I'):
            for name in expand(cells[0]):
                inspected.setdefault(name, set()).add(cells[1])
    for source, table in (('host test', host), ('bench procedure', bench)):
        for test, named in table.items():
            if not named and test != 'FT-B01':
                errors.append('%s %s names no requirement' % (source, test))
            for name in named:
                if name not in requirements:
                    errors.append('%s names a requirement that does not exist: %s' % (test, name))
    for name in inspected:
        if name not in requirements:
            errors.append('chapter 7 names a requirement that does not exist: ' + name)

    print(
        '%-8s %-7s %-34s %-40s %s'
        % ('Req', 'Method', 'Host tests', 'Bench procedures', 'Inspection')
    )
    for identifier in sorted(requirements, key=lambda r: (GROUPS.index(r[:3]), r)):
        methods = requirements[identifier]['methods']
        by_host = sorted(t for t, named in host.items() if identifier in named)
        by_bench = sorted(t for t, named in bench.items() if identifier in named)
        by_reading = sorted(inspected.get(identifier, ()))
        print(
            '%-8s %-7s %-34s %-40s %s'
            % (
                identifier,
                ','.join(sorted(methods)),
                ' '.join(by_host),
                ' '.join(by_bench),
                ' '.join(by_reading),
            )
        )
        if not methods:
            errors.append('no verification method for ' + identifier)
        if 'T' in methods and not by_host:
            errors.append('%s has method T and no host test' % identifier)
        if 'D' in methods and not by_bench:
            errors.append('%s has method D and no bench procedure' % identifier)
        for method in ('A', 'I'):
            if method in methods and method not in by_reading:
                errors.append('%s has method %s and no line in chapter 7' % (identifier, method))
        if by_host and 'T' not in methods:
            errors.append('%s is named by a host test and has no method T' % identifier)
        if by_bench and 'D' not in methods:
            errors.append('%s is named by a bench procedure and has no method D' % identifier)

    print(
        '\n%d requirements, %d hazards, %d host tests, %d bench procedures'
        % (len(requirements), len(hazards), len(host), len(bench))
    )
    for error in errors:
        print('ERROR', error)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
