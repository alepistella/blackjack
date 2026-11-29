# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the traceability tool (process requirement BJ-SDP-PRC-001)."""

import pathlib
import sys
import textwrap

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import bj_trace as tool  # noqa: E402, I100

pytestmark = pytest.mark.req('BJ-SDP-PRC-001')

SRS_TEXT = textwrap.dedent("""\
    | Id | Requirement | Parent | V |
    |---|---|---|---|
    | BJ-SRS-DRV-001 | The driver shall a. | H-01 | T |
    | BJ-SRS-DRV-002 | The driver shall b. | H-01, S2 | T, D |
    | BJ-SRS-SAF-001 | The sketch shall c. | D-118 | I |

    ### 7.2 To the scenarios

    | S2 Driving | DRV-002 |

    The table of hazards
    """)
HAZ_TEXT = '## 4. Hazard log\n\n| H-01 | x | DRV-001, DRV-002 | S1 |\n\n## 5. Next\n'
VVP_TEXT = '## 6. Bench procedures\n\n| HIL-01 | p | DRV-002 |\n\n## 7. Next\n'
GOOD_TEST = textwrap.dedent("""\
    import pytest

    @pytest.mark.req('BJ-SRS-DRV-001')
    def test_a():
        pass

    @pytest.mark.req('BJ-SRS-DRV-002')
    def test_b():
        pass
    """)


def repository(
    tmp_path: pathlib.Path,
    srs: str = SRS_TEXT,
    haz: str = HAZ_TEXT,
    vvp: str = VVP_TEXT,
    test: str = GOOD_TEST,
) -> pathlib.Path:
    """Build a small repository with the four inputs of the tool."""
    for relative, text in (
        (tool.SRS, srs),
        (tool.HAZ, haz),
        (tool.VVP, vvp),
        ('ros2_ws/src/pkg/test/test_x.py', test),
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    return tmp_path


def kinds(errors: list) -> list:
    """Return the sorted error codes."""
    return sorted(e.split()[0] for e in errors)


def test_clean_repository_has_no_error(tmp_path: pathlib.Path) -> None:
    """A repository where everything is linked gives no error."""
    errors, pending, coverage = tool.analyse(repository(tmp_path), ['BJ-SRS-'], set())
    assert errors == [] and pending == []
    assert coverage['BJ-SRS-DRV-001'] == ['test_x.py::test_a']


def test_requirement_by_test_without_test_is_e1_in_scope_and_pending_out_of_it(
    tmp_path: pathlib.Path,
) -> None:
    """A requirement by test with no test is an error in scope, pending out of it."""
    one = GOOD_TEST.replace(
        "@pytest.mark.req('BJ-SRS-DRV-002')", "@pytest.mark.req('BJ-SRS-DRV-001')"
    )
    root = repository(tmp_path, test=one)
    assert kinds(tool.analyse(root, ['BJ-SRS-'], set())[0]) == ['E1']
    errors, pending, _ = tool.analyse(root, ['BJ-SRS-SAF-'], set())
    assert errors == [] and len(pending) == 1


def test_test_without_requirement_is_e2(tmp_path: pathlib.Path) -> None:
    """A test that names no requirement is an error."""
    root = repository(tmp_path, test=GOOD_TEST + '\ndef test_c():\n    pass\n')
    assert kinds(tool.analyse(root, ['BJ-SRS-'], set())[0]) == ['E2']


def test_unknown_requirement_is_e3(tmp_path: pathlib.Path) -> None:
    """A test that names a requirement that does not exist is an error."""
    root = repository(
        tmp_path,
        test=GOOD_TEST + "\n@pytest.mark.req('BJ-SRS-DRV-999')\ndef test_c():\n    pass\n",
    )
    assert kinds(tool.analyse(root, ['BJ-SRS-'], set())[0]) == ['E3']


def test_demonstration_without_procedure_is_e4(tmp_path: pathlib.Path) -> None:
    """A requirement by demonstration with no bench procedure is an error."""
    root = repository(tmp_path, vvp='## 6. Bench procedures\n\n## 7. Next\n')
    assert kinds(tool.analyse(root, ['BJ-SRS-'], set())[0]) == ['E4']


def test_hazard_log_and_parents_must_agree_e5(tmp_path: pathlib.Path) -> None:
    """The hazard log and the parents of the requirements must agree."""
    root = repository(tmp_path, haz=HAZ_TEXT.replace('DRV-001, ', ''))
    assert kinds(tool.analyse(root, ['BJ-SRS-'], set())[0]) == ['E5']


def test_requirement_missing_from_its_scenario_row_is_e6(
    tmp_path: pathlib.Path,
) -> None:
    """A requirement with a scenario as parent must be in the row of the scenario."""
    root = repository(
        tmp_path,
        srs=SRS_TEXT.replace('| S2 Driving | DRV-002 |', '| S2 Driving | DRV-001 |'),
    )
    assert kinds(tool.analyse(root, ['BJ-SRS-'], set())[0]) == ['E6']


def test_markers_on_class_and_module_and_ranges(tmp_path: pathlib.Path) -> None:
    """Markers on a class and in pytestmark are inherited; ranges are expanded."""
    source = textwrap.dedent("""\
        import pytest
        pytestmark = [pytest.mark.req('BJ-SRS-DRV-001')]

        @pytest.mark.req('BJ-SRS-DRV-002')
        class TestK:
            def test_m(self):
                pass
        """)
    path = tmp_path / 'test_k.py'
    path.write_text(source, encoding='utf-8')
    assert tool.python_tests(path) == {
        'test_k.py::TestK.test_m': {'BJ-SRS-DRV-001', 'BJ-SRS-DRV-002'}
    }
    assert tool.short_ids('SAF-001 to SAF-003, DRV-007', {'SAF', 'DRV'}) == {
        'BJ-SRS-SAF-001',
        'BJ-SRS-SAF-002',
        'BJ-SRS-SAF-003',
        'BJ-SRS-DRV-007',
    }


def test_legacy_files_are_skipped_and_cpp_comments_are_read(
    tmp_path: pathlib.Path,
) -> None:
    """Legacy files are skipped; REQ comments of C++ tests are read."""
    root = repository(tmp_path, test='def test_old():\n    pass\n')
    errors, _, _ = tool.analyse(root, [], {'test_x.py'})
    assert errors == []
    cpp = tmp_path / 'apps/a/sketch/test/test_logic.cpp'
    cpp.parent.mkdir(parents=True)
    cpp.write_text('// REQ: BJ-SRS-DRV-001, BJ-SRS-DRV-002\nint main() {}\n', encoding='utf-8')
    _, _, coverage = tool.analyse(root, [], {'test_x.py'})
    assert coverage['BJ-SRS-DRV-002'] == ['test_logic.cpp']
    page = tmp_path / 'apps/a/web/test/adapter.test.mjs'
    page.parent.mkdir(parents=True)
    page.write_text("// REQ: BJ-SRS-DRV-002\nimport {test} from 'node:test';\n", encoding='utf-8')
    _, _, coverage = tool.analyse(root, [], {'test_x.py'})
    assert sorted(coverage['BJ-SRS-DRV-002']) == ['adapter.test.mjs', 'test_logic.cpp']
