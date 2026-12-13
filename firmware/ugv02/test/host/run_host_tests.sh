#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Build and run the host tests of the base firmware, then format check and lint of the added files.
# Usage, from the folder of the firmware work, inside an image with g++ (blackjack/ros-test):
#   test/host/run_host_tests.sh
# clang-format and cpplint are used when they are on the PATH; when one is missing the
# script says so and ends with an error, so that a missing check is never read as a pass.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
SKETCH=firmware/ROS_Driver
GXX=(g++ -std=c++17 -Wall -Wextra -Wpedantic -Werror)
OUT="$(mktemp -d)"

"${GXX[@]}" -I "${SKETCH}" test/host/test_bj_logic.cpp -o "${OUT}/logic"
"${OUT}/logic" | tail -1 | sed 's/^/logic:    /'
"${GXX[@]}" -I test/host/stubs -I "${SKETCH}" test/host/test_bj_machines.cpp \
    "${SKETCH}/bj_state_machine.cpp" "${SKETCH}/bj_sketch_log.cpp" -o "${OUT}/machines"
"${OUT}/machines" | tail -1 | sed 's/^/machines: /'
# FT-H31: the sums of the tool of the calibration out and back; no port is opened.
python3 test/bench/out_and_back.py --self-test | sed 's/^/tool:     /'
# FT-H31: the sums of the tool of the stops of a cycle on the stand; no port is opened.
python3 test/bench/cycle_stops.py --self-test | sed 's/^/tool:     /'
# FT-H31: the sums of the tool that reads the gyro from a log; no port is opened.
python3 test/bench/gyro_log.py --self-test | sed 's/^/tool:     /'
# FT-H35: the emergency code of the sketch, cut from its files, against stand-ins.
python3 test/host/emergency_glue.py | sed 's/^/glue:     /'

mapfile -t OURS < <(find "${SKETCH}" -maxdepth 1 \( -name 'bj_*.hpp' -o -name 'bj_*.cpp' \) \
    ! -name 'bj_build_info*' | sort)
mapfile -t TESTS < <(find test/host -name '*.cpp' -o -name '*.h' | sort)
command -v clang-format >/dev/null || { echo "clang-format: NOT FOUND, format not checked"; exit 3; }
command -v cpplint >/dev/null || { echo "cpplint: NOT FOUND, lint not done"; exit 3; }
# The two tools at the versions of gate_tools.txt, so that the check does not depend on the day.
for tool in clang-format cpplint; do
  wanted="$(sed -n "s/^${tool}==//p" test/host/gate_tools.txt)"
  found="$("${tool}" --version 2>&1 | grep -o '[0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*' | head -1)"
  [ "${found}" = "${wanted}" ] || { echo "${tool}: version ${found}, wanted ${wanted}"; exit 3; }
done
# FT-H13, structure: in the added files a wait is allowed only in the initialisation, on a
# line that carries the mark "start only" (BJ-FRS-TIM-001).
WAITS='(delay|vTaskDelay)\([^)]|while \(|for \(;;'
unmarked="$(grep -n -E "${WAITS}" "${OURS[@]}" | grep -v 'start only' || true)"
marked="$(grep -n -E "${WAITS}" "${OURS[@]}" | grep -c 'start only' || true)"
if [[ -n "${unmarked}" || "${marked}" -ne 6 ]]; then
    echo "structure: FAILED, ${marked} marked waits (6 allowed), unmarked:"
    echo "${unmarked}"
    exit 1
fi
echo "structure: ${marked} waits, all marked as of the initialisation, none unmarked"
# The one wait of the loop: the settle of the bridge PWM after a stop (BJ-FRS-TIM-001).
settle="$(grep -n 'delayMicroseconds(' "${OURS[@]}" || true)"
if [[ "$(grep -c . <<<"${settle}")" -ne 1 || "${settle}" != *"settle only"* ]]; then
    echo "structure: FAILED, one wait marked 'settle only' is allowed in the loop:"
    echo "${settle}"
    exit 1
fi
echo "structure: 1 wait of the bridge settle, marked"
findings=0
for file in "${OURS[@]}" "${TESTS[@]}"; do
    count="$(clang-format --dry-run "${file}" 2>&1 | grep -c 'warning:' || true)"
    findings=$((findings + count))
done
echo "format:   ${findings} findings in $((${#OURS[@]} + ${#TESTS[@]})) files ($(clang-format --version))"
(cd "${SKETCH}" && cpplint --quiet --extensions=cpp,hpp,h "${OURS[@]#"${SKETCH}"/}") || { echo "lint:     FINDINGS in the sketch files"; exit 1; }
echo "lint:     sketch files clean"
(cd test/host && cpplint --quiet --recursive --extensions=cpp,hpp,h .) || { echo "lint:     FINDINGS in the test files"; exit 1; }
echo "lint:     test files clean"
[[ "${findings}" -eq 0 ]]
