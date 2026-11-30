# Blackjack Rover

<img src="docs/images/blackjack-lettering-spray.png" alt="BLACKJACK in spray-painted stencil lettering" width="640">

**An engineering project exploring physical AI with Arduino VENTUNO Q, Qualcomm Dragonwing IQ8, Waveshare UGV02 and ROS 2.**

The Qualcomm Dragonwing IQ8 (QCS8275) brings Linux and a dedicated neural processing unit to a mobile platform, alongside an STM32H5 for real-time control. Blackjack uses a stock Waveshare UGV02 as the integration platform. The larger question is what neural models can do when they can observe, retain context, interpret an instruction and act through a physical robot. The first chapter establishes the platform and a recorded robotics baseline. Later experiments will investigate perception, interaction, task planning and bounded neural control, with workload support, latency, energy and thermal limits measured rather than inferred from the compute rating. [VENTUNO Q hardware reference](https://docs.arduino.cc/hardware/ventuno-q/).

The mechanical design and power studies now have a software counterpart: a ROS 2 base with supervised startup, explicit command ownership and recovery. The UGV02 provides a drivetrain, motor controller and battery module, with manufacturer CAD for the mounting interface. Reusing that base focuses the initial integration on mounting the board, powering it from the rover battery and connecting ROS 2 to the motor controller. [Mounting rationale](docs/DESIGN_RATIONALE.md#nothing-drilled-in-the-chassis).

[Weekly engineering notebook](https://alepistella.github.io/blackjack/) · [System architecture](#system-architecture) · [Design rationale](docs/DESIGN_RATIONALE.md) · [Power supply study](studies/BJ-STU-001_power_supply_study.md) · [Build roadmap](ROADMAP.md)

![CAD-based render of Blackjack Rover on the UGV02 chassis with the optional roof turret](docs/images/blackjack_render_assembled.jpg)

*Blackjack Rover design render with the optional roof turret.*

## Software release 0.9.0

The software gives the platform a controlled path from a console command to the base. A supervisor manages the ROS 2 hardware nodes and hands ownership of the link between the App Lab console and the ROS 2 stack. System tests exercise loss of feedback, a silent sketch and a low battery, alongside normal operation.

Four ROS 2 Jazzy packages provide the driver, interfaces, robot model and bringup. The release includes the App Lab console and microcontroller firmware 0.6.2. On a clean clone, the quality gate passes all eleven steps; the ROS 2 test image reports 236 passed and 1 skipped, with 92% combined line and branch coverage for `blackjack_base`. The firmware/Python header comparison skipped in that image runs successfully in the full-tree gate. [Repeat the checks](CONTRIBUTING.md).

The four packages declare REP 2004 Quality Level 4; the requirement-by-requirement table is [below](#quality-of-the-ros-2-packages-rep-2004).

The release was loaded on the VENTUNO Q with the rover base switched off. The recorded checks cover node startup, firmware identification, configuration and health reporting. The matrix animation has also been checked visually. Earlier revisions were exercised on the stand; motion, stop behaviour and floor odometry for this exact release remain hardware acceptance checks.

[Driver and tests](ros2_ws/src/blackjack_base/) · [Console and firmware](apps/blackjack-console/) · [Software reference manual](docs/engineering/BJ-SRM-001_Software_Reference_Manual.pdf) · [Contributing and test commands](CONTRIBUTING.md)

## System architecture

The initial architecture below sets out the platform and its expansion interfaces. The first mechanical build already provides for GNSS RTK and LTE, whose commissioning follows the base checks. Software 0.9.0 implements the base link through the VENTUNO Q's two processors: Linux/ROS 2 uses Router Bridge to reach the STM32H5 sketch, which relays JSON commands and feedback over UART D1/D0 to the stock UGV02 controller. This keeps ownership, supervision and the microcontroller watchdog explicit before navigation is introduced. [Current software graph and interfaces](docs/engineering/BJ-SRM-001/BJ-SRM-001_Software_Reference_Manual.md#3-the-system-in-one-page).

![Target architecture showing the depth camera, GNSS RTK and LTE connections to the Dragonwing IQ8, the UGV02 motor controller and the STM32H5 experiment for heading control and GNSS timing](docs/images/architecture.svg)

**Host and base interface.** The software design starts with the VENTUNO Q Ubuntu and Arduino App Lab workflows, Qualcomm AI Hub model assets and ROS 2 Jazzy. Qualcomm AI Engine Direct (QNN), QRB ROS packages and Qualcomm Intelligent Robotics (QIR) SDK components enter through a board/OS/release compatibility check. The current QRB inference README lists IQ-9075 EVK, and the July 2026 QIR SDK 2.6.1 notes do not include IQ8 Beta EVK for that release; those references are not evidence of out-of-box VENTUNO Q support. [Software architecture and benchmark protocol](https://alepistella.github.io/blackjack/blog/02-inside-blackjack/#software-stack). The implemented base node translates velocity commands into the UGV02 controller's JSON protocol through Router Bridge and the microcontroller UART relay. It uses wheel encoder feedback for odometry and publishes IMU data from the controller. Wheel slip during skid steering makes odometry accuracy a validation item, particularly in turns. This gives teleoperation and navigation a common drive interface, with the chassis protocol contained in the base node.

**Perception and compute.** The front depth camera supplies range data over USB. Checking that stream separately from navigation makes it possible to distinguish a sensor or driver fault from a mapping or localisation fault. The first workload selected for the NPU is camera-based object detection as a ROS 2 node. To characterise it on the rover, the test plan calls for recording the model and runtime configuration, latency from image receipt to detection publication, and board input power with the drive stack running. [Bring-up sequence and extensions](ROADMAP.md).

**Positioning and connectivity.** When positioning is commissioned, the ZED-F9P computes the RTK position. Linux uses the SIM7672E LTE connection to fetch corrections from an NTRIP caster and forwards RTCM data to the receiver. The real-time experiment uses the receiver's time pulse as a hardware timing reference for motion measurements on the STM32H5. A local IMU supplies the measurements for the separate heading correction loop. [RTK and LTE bring-up](ROADMAP.md#rtk-and-lte-bring-up) · [STM32H5 heading control](ROADMAP.md#stm32h5-heading-control).

## Mechanical integration

![Exploded CAD-based render showing the enclosure, electronics and stock chassis as separate assemblies](docs/images/blackjack_render_exploded.jpg)

The adapter uses mounting points already present in the UGV02 deck. Their positions come from the manufacturer's CAD, so the mounting interface is defined against the chassis geometry and the installation is reversible. [Adapter design rationale](docs/DESIGN_RATIONALE.md#nothing-drilled-in-the-chassis).

The enclosure is developed from a single 2 mm sheet with nine bends and a flat blank of 285.2 × 241.1 mm. A single blank avoids welded joints and keeps fabrication to laser cutting and press brake operations. That production route constrains the geometry. The openings must lie in the plane of the blank, the unfolded panels must fit without overlap, and adjacent panels must clear one another at bends. [Sheet-metal design rationale](docs/DESIGN_RATIONALE.md#one-sheet-no-welds).

I first checked whether the perforated cover could cool the board without a bay fan. The model predicted a rise of about 50 °C above ambient at 15 W, even in shade. Adding a fan under the same grille gave a conservative outside temperature limit of 34 °C in shade and 22 °C in direct sun at 25 W. I kept the fan and replaced the holes above it with seven slots. That raised the estimated threshold in the same sun case to 33 °C. The [ventilation study](studies/BJ-STU-002_bay_ventilation_study.md) shows the three layouts, the assumptions and the tests planned for the assembled rover.

| Roof ventilation | Side-panel opening |
| --- | --- |
| ![CAD view of the slotted roof vent above the bay fan in the BJ-P02 cover](docs/images/blackjack_cooling_roof_slots.png) | ![Render of the 21 cutout in the BJ-P02 side panel](docs/images/blackjack_render_detail_21.jpg) |
| The 40 mm bay fan exhausts through seven roof slots. | The side cutout is one of the air inlets. |

A common mounting centre lets a turret and a lidar share one roof layout as alternatives. CAD already includes the **BJ-P03 rear plate** and its ground-plane provision for the GNSS antenna, and the **LTE antenna opening in the BJ-P02 cover**. Building in those interfaces now lets positioning and connectivity be commissioned after the base works using the same deck and enclosure. [Accessory interfaces](docs/DESIGN_RATIONALE.md#room-to-grow).

| Rear GNSS antenna | Side LTE antenna |
| --- | --- |
| ![CAD close-up of the GNSS antenna on the BJ-P03 rear plate](docs/images/blackjack_gnss_rear_plate.png) | ![CAD close-up of the right-angle LTE antenna on the side of the BJ-P02 cover](docs/images/blackjack_lte_side_antenna.png) |
| The antenna sits on BJ-P03 behind the deck. | The antenna passes through BJ-P02 and folds back along the side panel. |

## Electrical design and bench verification

One switch must control power to both the computer and the drivetrain. Tapping the switched rail is the simplest of the four architectures compared in the study because it keeps the stock switching stage. Both loads would then pass through the battery module's P3 output. The design also needs to account for how the board behaves at the voltages available on a 3S bus. Arduino lists 12-24 V for the barrel input in its connector table and discusses operation below 12 V subject to the available input power. [Switching alternatives](studies/BJ-STU-001_power_supply_study.md#49-the-rover-switch) · [VENTUNO Q power inputs](studies/BJ-STU-001_power_supply_study.md#46-ventuno-q-power-inputs).

![Candidate power topology showing the switched battery rail supplying the UGV02 motor driver and a fused branch to the VENTUNO Q](docs/images/power-path.svg)

The study uses a 33 W peak from an Arduino reference workload as a design case. At 11.1 V, the board alone would draw about 2.97 A before adding the motor load. Waveshare publishes 2 A for the retail module's battery output, and the installed module revision must be identified before applying that rating to the rover. The shared rail is a candidate topology. Retaining it depends on the confirmed module ratings and measurements of the combined load. [Current budget](studies/BJ-STU-001_power_supply_study.md#5-current-budget) · [Bench test plan](studies/BJ-STU-001_power_supply_study.md#7-bench-test-plan).

## Engineering standards and traceability

Each deliverable has a reference appropriate to its discipline. Before release, I review the work against that reference and record the edition used and the reason for any deviation. Requirements have identifiers so a design decision and its verification can be traced back to the same requirement. For example, REQ-MEC-001 calls for a chassis without irreversible modifications. The adapter reuses the factory mounting holes, and the fit check compares that interface against the physical deck.

| Discipline | Reference | Application |
| --- | --- | --- |
| Requirements | [ISO/IEC/IEEE 29148](https://www.iso.org/standard/72089.html) | Write requirements that can be checked by inspection, analysis or test. |
| Mechanical drawings | [ISO 129-1](https://www.iso.org/standard/64007.html) | Define how dimensions and tolerances are presented on fabrication drawings. |
| Electrical documentation | [IEC 60617](https://webstore.iec.ch/en/publication/2723) | Use standard graphical symbols in electrical schematics. |
| Harness workmanship | IPC/WHMA-A-620 | Use a reference for wire terminations, crimps and workmanship inspection. |
| ROS 2 interfaces | [REP 103](https://github.com/ros-infrastructure/rep/blob/master/rep-0103.rst) and [REP 105](https://github.com/ros-infrastructure/rep/blob/master/rep-0105.rst) | Establish units, axis conventions and the roles of frames such as `base_link` and `odom`. |

The engineering record distinguishes manufacturer data, CAD measurements, calculations and physical test results. I set the requirements, make the engineering decisions and review releases. I use AI tools to assist with modelling, analysis and documentation.

## Engineering manuals

The public manuals connect the rover's requirements, interfaces, implementation and verification. Both formats are linked below: Markdown for reading and inspecting the source on GitHub, PDF for a paginated edition. The source documents also support the traceability and reference-manual checks.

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

## Quality of the ROS 2 packages (REP 2004)

The four packages are at version 0.9.0 and claim **Quality Level 4**. REP 2004 asks for a stable version from Level 3 upwards; version 1.0.0 follows the test of the rover on the floor. The table tells, for each requirement of REP 2004, the highest level whose text each package satisfies today. The reasons, row by row, are in the quality declaration of each package.

| Requirement | `blackjack_base` | `blackjack_interfaces` | `blackjack_description` | `blackjack_bringup` |
|---|---|---|---|---|
| 1.i Version scheme | Level 1 | Level 1 | Level 1 | Level 1 |
| 1.ii Version stability | Level 4 only | Level 4 only | Level 4 only | Level 4 only |
| 1.iii Public interface declared | Level 1 | Level 1 | Level 1 | Level 1 |
| 1.iv Stability of the interface | Level 1 from 1.0.0 | Level 1 from 1.0.0 | Level 1 from 1.0.0 | Level 1 from 1.0.0 |
| 1.v Binary interface | not applicable | Level 1 from 1.0.0 | not applicable | not applicable |
| 2.i Change requests | not yet Level 3 | not yet Level 3 | not yet Level 3 | not yet Level 3 |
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

In the separate **dum-e** project I investigated reactive navigation with a small neural network in ROS 2 and Gazebo. A language model wrote the network weights directly, then used recorded runs and activation traces to revise them. During execution, the network converted lidar inputs into motion commands. The language model's role was in development.

One recorded comparison starts both revisions from the same simulated pose. The earlier controller circles until timeout. The revised controller searches for a wall, follows it and crosses the doorway. The study documents the paired trajectories and the controller revision. It also includes a Nav2 reference configuration for selected scenarios and the individual run records. [A robot controller, written in weights](https://alepistella.github.io/dum-e/written-in-weights.html) · [Reproduction guide](https://alepistella.github.io/dum-e/reproduce.html) · [Recorded results](https://alepistella.github.io/dum-e/results.html).

## Licensing

See [licensing and attribution](LICENSING.md) for the terms that apply to documentation, code and renderings.
