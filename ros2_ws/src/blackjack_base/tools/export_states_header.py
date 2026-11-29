# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Write bj_states.hpp for the sketch from blackjack_base/core/bj_states.py.

Usage, from the package folder::

    python3 tools/export_states_header.py            # print the header
    python3 tools/export_states_header.py <file>     # write it

The Python file is the single definition of the state numbers (D-111).
"""

import os
import re
import sys

# The package is not installed when the tool runs from the source tree.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from blackjack_base.core import bj_states as st  # noqa: E402

SOURCE = 'ros2_ws/src/blackjack_base/blackjack_base/core/bj_states.py'
TOOL = 'ros2_ws/src/blackjack_base/tools/export_states_header.py'
GUARD = 'BLACKJACK_CONSOLE__BJ_STATES_HPP_'


def constant_name(class_name: str) -> str:
    """Return the name of a machine in capitals: UartRelayStates gives UART_RELAY."""
    words = re.findall('[A-Z][a-z0-9]*', class_name.removesuffix('States'))
    return '_'.join(word.upper() for word in words)


def render() -> str:
    """Return the text of the header bj_states.hpp."""
    out = [
        '// SPDX-FileCopyrightText: 2026 Alessandro Pistella',
        '// SPDX-License-Identifier: Apache-2.0',
        '',
        '// GENERATED FILE - do not edit.',
        '// Source: ' + SOURCE,
        '// Tool: ' + TOOL,
        '',
        '/// \\file',
        '/// \\brief States, transitions and reasons of the sketch machines (D-111, D-118).',
        '',
        '#ifndef ' + GUARD,
        '#define ' + GUARD,
        '',
        '#include <stdint.h>',
        '',
        'namespace bj',
        '{',
        '',
        '/// Shutdown and release: the machine returns to a clean state.',
        'constexpr uint32_t ST_INIT = %d;' % st.ST_INIT,
        '/// Resources are initialised.',
        'constexpr uint32_t ST_SETUP = %d;' % st.ST_SETUP,
        '/// Ready for normal operation.',
        'constexpr uint32_t ST_IDLE = %d;' % st.ST_IDLE,
        '/// Emergency in force: the machine does its emergency action.',
        'constexpr uint32_t ST_EMERGENCY = %d;' % st.ST_EMERGENCY,
        '/// Retries exhausted: stopped until the restart time, if the machine has one.',
        'constexpr uint32_t ST_FAILURE = %d;' % st.ST_FAILURE,
        '/// Shared error state: count the error, wait, retry from INIT.',
        'constexpr uint32_t ST_ERROR = %d;' % st.ST_ERROR,
        '/// Default attempts to restart from INIT after an error.',
        'constexpr uint8_t MAX_RETRIES = %d;' % st.MAX_RETRIES,
        '/// Default wait in ERROR before INIT is tried again, in milliseconds.',
        'constexpr uint32_t RETRY_INTERVAL_MS = %d;' % int(st.RETRY_INTERVAL_S * 1000),
        '',
        '// Reasons of a state change.',
    ]
    for value, name in st.REASON_NAMES.items():
        out.append('constexpr uint16_t REASON_%s = %d;' % (name, value))
    out += [
        '',
        '/// One transition that a machine may make.',
        'struct Transition',
        '{',
        '  uint32_t from;',
        '  uint32_t to;',
        '};',
    ]
    for machine in st.ALL_MACHINES:
        if not getattr(machine, 'SKETCH', False):
            continue
        states = [
            (name, value)
            for name, value in vars(machine).items()
            if name.isupper() and name != 'SKETCH' and isinstance(value, int)
        ]
        pairs = [
            '{%d, %d}' % (source, target)
            for source, targets in machine.TRANSITIONS.items()
            for target in targets
        ]
        constant = constant_name(machine.__name__)
        out += [
            '',
            '/// ' + (machine.__doc__ or '').strip(),
            'struct %s' % machine.__name__,
            '{',
            '  enum : uint32_t',
            '  {',
        ]
        out += ['    %s = %d,' % (name, value) for name, value in states]
        out += ['  };', '};', '']
        out += ['// clang-format off', 'constexpr Transition %s_TRANSITIONS[] = {' % constant]
        rows = [pairs[start:][:6] for start in range(0, len(pairs), 6)]
        out += ['  ' + ', '.join(row) + ',' for row in rows]
        out += ['};', '// clang-format on']
        out += ['constexpr uint8_t %s_TRANSITION_COUNT = %d;' % (constant, len(pairs))]
    out += ['', '}  // namespace bj', '', '#endif  // ' + GUARD, '']
    return '\n'.join(out)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        with open(sys.argv[1], 'w') as handle:
            handle.write(render())
    else:
        sys.stdout.write(render())
