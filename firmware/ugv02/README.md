# Blackjack on Waveshare UGV02

**From a wheel-speed command to a movement the rover can measure, explain and repeat.**

The Waveshare base brings together motors, encoders, inertial sensing, a supply monitor and a display. Blackjack builds on that hardware with a cooperative firmware architecture: wheel capture and diagnostics, four selectable regulator inputs, feed-forward motor maps, heading hold, calibration and five persistent terrain banks.

This source is **WV 0.96 BJ 0.9.9**, exported from revision `c134c11`. The [engineering chapter](https://alepistella.github.io/blackjack/blog/10-waveshare-ugv02-motion/) connects the implementation to recorded runs. The [straight-motion study](../../docs/engineering/BJ-FST-001_Firmware_Study_Straight_Motion.pdf) shows the derivations, floor readings and changes that led here.

## Version compatibility

The ROS 2 / Console source already published in this repository is the earlier 0.9.0 baseline, with STM32 sketch 0.6.2. It is not a complete host for the keyed rearm interface of ESP32 firmware 0.9.9. Use the accompanying bench tools for this firmware, or a host that implements the T167/T168 and keyed-zero sequence in BJ-FIC-001 sections 6.5 and 6.6. The blog distinguishes the recorded Console from the later base-controller campaign. This export adds the ESP32 component and its evidence; it does not upgrade the App Lab application.

## The control path

```text
VENTUNO Q Linux / ROS 2 / App Lab
                 |
          Router Bridge
                 |
      VENTUNO Q STM32H5
                 |
          UART JSON lines
                 |
    UGV02 ESP32 command dispatch
                 |
    calibration -> heading correction
                 |
    left / right speed regulators -> motor bridge
                 ^
         encoders + inertial sensors
```

The ESP32 closes the base's wheel loops. Linux and the STM32 retain their separate responsibilities; this export does not replace the released Console or ROS packages.

## What is inside

| Area | Implementation and benefit |
|---|---|
| Wheel feedback | High-resolution accumulated counts, fixed-window and edge-period speed inputs, with capture diagnostics. Inspect slow motion without reducing travel to whole centimetres. |
| Regulator input | Retain RAW, choose windowed speed, edge-period speed or windowed speed with a motor map. The map provides the expected drive effort while feedback handles the residual. |
| Motion profile | Speed-dependent integral gain and calibration-leg start/stop ramps. The stop uses remaining travel; emergency stops retain their separate immediate path. |
| Heading and learning | Gyro/encoder heading, directional side balances and per-speed correction tables. Fast calibration legs teach the balance; low-speed motion uses it with bounded corrections. |
| Terrain banks | Hard floor, carpet, asphalt, grass and gravel have separate stored calibration. The published floor measurements concern hard floor; the other banks provide a place to learn each surface. |
| State and feedback | Battery percentage and charging state, OLED screens, bounded diagnostic dumps, command admission and persistent calibration readback. |

The [interface document](../../docs/engineering/BJ-FIC-001/BJ-FIC-001_Firmware_Interface_Control_Document.md) defines commands, units, fields and admission rules. Calibration is an explicit procedure with stopping conditions and result codes, not a setting to apply while driving casually.

## Build and repeat the checks

From this directory, with Docker running:

```sh
toolchain/setup.sh
toolchain/fw selfcheck
toolchain/fw build firmware/ROS_Driver toolchain/.out/release
docker build --target test -t blackjack/ros-test:0.1.0 -f ../../ros2_ws/docker/Dockerfile ../../ros2_ws
test/host/run_gate.sh
python3 tools/check_trace.py ../../docs/engineering
```

The toolchain pins arduino-cli, ESP32 core and library versions. Setup builds the distributed sketch twice and compares the binaries. The host gate runs logic and state-machine checks, analysis-tool self-checks, emergency dispatch probes, formatting and lint. Host models exercise transitions; recorded bench and floor results remain identified separately in the test plan and study.

Build outputs and installed toolchains stay outside Git. See [the toolchain guide](toolchain/README.md) for the recipe and [the test directory](test/) for procedures.

## Flash and keep a way back

Keep the rover supported with the wheels clear and the motor supply off while preparing a controller update. Before changing flash, use the pinned esptool to identify the chip and flash size, read the **whole** flash and verify a second read against its SHA-256. Keep that image and the detected flash parameters privately. It contains device configuration and must not be committed.

The compile output includes the bootloader, partition table, application and merged image; use its flash arguments for this board. A backup can be restored at address `0x0` with esptool and the same chip/flash parameters. Verify the written image and the firmware identity before enabling motors. The [test plan](../../docs/engineering/BJ-FTP-001/BJ-FTP-001_Firmware_Test_Plan.md) gives the backup, stop, rearm and staged hardware checks. This publication performs no flash operation on a board.

## Manuals and evidence

| Document | Read | Download |
|---|---|---|
| Requirements | [BJ-FRS-001](../../docs/engineering/BJ-FRS-001/BJ-FRS-001_Firmware_Requirements_Specification.md) | [PDF](../../docs/engineering/BJ-FRS-001_Firmware_Requirements_Specification.pdf) |
| Interfaces | [BJ-FIC-001](../../docs/engineering/BJ-FIC-001/BJ-FIC-001_Firmware_Interface_Control_Document.md) | [PDF](../../docs/engineering/BJ-FIC-001_Firmware_Interface_Control_Document.pdf) |
| Architecture | [BJ-FAD-001](../../docs/engineering/BJ-FAD-001/BJ-FAD-001_Firmware_Architecture_Description.md) | [PDF](../../docs/engineering/BJ-FAD-001_Firmware_Architecture_Description.pdf) |
| Hazard analysis | [BJ-FHA-001](../../docs/engineering/BJ-FHA-001/BJ-FHA-001_Firmware_Hazard_Analysis.md) | [PDF](../../docs/engineering/BJ-FHA-001_Firmware_Hazard_Analysis.pdf) |
| Test plan | [BJ-FTP-001](../../docs/engineering/BJ-FTP-001/BJ-FTP-001_Firmware_Test_Plan.md) | [PDF](../../docs/engineering/BJ-FTP-001_Firmware_Test_Plan.pdf) |
| Straight-motion study | [BJ-FST-001](../../docs/engineering/BJ-FST-001/BJ-FST-001_Firmware_Study_Straight_Motion.md) | [PDF](../../docs/engineering/BJ-FST-001_Firmware_Study_Straight_Motion.pdf) |

[Replay recorded wheels and sensors](https://alepistella.github.io/blackjack/blog/10-waveshare-ugv02-motion/#wheel-workbench) to inspect the correlation between feedback, acceleration, rotation and magnetic channels.

For the wider system, follow [VENTUNO Q, App Lab and ROS 2](https://alepistella.github.io/blackjack/blog/11-ventuno-q-blackjack-console/) and [the assembled Blackjack](https://alepistella.github.io/blackjack/blog/12-blackjack-in-the-metal/). The [straight-motion article](https://alepistella.github.io/blackjack/blog/13-driving-straight/) connects the wheel-control changes to the floor measurements; the [engineering index](../../docs/engineering/) links both sets of public manuals.

## Licence and defaults

The combined firmware is GPL-3.0-or-later, with upstream attribution in [NOTICE](NOTICE) and [LICENSE](LICENSE). Individual files retain their notices. The Wi-Fi examples are upstream factory defaults, not credentials for the author's network; configure the board for your own environment.
