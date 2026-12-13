#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Runs inside the image: prints the installed versions and fails when one
# differs from the pinned one. Arguments: arduino-cli version, core version,
# esptool version.
set -euo pipefail
want_cli="$1"; want_core="$2"; want_esptool="$3"
failed=0
check() {
    if [[ "$2" == *"$3"* ]]; then echo "ok   $1: $3"; else echo "FAIL $1: wanted $3, found: $2"; failed=1; fi
}
check "arduino-cli" "$(arduino-cli version)" "Version: ${want_cli} "
check "esp32 core" "$(arduino-cli core list | grep '^esp32:esp32 ')" " ${want_core} "
check "esptool" "$(esptool version | tail -1)" "${want_esptool}"
libs="$(arduino-cli lib list)"
count=0
while IFS= read -r lib; do
    [[ -z "${lib}" ]] && continue
    name="${lib%@*}"; version="${lib##*@}"
    line="$(grep -F "${name} " <<<"${libs}" | head -1 || true)"
    check "library ${name}" "${line}" " ${version} "
    count=$((count + 1))
done < /opt/toolchain/libraries.txt
installed=$(($(wc -l <<<"${libs}") - 1))
if [[ "${installed}" -ne "${count}" ]]; then echo "FAIL libraries installed: ${installed}, pinned: ${count}"; failed=1; else echo "ok   libraries installed: ${installed}"; fi
exit "${failed}"
