#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Quality gate of the Blackjack software (BJ-SDP-001, procedure BJ-SDP-PRC-002).
# One command, the same on the workstation and in the container. A step that
# fails does not stop the others: every finding is shown, and the exit status
# is the number of failed steps. Nothing is "done" before this ends with 0.
#
# Usage: ros2_ws/tools/quality_gate.sh [--fix]
#   --fix   let the formatter rewrite the files instead of only checking them

set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WS="$(dirname "$HERE")"
REPO="$(dirname "$WS")"
FIX=0
[ "${1:-}" = "--fix" ] && FIX=1
FAILED=0
REPORT=""

step() {
    # step <name> <command...>: run, record PASS or FAIL
    local name="$1"
    shift
    echo "== $name"
    if "$@"; then
        REPORT="$REPORT\nPASS  $name"
    else
        REPORT="$REPORT\nFAIL  $name"
        FAILED=$((FAILED + 1))
    fi
}

spdx_check() {
    # every source file carries the two SPDX lines
    local missing=0 file
    while IFS= read -r file; do
        if ! head -5 "$file" | grep -q 'SPDX-License-Identifier: Apache-2.0' ||
            ! head -5 "$file" | grep -q 'SPDX-FileCopyrightText: 2026 Alessandro Pistella'; then
            echo "no SPDX lines: ${file#"$REPO"/}"
            missing=1
        fi
    done < <(find "$WS/src" "$WS/tools" "$REPO/apps/blackjack-console/sketch" \
        \( -name build -o -name build_gate -o -name install -o -name log -o -name node_modules -o -name vectors \) -prune -o \
        -type f \( -name '*.py' -o -name '*.sh' -o -name '*.cpp' -o -name '*.hpp' -o -name '*.h' -o -name '*.ino' -o -name Makefile \
        -o -name '*.msg' -o -name '*.srv' -o -name '*.launch.py' \) -size +0 -print 2>/dev/null)
    return $missing
}

python_packages() {
    find "$WS/src" -maxdepth 2 -name setup.cfg -exec dirname {} \;
}

format_check() {
    if [ $FIX -eq 1 ]; then
        ruff format "$WS/src" "$WS/tools"
    else
        ruff format --check "$WS/src" "$WS/tools"
    fi
}

flake8_check() {
    local status=0 package
    for package in $(python_packages); do
        (cd "$package" && python3 -m flake8 .) || status=1
    done
    (cd "$WS/tools" && python3 -m flake8 --config "$WS/src/blackjack_base/setup.cfg" .) || status=1
    return $status
}

mypy_check() {
    local status=0 package
    for package in $(python_packages); do
        (cd "$package" && python3 -m mypy --config-file setup.cfg "$(basename "$package")") || status=1
    done
    (cd "$WS/tools" && python3 -m mypy --config-file "$WS/src/blackjack_base/setup.cfg" bj_trace.py) || status=1
    return $status
}

python_tests() {
    # unit and integration tests on the host, with branch coverage
    local status=0 package name
    for package in $(python_packages); do
        name="$(basename "$package")"
        [ -d "$package/test" ] || continue
        (cd "$package" && PYTHONPATH=. python3 -m pytest -q -p no:cacheprovider test \
            --cov="$name" --cov-branch --cov-report=term --cov-report="xml:$WS/build_gate/coverage_$name.xml" \
            --junitxml="$WS/build_gate/junit_$name.xml") || status=1
    done
    (cd "$WS/tools" && python3 -m pytest -q -p no:cacheprovider test \
        --junitxml="$WS/build_gate/junit_tools.xml") || status=1
    return $status
}

coverage_floor() {
    # the modules that came after the specification: 100 % of lines and branches
    python3 "$HERE/coverage_floor.py" "$WS/build_gate" "$HERE/coverage_floor.txt"
}

sketch_tests() {
    # logic of the sketch, built and run on the host
    local dir="$REPO/apps/blackjack-console/sketch/test"
    make -s -C "$dir" coverage
}

sketch_lint() {
    # cpplint with the filters of ament_cpplint (CPPLINT.cfg of the sketch)
    (cd "$REPO/apps/blackjack-console/sketch" &&
        cpplint --quiet --extensions=cpp,hpp,h,ino ./*.cpp ./*.hpp ./*.ino test/*.cpp test/*.hpp test/host/*.h test/host/*.cpp)
}

page_tests() {
    # page of the console: TypeScript strict build, then the Node tests of its adapter
    local web="$REPO/apps/blackjack-console/web"
    (cd "$web" && tsc -p . --noEmit) && node --test "$web"/test/*.test.mjs >"$WS/build_gate/page_tests.txt" 2>&1 ||
        { cat "$WS/build_gate/page_tests.txt" 2>/dev/null | grep -E "not ok|error" | head -20; return 1; }
    grep -E "^# (pass|fail)" "$WS/build_gate/page_tests.txt"
}

manual_check() {
    # the generated parts of the reference manual say what the sources say (needs Graphviz)
    if ! command -v dot > /dev/null; then
        echo 'Graphviz not installed: reference manual not checked on this host'
        return 0
    fi
    python3 "$HERE/gen_software_reference.py" --check
}

trace_check() {
    python3 "$HERE/bj_trace.py" --root "$REPO" --scope "$HERE/trace_scope.txt"
}

mkdir -p "$WS/build_gate"
step 'format (ruff format)' format_check
step 'lint (flake8, ROS 2 style)' flake8_check
step 'types (mypy)' mypy_check
step 'tests (pytest, branch coverage)' python_tests
step 'coverage floor' coverage_floor
step 'sketch on the host (tests, coverage of the logic)' sketch_tests
step 'sketch lint (cpplint)' sketch_lint
step 'page of the console (tsc strict, node tests)' page_tests
step 'traceability (bj_trace)' trace_check
step 'licence lines (SPDX)' spdx_check
step 'reference manual up to date (BJ-SRM-001)' manual_check

echo
echo '== quality gate'
echo -e "$REPORT" | sed '/^$/d'
echo "failed steps: $FAILED"
exit $FAILED
