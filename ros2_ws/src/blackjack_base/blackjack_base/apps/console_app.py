# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Blackjack Console: composition of the machines behind the web console.

Composition root, not a machine. It receives the two objects of the App Lab
runtime (Bridge and WebUI brick), creates the machines, connects them and
returns the ticker. Every action is logged before it is done, so the log
shows how far the start got.

    Browser <-> WebUI channel <-> WebConsole --> Ugv02DriverBoard --> Bridge topic "uart"
                                            +-> VentunoQMcu ------> Bridge topic "mcu"
    Bridge channel manager <-> sketch on the STM32 <-> UART D0/D1 <-> UGV02 driver board
"""

from typing import Any

from ..channels.bridge_channel_manager import BridgeChannelManager
from ..channels.webui_channel_manager import WebUiChannelManager
from ..core.bj_emergency import BjEmergency
from ..core.bj_log import BjLog
from ..core.bj_ticker import BjTicker
from ..machines.ugv02_driver_board import Ugv02DriverBoard
from ..machines.ventuno_q_mcu import VentunoQMcu
from ..machines.web_console import MESSAGE_TYPES
from ..machines.web_console import WebConsole

VERSION = '0.5.0'


def build(
    bridge: Any,
    ui: Any,
    namespace: str = 'blackjack',
    log: BjLog | None = None,
    feedback_interval_ms: int = 50,
    start_mode: str = 'DIRECT',
) -> dict[str, Any]:
    """Create the machines of the console and their ticker."""
    log = log or BjLog()
    main = namespace + '/MAIN'
    log.write(
        main,
        'START',
        'Blackjack Console %s, namespace %s, mode %s' % (VERSION, namespace, start_mode),
    )

    log.write(main, 'BUILD', 'creating the Bridge channel manager')
    bridge_manager = BridgeChannelManager(log, bridge, name=namespace + '/BRIDGE')
    log.write(
        main,
        'BUILD',
        'creating the Bridge topics uart (bj_uart_rx, bj_uart_tx) '
        'and mcu (bj_mcu_status, bj_mcu_cmd)',
    )
    uart_topic = bridge_manager.topic(namespace + '/UART', 'bj_uart_rx', 'bj_uart_tx')
    mcu_topic = bridge_manager.topic(namespace + '/MCU-LINK', 'bj_mcu_status', 'bj_mcu_cmd')

    log.write(main, 'BUILD', 'creating the UGV02 driver board machine on topic uart')
    board = Ugv02DriverBoard(
        log,
        uart_topic,
        name=namespace + '/UGV02',
        feedback_interval_ms=feedback_interval_ms,
        alive_topic=mcu_topic,  # the sketch must hear the context that forwards the commands
    )
    log.write(main, 'BUILD', 'creating the microcontroller machine on topic mcu')
    mcu = VentunoQMcu(log, mcu_topic, name=namespace + '/MCU')

    log.write(main, 'BUILD', 'creating the WebUI channel manager')
    web = WebUiChannelManager(log, ui, MESSAGE_TYPES, name=namespace + '/WEBUI')
    machines = [bridge_manager, board, mcu, web]
    log.write(main, 'BUILD', 'creating the web console machine')
    console = WebConsole(
        log,
        web,
        board,
        uart_topic,
        mcu,
        machines,
        namespace,
        name=namespace + '/CONSOLE',
        link_manager=bridge_manager,
    )
    machines.append(console)
    if start_mode == 'ROS':
        # The application starts without the link: the ROS system takes it. The
        # sketch runs because the application runs; the page can ask for DIRECT.
        log.write(main, 'BUILD', 'start in mode ROS: the link is left to the ROS system')
        bridge_manager.request_stop()
        mcu.request_stop()
        board.request_stop()
        console.mode = 'ROS'

    log.write(main, 'BUILD', 'registering %d machines on the ticker' % len(machines))
    log.write(main, 'BUILD', 'creating the emergency of the robot and the ticker')
    # The sketch holds the stop latch: this object is the copy of it on Linux.
    emergency = BjEmergency(log, namespace + '/EMERGENCY', follows_sketch=True)
    ticker = BjTicker(max_idle_wait_s=0.002, emergency=emergency)
    for machine in machines:
        ticker.add(machine)
    log.write(main, 'READY', 'ticker ready, machines start from INIT')
    return {
        'log': log,
        'ticker': ticker,
        'emergency': emergency,
        'bridge': bridge_manager,
        'board': board,
        'mcu': mcu,
        'web': web,
        'console': console,
        'uart': uart_topic,
    }
