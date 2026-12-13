#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# The host gate of the base firmware in its image, with the format and lint tools at the
# versions of test/host/gate_tools.txt.
# Usage, from the folder of the firmware work, on a machine with docker:
#   test/host/run_gate.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
ROOT="$(git rev-parse --show-toplevel)"
docker run --rm -e LC_ALL=C -v "${ROOT}":/r -w "/r/firmware/ugv02" blackjack/ros-test:0.1.0 bash -c '
  set -e
  pip install -q --break-system-packages -r test/host/gate_tools.txt >/dev/null 2>&1
  export PATH=$PATH:$HOME/.local/bin
  test/host/run_host_tests.sh
  echo "host exit $?"
  python3 tools/check_trace.py ../../docs/engineering
  ament_flake8 test/bench test/host tools >/dev/null
  echo "flake8 exit $?"
  ament_pep257 test/bench test/host tools >/dev/null 2>&1
  echo "pep257 exit $?"
'
