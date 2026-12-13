# The engineering record

Follow the decisions all the way from requirements to interfaces, implementation and recorded motion. Each document is available as readable Markdown and a paginated Blackjack PDF.

The [study index](../../studies/README.md) collects the supply, cooling, power, thermal, battery, service-investigation and motion studies in one place.

## Choose a starting point

| If you want to understand | Start here |
|---|---|
| How the rover holds a line | [The motion article](https://alepistella.github.io/blackjack/blog/13-driving-straight/), then the [57-page BJ-FST-001 study](BJ-FST-001_Firmware_Study_Straight_Motion.pdf). |
| How the base controller works | [The UGV02 article](https://alepistella.github.io/blackjack/blog/10-waveshare-ugv02-motion/), then the firmware architecture, interfaces and test plan below. |
| How App Lab, ROS 2 and the microcontrollers communicate | [The VENTUNO Q article](https://alepistella.github.io/blackjack/blog/11-ventuno-q-blackjack-console/), then [BJ-SRM-001](BJ-SRM-001/BJ-SRM-001_Software_Reference_Manual.md) and [BJ-ICD-001](BJ-ICD-001/BJ-ICD-001_Interface_Control_Document.md). |
| How the enclosure became a real robot | [The physical-build article](https://alepistella.github.io/blackjack/blog/12-blackjack-in-the-metal/) and the [design rationale](../DESIGN_RATIONALE.md). |

The articles introduce the decisions visually; the manuals retain the definitions, equations, procedures and evidence needed to follow them in detail.

## UGV02 firmware and movement

These six public editions accompany WV 0.96 BJ 0.9.9 and the December motion campaign. The study retains the named earlier builds so the development path can be checked against its evidence.

| Document | Read here | Download |
|---|---|---|
| Firmware architecture | [Markdown](BJ-FAD-001/BJ-FAD-001_Firmware_Architecture_Description.md) | [PDF](BJ-FAD-001_Firmware_Architecture_Description.pdf) |
| Firmware hazard analysis | [Markdown](BJ-FHA-001/BJ-FHA-001_Firmware_Hazard_Analysis.md) | [PDF](BJ-FHA-001_Firmware_Hazard_Analysis.pdf) |
| Firmware interfaces | [Markdown](BJ-FIC-001/BJ-FIC-001_Firmware_Interface_Control_Document.md) | [PDF](BJ-FIC-001_Firmware_Interface_Control_Document.pdf) |
| Firmware requirements | [Markdown](BJ-FRS-001/BJ-FRS-001_Firmware_Requirements_Specification.md) | [PDF](BJ-FRS-001_Firmware_Requirements_Specification.pdf) |
| Straight-motion study | [Markdown](BJ-FST-001/BJ-FST-001_Firmware_Study_Straight_Motion.md) | [PDF](BJ-FST-001_Firmware_Study_Straight_Motion.pdf) |
| Firmware test plan | [Markdown](BJ-FTP-001/BJ-FTP-001_Firmware_Test_Plan.md) | [PDF](BJ-FTP-001_Firmware_Test_Plan.pdf) |

The [firmware source, tests and toolchain](../../firmware/ugv02/) provide the implementation and repeatable host checks. The [motion article](https://alepistella.github.io/blackjack/blog/13-driving-straight/) provides the visual route through the study and recorded-data replay.

## Released ROS 2 and App Lab software

The existing software manuals describe the released ROS 2 and Console baseline. They remain unchanged in this chapter. Browse the [manual map in the project README](../../README.md#engineering-manuals) for their Markdown and PDF editions, including the reference manual, requirements, interfaces, hazards and verification plan.
