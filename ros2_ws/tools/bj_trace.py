#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Traceability between requirements, hazards, tests and bench procedures.

Reads the software requirements specification (BJ-SRS-001), the hazard log
(BJ-HAZ-001), the verification plan (BJ-VVP-001) and the test sources, and
checks (process requirement BJ-SDP-PRC-001, BJ-VVP-001 chapter 3):

  E1  a requirement verified by test (T) in scope has no automatic test
  E2  an automatic test names no requirement
  E3  a test, a procedure or a table names a requirement that does not exist
  E4  a requirement verified by demonstration (D) has no bench procedure
  E5  the hazard log and the parents of the requirements disagree
  E6  a requirement whose parent is a scenario is missing from its row

A test names its requirements with ``@pytest.mark.req('BJ-SRS-DRV-006')`` on
the function, on its class or in ``pytestmark`` (tests of the tools name the
process requirement they verify, ``BJ-SDP-PRC-nnn``); a C++ test with a comment
``// REQ: BJ-SRS-SAF-009``
(C++ tests of the sketch, Node tests of the page). The scope file lists, one per line, the
requirement identifiers or prefixes (``BJ-SRS-DRV-``) whose tests must exist
now, and after the line ``legacy:`` the test files not yet migrated to
markers. Requirements out of scope are reported as pending, not as errors.

