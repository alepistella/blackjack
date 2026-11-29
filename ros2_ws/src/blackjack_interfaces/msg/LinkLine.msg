# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# One text line of the link with the rover base (BJ-SRS-LNK-008).

uint8 FROM_BASE=0
uint8 TO_BASE=1

# Time at which the link owner received or sent the line.
builtin_interfaces/Time stamp
uint8 direction
string text
