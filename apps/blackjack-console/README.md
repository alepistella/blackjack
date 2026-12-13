# Blackjack Console

Revision 0.3.1, 2026-11-30. App Lab application for the Arduino VENTUNO Q: bench console of the Blackjack Rover. Included in rover software 0.9.0, with microcontroller firmware 0.6.2. The application and firmware were loaded on the board on 29 November 2026; the release check recorded the nodes and link status with the rover base switched off. Motion and the stop behaviour of this exact firmware revision remain separate hardware checks. [Software reference manual](../../docs/engineering/BJ-SRM-001_Software_Reference_Manual.pdf).

## See the Console on the rover

The [VENTUNO Q engineering chapter](https://alepistella.github.io/blackjack/blog/11-ventuno-q-blackjack-console/) shows the hardware-recorded Console, its manual/ROS switch, odometry view, command and feedback path, and the division of work between Linux and the STM32. The [physical-build chapter](https://alepistella.github.io/blackjack/blog/12-blackjack-in-the-metal/) shows the assembled rover around that integration.

The later [UGV02 firmware export](../../firmware/ugv02/) is a separate component release. Its [compatibility section](../../firmware/ugv02/#version-compatibility) describes the keyed rearm interface; it does not change the Console or STM32 source in this directory. The recorded Console footage and the later floor-control campaign are identified separately in the articles.

## Content

| Path | Content |
|---|---|
| `app.yaml` | App Lab descriptor, brick `arduino:web_ui` |
| `python/main.py` | Entry point: takes the Bridge and the WebUI brick and builds `blackjack_base.apps.console_app` |
| `python/blackjack_base/` | Copy of `ros2_ws/src/blackjack_base/blackjack_base`, made by the deployment step. Not kept in the repository |
| `sketch/` | Sketch of the microcontroller, firmware 0.6.2: `UartRelay`, `MatrixShow`, `BridgeLink`, each a state machine in its own `.hpp` and `.cpp`; `bj_states.hpp` is generated |
| `web/` | TypeScript sources of the page (`src/console.ts`, `src/rover_view.ts`, `src/globals.d.ts`) with their compiler, formatter and linter configuration. `npm install`, then `npm run check` and `npm run build`: the compiler writes `console.js` and `rover_view.js` into `assets/` |
| `assets/` | The page as served: `index.html`, `console.css`, `console.js` and `rover_view.js` (generated from `web/src`, not edited by hand), `rover_model.js` (generated: triangles and sharp edges of the Fusion assembly), `libs/socket.io.min.js` (4.8.4, MIT), `img/` |
| `tools/build_rover_model.py` | Builds `rover_model.js` from the geometry pack of the thermal twin |

## Wiring

Three Dupont wires between the DIGITAL header of the VENTUNO Q and the 40-pin header of the UGV02 driver board. No supply wire: never connect the 5 V pins 2 and 4.

| VENTUNO Q | UGV02 driver board | Signal |
|---|---|---|
| D1 (PB10, transmit) | pin 10 | commands to the base |
| D0 (PB11, receive) | pin 8 | feedback from the base |
| GND | pin 6 | ground |

Before power: USB cable of the ESP32 disconnected, tracks off the ground. Verified on the bench on 2026-11-27: with D1 on pin 8 and D0 on pin 10 no byte arrives; with the two wires as in the table the link works.

## Page

Port 7000 of the board. Panels: telemetry by domain, pose from the odometers in a 3D view, drive pad of eight directions (keys W A S D, and Q E Z C for the arcs, after arming; the space bar stops), raw command with presets, state of every machine, LED matrix animation and brightness, command replies, raw link, application log in the four-field format. Namespace and mode are shown in the header. DIRECT mode uses the application link; ROS mode sends commands and receives telemetry through the ROS WebSocket gateway on port 9090. The page requests link ownership from the supervisor when entering ROS mode and releases it when leaving.

A motion command is renewed 10 times a second while a key is held. The driver machine puts zero speed in force 0.5 s after the last renewal, whatever the page does; the sketch does the same after 1.0 s, and after 1.0 s without the alive message of Linux.

## Deployment, to do with the board connected

1. Copy this folder to `~/ArduinoApps/blackjack-console/` on the board, without `sketch/test/` (host tests of the sketch, not part of the firmware).
2. Copy `ros2_ws/src/blackjack_base/blackjack_base` to `python/blackjack_base` there.
3. Start the application from App Lab or with `arduino-app-cli app restart user:blackjack-console`: the sketch is compiled and flashed at the start.

Firmware 0.6.2 requires the console alive message introduced in console 0.4.5: the sketch relays motion only while that message is fresh. The package and page included here provide it.

## 3D view

The view draws the real rover with hidden lines removed: the triangles of the model are filled with the background colour and the sharp edges are drawn on top with a depth test, so only the outer, visible lines remain. Plain WebGL, no library.

## Code standards

The sketch passes the host tests and style checks. Firmware 0.6.2 was compiled and loaded on the board for the release check described above.

Checked against: ROS 2 code style (C++), text of the rolling edition archived in `sources/standards/` and current edition confirmed on the web on 2026-11-27, by the AI agent of the project, basis: text read. Tools: clang-format with the layout of `ament_clang_format` (`sketch/.clang-format`), cpplint with the filters of `ament_cpplint` (`sketch/CPPLINT.cfg`): no finding. Deviations: (1) method names in lowerCamelCase, as set by Alessandro for `changeMachineState`, `onExitState`, `onEnterState` (D-112) and as in the Arduino API; (2) the header guard check of cpplint is off, the guards follow the ROS 2 form; (3) text lines are Arduino `String` objects, which allocate memory at run time (dynamic allocation is retained for Arduino string handling).

Checked against: Google TypeScript Style Guide and Google HTML/CSS Style Guide (living), 2026-11-27, by the AI agent of the project, basis: working knowledge. Tools: TypeScript compiler in strict mode, Prettier with the layout of the Google TypeScript style (`web/.prettierrc.json`), ESLint with the strict and stylistic rule sets of typescript-eslint (`web/eslint.config.mjs`): no finding. Deviations: none known. The page was JavaScript until revision 0.2.0; it is TypeScript by decision of Alessandro (D-115).

Checked against: PEP 8, PEP 257, PEP 484 with the ROS 2 choices, for `python/main.py` and `tools/`, same tools and date as the package `blackjack_base`. Deviations: none.

Licence: every source file carries its SPDX identifier (Apache-2.0) and copyright line. `libs/socket.io.min.js` keeps its own licence (MIT).

## Current and power of the base

The driver board measures current and power with an INA219, but firmware `ROS_Driver0.93` puts only the voltage (`v`) in its feedback frame; `current_mA` and `power_mW` are computed in `battery_ctrl.h` and never sent. The console therefore shows the voltage only. Sending them needs a change to the ESP32 firmware.