Usage: bj_trace.py --root <repository> [--scope <file>] [--matrix <file.md>]
Exit status: 0 when no error, 1 otherwise.
"""

import argparse
import ast
import pathlib
import re
import sys

REQ = re.compile(r'BJ-SRS-[A-Z]{3}-\d{3}')
ROW = re.compile(r'^\| (BJ-SRS-[A-Z]{3}-\d{3}) \| (.*?) \| (.*?) \| (.*?) \|$', re.M)
SHORT = re.compile(r'\b([A-Z]{3})-(\d{3})\b')
RANGE = re.compile(r'\b([A-Z]{3})-(\d{3}) to [A-Z]{3}-(\d{3})\b')

SRS = 'docs/engineering/BJ-SRS-001/BJ-SRS-001_Software_Requirements_Specification.md'
HAZ = 'docs/engineering/BJ-HAZ-001/BJ-HAZ-001_Hazard_Analysis_and_Software_FMEA.md'
VVP = 'docs/engineering/BJ-VVP-001/BJ-VVP-001_Verification_and_Validation_Plan.md'
SDP = 'docs/engineering/BJ-SDP-001/BJ-SDP-001_Software_Development_Plan.md'
PROCESS = re.compile(r'BJ-SDP-PRC-\d{3}')
TEST_GLOBS = ('ros2_ws/src/*/test/test_*.py', 'ros2_ws/tools/test/test_*.py')
# Test files of other languages: their requirements are in '// REQ:' comments.
CPP_GLOBS = (
    'apps/*/sketch/test/*.cpp',
    'ros2_ws/src/*/test/*.cpp',
    'apps/*/web/test/*.test.mjs',
)


def parse_requirements(text: str) -> dict:
    """Return {identifier: {'parents': set, 'methods': set}} from the tables of the SRS."""
    found = {}
    for identifier, _, parents, methods in ROW.findall(text):
        found[identifier] = {
            'parents': {p.strip() for p in parents.split(',')},
            'methods': {m.strip() for m in methods.split(',')},
        }
    return found


def short_ids(text: str, areas: set) -> set:
    """Return the full identifiers named in a text as LNK-001 or 'SAF-001 to SAF-007'."""
    names = set()
    for area, first, last in RANGE.findall(text):
        names |= {'BJ-SRS-%s-%03d' % (area, n) for n in range(int(first), int(last) + 1)}
    names |= {'BJ-SRS-%s-%s' % (a, n) for a, n in SHORT.findall(text) if a in areas}
    return names


def table_rows(text: str, start: str, end: str, key: str, areas: set) -> dict:
    """Return {row key: identifiers named in the row} for the rows between two headings."""
    section = text[text.index(start):]  # fmt: skip
    section = section[: section.index(end)] if end in section else section
    rows = {}
    for match in re.finditer(r'^\| (%s)\b[^|]*\|(.*)$' % key, section, re.M):
        rows[match.group(1)] = short_ids(match.group(2), areas)
    return rows


def marker_ids(decorators: list) -> set:
    """Return the identifiers of the pytest.mark.req decorators in a list."""
    names = set()
    for decorator in decorators:
        if isinstance(decorator, ast.Call) and ast.unparse(decorator.func).endswith('mark.req'):
            names |= {a.value for a in decorator.args if isinstance(a, ast.Constant)}
    return names


def python_tests(path: pathlib.Path) -> dict:
    """Return {test name: identifiers} for the test functions of one file."""
    tree = ast.parse(path.read_text(encoding='utf-8'))
    module_ids = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == 'pytestmark':
            marks = (
                node.value.elts if isinstance(node.value, (ast.List, ast.Tuple)) else [node.value]
            )
            module_ids |= marker_ids(marks)
    tests = {}

    def visit(body: list, inherited: set, prefix: str) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(
                    node.body,
                    inherited | marker_ids(node.decorator_list),
                    prefix + node.name + '.',
                )
            elif isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) and node.name.startswith('test'):
                tests['%s::%s%s' % (path.name, prefix, node.name)] = inherited | marker_ids(
                    node.decorator_list
                )

    visit(tree.body, module_ids, '')
    return tests


def cpp_tests(path: pathlib.Path) -> dict:
    """Return {file: identifiers} from the '// REQ:' comments of a C++ test file."""
    names = set()
    for line in path.read_text(encoding='utf-8').splitlines():
        if '// REQ:' in line:
            names |= set(REQ.findall(line))
    return {path.name: names}


def read_scope(path: pathlib.Path) -> tuple:
    """Return (prefixes in scope, legacy test file names) from the scope file."""
    scope, legacy, in_legacy = [], set(), False
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.split('#')[0].strip()
        if not line:
            continue
        if line == 'legacy:':
            in_legacy = True
        elif in_legacy:
            legacy.add(line)
        else:
            scope.append(line)
    return scope, legacy


def analyse(root: pathlib.Path, scope: list, legacy: set) -> tuple:
    """Return (errors, pending, coverage) for the repository at root."""
    requirements = parse_requirements((root / SRS).read_text(encoding='utf-8'))
    areas = {i.split('-')[2] for i in requirements}
    srs_text = (root / SRS).read_text(encoding='utf-8')
    errors: list = []
    coverage: dict = {i: [] for i in requirements}
    # Process requirements of the development plan can be named by tests of the tools.
    process = (
        set(PROCESS.findall((root / SDP).read_text(encoding='utf-8')))
        if (root / SDP).exists()
        else set()
    )
    coverage.update({i: [] for i in process})

    tests = {}
    for pattern in TEST_GLOBS:
        for path in sorted(root.glob(pattern)):
            if path.name not in legacy:
                tests.update(python_tests(path))
    for pattern in CPP_GLOBS:
        for path in sorted(root.glob(pattern)):
            tests.update(cpp_tests(path))
    for name, names in sorted(tests.items()):
        if not names:
            errors.append('E2 %s names no requirement' % name)
        for identifier in sorted(names):
            if identifier in coverage:
                coverage[identifier].append(name)
            else:
                errors.append('E3 %s names %s, which does not exist' % (name, identifier))

    procedures = {}
    if (root / VVP).exists():
        procedures = table_rows(
            (root / VVP).read_text(encoding='utf-8'),
            '## 6. Bench procedures',
            '## 7.',
            r'HIL-\d\d',
            areas,
        )
    demonstrated = set().union(*procedures.values()) if procedures else set()
    for name, names in sorted(procedures.items()):
        errors += [
            'E3 %s names %s, which does not exist' % (name, i)
            for i in sorted(names - set(requirements))
        ]

    pending: list = []
    for identifier, data in sorted(requirements.items()):
        in_scope = any(identifier.startswith(prefix) for prefix in scope)
        if 'T' in data['methods'] and not coverage[identifier]:
            (errors if in_scope else pending).append('E1 %s has no automatic test' % identifier)
        if 'D' in data['methods'] and identifier not in demonstrated:
            errors.append('E4 %s has no bench procedure' % identifier)

    hazards = table_rows(
        (root / HAZ).read_text(encoding='utf-8'),
        '## 4. Hazard log',
        '## 5.',
        r'H-\d\d',
        areas,
    )
    by_parent: dict = {}
    for identifier, data in requirements.items():
        for parent in data['parents']:
            by_parent.setdefault(parent, set()).add(identifier)
    for hazard in sorted(set(hazards) | {p for p in by_parent if re.fullmatch(r'H-\d\d', p)}):
        difference = hazards.get(hazard, set()) ^ by_parent.get(hazard, set())
        if difference:
            errors.append(
                'E5 %s: hazard log and parents disagree on %s'
                % (hazard, ', '.join(sorted(difference)))
            )
    scenarios = table_rows(srs_text, '### 7.2', 'The table of hazards', r'S\d', areas)
    for scenario, names in sorted(scenarios.items()):
        errors += [
            'E3 scenario %s names %s, which does not exist' % (scenario, i)
            for i in sorted(names - set(requirements))
        ]
        for identifier in sorted(by_parent.get(scenario, set()) - names):
            errors.append(
                'E6 %s has parent %s and is missing from its row' % (identifier, scenario)
            )
    return errors, pending, coverage


def matrix(coverage: dict) -> str:
    """Return the traceability matrix as a Markdown table."""
    lines = [
        '# Traceability matrix',
        '',
        'Generated by `ros2_ws/tools/bj_trace.py`. Not edited by hand.',
        '',
        '| Requirement | Automatic tests |',
        '|---|---|',
    ]
    lines += [
        '| %s | %s |' % (i, ', '.join(sorted(t)) or '-') for i, t in sorted(coverage.items())
    ]
    return '\n'.join(lines) + '\n'


def main(argv: list) -> int:
    """Run the checks and print the result."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    parser.add_argument('--root', required=True, type=pathlib.Path)
    parser.add_argument('--scope', type=pathlib.Path)
    parser.add_argument('--matrix', type=pathlib.Path)
    options = parser.parse_args(argv)
    scope, legacy = read_scope(options.scope) if options.scope else (['BJ-SRS-'], set())
    errors, pending, coverage = analyse(options.root, scope, legacy)
    if options.matrix:
        options.matrix.write_text(matrix(coverage), encoding='utf-8')
    covered = sum(1 for tests in coverage.values() if tests)
    print(
        'requirements %d, with a test %d, pending %d, errors %d'
        % (len(coverage), covered, len(pending), len(errors))
    )
    for line in errors:
        print(line)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
