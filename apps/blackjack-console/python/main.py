# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Entry point of the Blackjack Console, an App Lab application.

It takes the Bridge and the WebUI brick from the App Lab runtime and hands
them to the composition root of the blackjack_base package. The package is a
copy of ros2_ws/src/blackjack_base/blackjack_base, placed beside this file by
the deployment step.

The App Lab runtime owns the outer loop and calls step() again and again.
step() runs one tick of the machines and then waits for the next due time or
for data, 2 ms at most.

Rule D-107: this program writes a log line before every action it takes.
"""

import os

from arduino.app_bricks.web_ui import WebUI
from arduino.app_utils import App
from arduino.app_utils import Bridge
from blackjack_base.apps.console_app import build
from blackjack_base.core.bj_log import BjLog

NAMESPACE = os.environ.get('BJ_NAMESPACE', 'blackjack')
# Mode at the start. ROS: the application keeps the sketch alive and leaves the
# link to the ROS system, which runs in its own container from the start of the
# board. DIRECT: the application owns the link, as the bench console did.
START_MODE = os.environ.get('BJ_START_MODE', 'ROS')
MODULE = NAMESPACE + '/MAIN'

log = BjLog()
log.write(MODULE, 'BOOT', 'creating the WebUI brick')
ui = WebUI()
log.write(MODULE, 'BOOT', 'building the application')
app = build(Bridge, ui, namespace=NAMESPACE, log=log, start_mode=START_MODE)
ticker = app['ticker']


def step() -> None:
    """Run one tick of the machines. Called by the App Lab runtime."""
    ticker.step()


log.write(MODULE, 'RUN', 'handing the loop to the App Lab runtime')
App.run(user_loop=step)
