# Blackjack Rover

<img src="docs/images/blackjack-lettering-spray.png" alt="BLACKJACK in spray-painted stencil lettering" width="640">

**An engineering project exploring physical AI with Arduino VENTUNO Q, Qualcomm Dragonwing IQ8, Waveshare UGV02 and ROS 2.**

Blackjack started with a question: what can a neural model do when it has a real body? A robot that can observe, retain context, interpret an instruction and act is a good way to find out.

I chose the VENTUNO Q for its compute and software ecosystem, then designed the enclosure around a Waveshare base. Now the mechanical design and bench studies have a software counterpart: a ROS 2 stack with supervised startup, command ownership and recovery.

[Weekly engineering notebook](https://alepistella.github.io/blackjack/) · [System architecture](#system-architecture) · [Design rationale](docs/DESIGN_RATIONALE.md) · [Power supply study](studies/BJ-STU-001_power_supply_study.md) · [Build roadmap](ROADMAP.md)

![CAD-based render of Blackjack Rover on the UGV02 chassis with the optional roof turret](docs/images/blackjack_render_assembled.jpg)

*Blackjack Rover design render with the optional roof turret.*

[All engineering studies: design, bench measurements and motion](studies/README.md).

## Blackjack takes shape

![Blackjack with its painted sheet-metal cover mounted on the Waveshare UGV02](site/assets/birth/blackjack-built.jpg)

*The physical build: the enclosure fitted to the rover, with the slotted faces and the 21 side cutout.*

The cover is now fitted, painted and mounted. Under it, the Waveshare controller has gained a measurable motion pipeline: wheel feedback, motor maps, heading hold and terrain-specific calibration, with the recorded trials that explain each choice.

[The physical build](https://alepistella.github.io/blackjack/blog/12-blackjack-in-the-metal/) · [VENTUNO Q and ROS 2](https://alepistella.github.io/blackjack/blog/11-ventuno-q-blackjack-console/) · [UGV02 firmware and tests](firmware/ugv02/) · [Straight-motion study: PDF](docs/engineering/BJ-FST-001_Firmware_Study_Straight_Motion.pdf) / [Markdown](docs/engineering/BJ-FST-001/BJ-FST-001_Firmware_Study_Straight_Motion.md)

The new chapter follows four parts of the same robot:

| Explore | What you can see and inspect |
|---|---|
| [Waveshare UGV02: motion and firmware](https://alepistella.github.io/blackjack/blog/10-waveshare-ugv02-motion/) | Regulator choices, motor maps, adaptive gains and terrain calibration, with a wheel replay synchronised to recorded sensor channels. |
| [VENTUNO Q: App Lab, Console and ROS 2](https://alepistella.github.io/blackjack/blog/11-ventuno-q-blackjack-console/) | The Linux-to-STM32-to-ESP32 communication path, manual/ROS ownership, odometry, gamepad controls and onboard status displays. |
| [Blackjack, in the metal](https://alepistella.github.io/blackjack/blog/12-blackjack-in-the-metal/) | The enclosure from Fusion to fitting, paint and assembly, with photos and video of the real build. |
| [Dead or alive, you're going straight](https://alepistella.github.io/blackjack/blog/13-driving-straight/) | The floor campaign, starts and stops, heading corrections and the measurements behind the firmware changes. |

Start with the articles for the visual story, then follow the recorded runs, source and manuals where you want the detail. The [UGV02 firmware guide](firmware/ugv02/#version-compatibility) identifies the host interface needed for the newly published base firmware; the ROS 2 and App Lab source below remains the released 0.9.0 baseline.

## Software release 0.9.0

A controlled path from the App Lab console to the drivetrain: four ROS 2 Jazzy packages, a supervisor and microcontroller firmware 0.6.2. The supervisor hands link ownership between the console and ROS 2; tests exercise normal operation, lost feedback, a silent sketch and low battery.

**11 quality-gate steps passed · 240 tests passed in the ROS 2 image · 92% combined line and branch coverage for `blackjack_base`.** One test skipped in the ROS image passes in the full-tree gate. All four packages declare **REP 2004 Quality Level 4**.

The VENTUNO Q bench checks cover startup, configuration, health reporting and matrix operation with firmware 0.6.2 and the App Lab console.

[Explore the driver and tests](ros2_ws/src/blackjack_base/) · [Console and firmware](apps/blackjack-console/) · [Repeat the checks](CONTRIBUTING.md) · [Engineering manuals](#engineering-manuals)

## System architecture

Linux runs ROS 2; the STM32H5 relays commands and feedback to the UGV02 controller over UART. Router Bridge connects the two processors, with explicit supervision and a microcontroller watchdog.

The diagram shows the wider platform, including the planned depth camera, RTK and LTE interfaces. The [software reference manual](docs/engineering/BJ-SRM-001/BJ-SRM-001_Software_Reference_Manual.md#3-the-system-in-one-page) shows the implemented graph.

![Target architecture showing the depth camera, GNSS RTK and LTE connections to the Dragonwing IQ8, the UGV02 motor controller and the STM32H5 experiment for heading control and GNSS timing](docs/images/architecture.svg)

**Compute, perception and motion.** Arduino App Lab, Qualcomm AI Hub and ROS 2 are the starting points. Runtime and SDK support are checked against the actual board and OS release. The next experiments connect perception to motion while recording latency, power and temperature.

[Software ecosystem and compatibility](https://alepistella.github.io/blackjack/blog/02-inside-blackjack/#software-stack) · [RTK and LTE](ROADMAP.md#rtk-and-lte-bring-up) · [STM32H5 heading control](ROADMAP.md#stm32h5-heading-control)

## Mechanical integration

![Exploded CAD-based render showing the enclosure, electronics and stock chassis as separate assemblies](docs/images/blackjack_render_exploded.jpg)

The enclosure is my Fusion design: **one 2 mm sheet, nine bends**, laser cut and folded. The adapter reuses the UGV02 mounting points, so the installation is reversible.

Cooling shaped the design too. Comparing a perforated roof with seven slots raised the modelled outside-temperature threshold from 22 to 33 °C in the same 25 W direct-sun case. That comparison is why the bay fan exhausts through slots.

[Why this enclosure](docs/DESIGN_RATIONALE.md) · [Cooling calculations and layouts](studies/BJ-STU-002_bay_ventilation_study.md)

| Roof ventilation | Side-panel opening |
| --- | --- |
| ![CAD view of the slotted roof vent above the bay fan in the BJ-P02 cover](docs/images/blackjack_cooling_roof_slots.png) | ![Render of the 21 cutout in the BJ-P02 side panel](docs/images/blackjack_render_detail_21.jpg) |
| The 40 mm bay fan exhausts through seven roof slots. | The side cutout is one of the air inlets. |

The roof accepts a turret or lidar; the rear plate provides for a GNSS antenna, and the cover includes the LTE antenna opening. Room to grow without redesigning the deck.

[Accessory mounting interfaces](docs/DESIGN_RATIONALE.md#room-to-grow)

| Rear GNSS antenna | Side LTE antenna |
| --- | --- |
| ![CAD close-up of the GNSS antenna on the BJ-P03 rear plate](docs/images/blackjack_gnss_rear_plate.png) | ![CAD close-up of the right-angle LTE antenna on the side of the BJ-P02 cover](docs/images/blackjack_lte_side_antenna.png) |
| The antenna sits on BJ-P03 behind the deck. | The antenna passes through BJ-P02 and folds back along the side panel. |

## Electrical design and bench verification

One switch for the computer and drivetrain, with a fused branch to the VENTUNO Q. The power study compares four supply architectures and checks voltage range, current demand and the battery module's switching path.

![Candidate power topology showing the switched battery rail supplying the UGV02 motor driver and a fused branch to the VENTUNO Q](docs/images/power-path.svg)

The shared rail is the candidate shown here. Its final sizing follows the installed module ratings and combined-load measurements.

[Supply architecture and current budget](studies/BJ-STU-001_power_supply_study.md) · [Recorded board-power measurements](https://alepistella.github.io/blackjack/blog/05-ventuno-q-power/) · [Interactive thermal twin](https://alepistella.github.io/blackjack/blog/09-ventuno-q-thermal-twin/)

## Engineering standards and traceability

Requirements, design decisions and verification share identifiers. The point is practical: every result should lead back to the setup and decision behind it.

| Discipline | Reference | Application |
| --- | --- | --- |
| Requirements | [ISO/IEC/IEEE 29148](https://www.iso.org/standard/72089.html) | Write requirements that can be checked by inspection, analysis or test. |
| Mechanical drawings | [ISO 129-1](https://www.iso.org/standard/64007.html) | Define how dimensions and tolerances are presented on fabrication drawings. |
| Electrical documentation | [IEC 60617](https://webstore.iec.ch/en/publication/2723) | Use standard graphical symbols in electrical schematics. |
| Harness workmanship | IPC/WHMA-A-620 | Use a reference for wire terminations, crimps and workmanship inspection. |
| ROS 2 interfaces | [REP 103](https://github.com/ros-infrastructure/rep/blob/master/rep-0103.rst) and [REP 105](https://github.com/ros-infrastructure/rep/blob/master/rep-0105.rst) | Establish units, axis conventions and the roles of frames such as `base_link` and `odom`. |

I set the requirements, make the engineering decisions and review releases, with AI tools assisting modelling, analysis and documentation. The record separates manufacturer data, calculations and physical measurements.

## Engineering manuals

Follow the project from operating scenarios to requirements, interfaces, code and tests. Read on GitHub or download the paginated edition.

| Manual | Formats | Contents |
|---|---|---|
| Software reference manual - BJ-SRM-001 | [Markdown](docs/engineering/BJ-SRM-001/BJ-SRM-001_Software_Reference_Manual.md) · [PDF](docs/engineering/BJ-SRM-001_Software_Reference_Manual.pdf) | Packages, nodes, topics, parameters, frames and state machines. |
| Concept of operations - BJ-CON-001 | [Markdown](docs/engineering/BJ-CON-001/BJ-CON-001_Concept_of_Operations.md) · [PDF](docs/engineering/BJ-CON-001_Concept_of_Operations.pdf) | Operating modes, user interactions and rover scenarios. |
| Software requirements - BJ-SRS-001 | [Markdown](docs/engineering/BJ-SRS-001/BJ-SRS-001_Software_Requirements_Specification.md) · [PDF](docs/engineering/BJ-SRS-001_Software_Requirements_Specification.pdf) | Identified requirements and their verification methods. |
| Interface control document - BJ-ICD-001 | [Markdown](docs/engineering/BJ-ICD-001/BJ-ICD-001_Interface_Control_Document.md) · [PDF](docs/engineering/BJ-ICD-001_Interface_Control_Document.pdf) | Messages, services, protocols, units and interfaces. |
| Hazard analysis and software FMEA - BJ-HAZ-001 | [Markdown](docs/engineering/BJ-HAZ-001/BJ-HAZ-001_Hazard_Analysis_and_Software_FMEA.md) · [PDF](docs/engineering/BJ-HAZ-001_Hazard_Analysis_and_Software_FMEA.pdf) | Hazards, failure modes and the controls used to contain them. |
| Verification and validation plan - BJ-VVP-001 | [Markdown](docs/engineering/BJ-VVP-001/BJ-VVP-001_Verification_and_Validation_Plan.md) · [PDF](docs/engineering/BJ-VVP-001_Verification_and_Validation_Plan.pdf) | Test procedures and acceptance criteria. |
| Software development plan - BJ-SDP-001 | [Markdown](docs/engineering/BJ-SDP-001/BJ-SDP-001_Software_Development_Plan.md) · [PDF](docs/engineering/BJ-SDP-001_Software_Development_Plan.pdf) | Development process, change control and quality checks. |
| Anomaly log - BJ-ANM-001 | [Markdown](docs/engineering/BJ-ANM-001/BJ-ANM-001_Anomaly_Log.md) · [PDF](docs/engineering/BJ-ANM-001_Anomaly_Log.pdf) | Recorded observations, investigations and corrective changes. |

### UGV02 firmware manuals

Six companion documents connect the controller requirements to its interfaces, architecture and checks. The 57-page straight-motion study follows the recorded trials and explains how the control strategy evolved. The [engineering document index](docs/engineering/) provides a route through both the firmware and ROS 2 manuals.

| Manual | Markdown | PDF |
|---|---|---|
| Firmware architecture | [Markdown](docs/engineering/BJ-FAD-001/BJ-FAD-001_Firmware_Architecture_Description.md) | [PDF](docs/engineering/BJ-FAD-001_Firmware_Architecture_Description.pdf) |
| Firmware hazard analysis | [Markdown](docs/engineering/BJ-FHA-001/BJ-FHA-001_Firmware_Hazard_Analysis.md) | [PDF](docs/engineering/BJ-FHA-001_Firmware_Hazard_Analysis.pdf) |
| Firmware interfaces | [Markdown](docs/engineering/BJ-FIC-001/BJ-FIC-001_Firmware_Interface_Control_Document.md) | [PDF](docs/engineering/BJ-FIC-001_Firmware_Interface_Control_Document.pdf) |
| Firmware requirements | [Markdown](docs/engineering/BJ-FRS-001/BJ-FRS-001_Firmware_Requirements_Specification.md) | [PDF](docs/engineering/BJ-FRS-001_Firmware_Requirements_Specification.pdf) |
| Straight-motion study | [Markdown](docs/engineering/BJ-FST-001/BJ-FST-001_Firmware_Study_Straight_Motion.md) | [PDF](docs/engineering/BJ-FST-001_Firmware_Study_Straight_Motion.pdf) |
| Firmware test plan | [Markdown](docs/engineering/BJ-FTP-001/BJ-FTP-001_Firmware_Test_Plan.md) | [PDF](docs/engineering/BJ-FTP-001_Firmware_Test_Plan.pdf) |

## Quality of the ROS 2 packages (REP 2004)

All four packages declare **Quality Level 4** at version 0.9.0. The table shows the requirement-by-requirement assessment; each linked declaration provides the evidence. Higher overall levels also require a stable release.

| Requirement | `blackjack_base` | `blackjack_interfaces` | `blackjack_description` | `blackjack_bringup` |
|---|---|---|---|---|
| 1.i Version scheme | Level 1 | Level 1 | Level 1 | Level 1 |
| 1.ii Version stability | Level 4 only | Level 4 only | Level 4 only | Level 4 only |
| 1.iii Public interface declared | Level 1 | Level 1 | Level 1 | Level 1 |
| 1.iv Stability of the interface | Level 1 from 1.0.0 | Level 1 from 1.0.0 | Level 1 from 1.0.0 | Level 1 from 1.0.0 |
| 1.v Binary interface | not applicable | Level 1 from 1.0.0 | not applicable | not applicable |
| 2.i Change requests | Level 1 | Level 1 | Level 1 | Level 1 |
| 2.ii Origin of the contributions | Level 1 | Level 1 | Level 1 | Level 1 |
| 2.iii Peer review | Level 2 | Level 2 | Level 2 | Level 2 |
| 2.iv Continuous integration | Level 2 | Level 2 | Level 2 | Level 2 |
| 2.v Documentation of a change | Level 1 | Level 1 | Level 1 | Level 1 |
| 3.i Documentation of each feature | Level 1 | Level 1 | Level 1 | Level 1 |
| 3.ii Documentation of the public interface | Level 2 | Level 1 | Level 1 | Level 1 |
| 3.iii Licence | Level 1 | Level 1 | Level 1 | Level 1 |
| 3.iv Copyright | Level 1 | Level 1 | Level 1 | Level 1 |
| 3.v Quality declaration | Level 2 | Level 2 | Level 2 | Level 2 |
| 4.i Tests of the features | Level 2 | Level 1 | Level 2 | Level 2 |
| 4.ii Tests of the public interface | Level 2 | Level 1 | Level 2 | Level 2 |
| 4.iii Coverage | Level 2 | not applicable | not applicable | Level 3 |
| 4.iv Performance | Level 2 | not applicable | not applicable | Level 2 |
| 4.v Style and static analysis | Level 1 | Level 3 | Level 3 | Level 2 |
| 5.i ROS dependencies | Level 3 | Level 1 | Level 3 | Level 3 |
| 5.iii Other dependencies | Level 3 | Level 1 | Level 1 | Level 3 |
| 6 Platforms | Level 2, the Linux devices of the rover apart | Level 1: built on the three tier 1 platforms | Level 1: built on the three tier 1 platforms | Linux launch tested; Windows build, model and launch-argument checks passed; full Windows launch not exercised |
| 7 Security | Level 2 | Level 2 | Level 2 | Level 2 |

Declarations: [blackjack_base](ros2_ws/src/blackjack_base/QUALITY_DECLARATION.md), [blackjack_interfaces](ros2_ws/src/blackjack_interfaces/QUALITY_DECLARATION.md), [blackjack_description](ros2_ws/src/blackjack_description/QUALITY_DECLARATION.md), [blackjack_bringup](ros2_ws/src/blackjack_bringup/QUALITY_DECLARATION.md).

## Related ROS 2 work

The spark came from **Dum-e**: a small neural controller whose weights were written directly by a language model. Recorded Gazebo runs show how successive revisions changed its behaviour, from circling to finding a doorway. Blackjack takes that curiosity onto a larger physical platform.

[The experiment](https://alepistella.github.io/dum-e/written-in-weights.html) · [Reproduce it](https://alepistella.github.io/dum-e/reproduce.html) · [Recorded results](https://alepistella.github.io/dum-e/results.html)

## Licensing

See [licensing and attribution](LICENSING.md) for the terms that apply to documentation, code and renderings.
