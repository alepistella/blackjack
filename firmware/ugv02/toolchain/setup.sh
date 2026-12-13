#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# One command to prepare the firmware toolchain on a new computer:
#   firmware/ugv02/toolchain/setup.sh
# Needs: Docker running, Python 3.10 or later, network. It creates a private
# Python environment in toolchain/.venv with Ansible and esptool at pinned
# versions (requirements.lock), then runs the playbook ansible/setup.yml, which
# builds the image, checks every pinned version inside it and builds the
# distributed firmware twice to prove that the build is repeatable.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python3}"
command -v docker >/dev/null || { echo "Docker is not installed or not on PATH"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is installed but not running"; exit 1; }
"${PYTHON}" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || { echo "Python 3.10 or later is needed (set PYTHON=/path/to/python3)"; exit 1; }
if [[ ! -x "${HERE}/.venv/bin/ansible-playbook" ]]; then
    "${PYTHON}" -m venv "${HERE}/.venv"
    "${HERE}/.venv/bin/python" -m pip install --quiet --upgrade pip
    if [[ -f "${HERE}/requirements.lock" ]]; then
        "${HERE}/.venv/bin/python" -m pip install --quiet -r "${HERE}/requirements.lock"
    else
        "${HERE}/.venv/bin/python" -m pip install --quiet -r "${HERE}/requirements.txt"
    fi
fi
export ANSIBLE_LOCALHOST_WARNING=False ANSIBLE_INVENTORY_UNPARSED_WARNING=False
exec "${HERE}/.venv/bin/ansible-playbook" -i localhost, -c local "${HERE}/ansible/setup.yml" "$@"
