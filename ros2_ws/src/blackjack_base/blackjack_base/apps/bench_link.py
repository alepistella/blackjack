# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Bench link: first exchange of messages with the UGV02 driver board.

Composition root, not a machine: it creates the machines, connects them and
starts the ticker. In ROS 2 this role belongs to the node and its launch file.

    python3 -m blackjack_base.apps.bench_link --device /dev/ttyUSB0

Keep the tracks off the ground before any motion command.
"""

import argparse
import sys
from typing import Any

from ..channels.stdio_channel_manager import StdioChannelManager
from ..channels.tty_channel_manager import TtyChannelManager
from ..core.bj_emergency import BjEmergency
from ..core.bj_log import BjLog
from ..core.bj_ticker import BjTicker
from ..machines.operator_console import OperatorConsole
from ..machines.ugv02_driver_board import Ugv02DriverBoard


def build(
    device: str,
    baud: int,
    namespace: str,
    feedback_interval_ms: int = 50,
    log: BjLog | None = None,
) -> tuple[Any, ...]:
    """Create the machines of the bench program and their ticker."""
    log = log or BjLog()
    prefix = (namespace + '/') if namespace else ''
    link = TtyChannelManager(log, device, baud, name=prefix + 'TTY')
    board = Ugv02DriverBoard(
        log, link, name=prefix + 'UGV02', feedback_interval_ms=feedback_interval_ms
    )
    stdio = StdioChannelManager(log, name=prefix + 'STDIO')
    operator = OperatorConsole(log, stdio, link, board, name=prefix + 'OPERATOR')
    ticker = BjTicker(emergency=BjEmergency(log, namespace + '/EMERGENCY'))
    ticker.add(link, link.wake_fd)
    ticker.add(board)
    ticker.add(stdio, stdio.wake_fd)
    ticker.add(operator)
    return log, ticker, link, board, stdio, operator


def main(argv: list[str] | None = None) -> int:
    """Run the bench program."""
    parser = argparse.ArgumentParser(description='Blackjack bench link to the UGV02 driver board')
    parser.add_argument(
        '--device', required=True, help='serial device node, for example /dev/ttyUSB0'
    )
    parser.add_argument('--baud', type=int, default=115200)
    parser.add_argument(
        '--namespace', default='blackjack', help='robot namespace, prefix of the module names'
    )
    parser.add_argument('--feedback-interval-ms', type=int, default=50)
    args = parser.parse_args(argv)
    log, ticker, link, board, stdio, operator = build(
        args.device, args.baud, args.namespace, args.feedback_interval_ms
    )
    log.write(args.namespace + '/BENCH', 'START', 'device %s, %d baud' % (args.device, args.baud))
    try:
        ticker.run(until=lambda now: operator.finished)
    except KeyboardInterrupt:
        log.write(args.namespace + '/BENCH', 'STOP', 'interrupted by the operator')
    finally:
        for machine in (operator, board, stdio, link):
            machine.release()
    log.write(args.namespace + '/BENCH', 'END', 'link closed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
