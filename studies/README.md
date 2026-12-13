# Blackjack engineering studies

**The questions, measurements and models behind the robot, collected in one place.**

Start here for every published Blackjack study, from the original supply and cooling calculations to the board measurements and the recorded motion campaign. Each entry leads to its existing public edition and supporting material.

Index revision 1.0.0, 13 December 2026.

## Design studies

| Study | Question | Read |
|---|---|---|
| BJ-STU-001: Power supply | How should the computer and drivetrain share the battery, switching and protection path? | [Study](BJ-STU-001_power_supply_study.md) and [figures](img/BJ-STU-001/). |
| BJ-STU-002: Bay ventilation | How do fan flow, roof openings and heat load shape the enclosure cooling design? | [Study](BJ-STU-002_bay_ventilation_study.md) and [figures](img/BJ-STU-002/). |

## VENTUNO Q bench studies

These studies are published as illustrated articles with interactive tools. Their data and calculation files are also versioned in this repository.

| Study | What it covers | Read and explore |
|---|---|---|
| BJ-STU-003: Input power | Recorded boot transients, idle and workload profiles, supply-path calculations, and generation-rate/energy estimates. | [Power study](https://alepistella.github.io/blackjack/blog/05-ventuno-q-power/) and [compute-efficiency data and method](../site/assets/bench/compute-efficiency/). |
| BJ-STU-004: Temperatures and cooling | FLIR radiometry, board sensor channels and the relationship between measured workloads and observed heating. | [Thermal study](https://alepistella.github.io/blackjack/blog/06-ventuno-q-thermal/) and [radiometric data](../site/assets/bench/radiometric/). |
| BJ-STU-005: Battery budget | An interactive mission-energy calculation built from the measured board loads and explicit rover-load assumptions. | [Battery study and planner](https://alepistella.github.io/blackjack/blog/07-blackjack-battery/). |
| BJ-STU-006: LLM service investigation | The measured interruptions, investigation chain, scoped request workaround and subsequent service-image verification. | [Investigation and update](https://alepistella.github.io/blackjack/blog/08-ventuno-q-service-stops/) and [comparison records](../site/assets/bench/llm-investigation/). |
| BJ-STU-007: Thermal twin | The interactive 3D thermal model, load and cooling controls, coefficient provenance and numerical energy-balance checks. | [Thermal twin and method](https://alepistella.github.io/blackjack/blog/09-ventuno-q-thermal-twin/), [parameter ledger](../site/assets/thermal-twin/parameter-provenance.json) and [verification cases](../site/assets/thermal-twin/review.json). |

### Bench evidence and reproducibility

- [Evidence package: ZIP](../site/assets/bench/blackjack-bench-evidence-v1.zip) and [contents and reproduction notes](../site/assets/bench/README.txt).
- [Versioned bench assets](../site/assets/bench/), including compact data reductions, selected recording subsets and calculation tools.
- [Bench-study citations: BibTeX](../site/assets/bench/bench-studies.bib). Each article also gives the technical references used for its method and assumptions.

## Motion study

| Study | What it covers | Formats and evidence |
|---|---|---|
| BJ-FST-001: Straight motion of the base | Speed regulation, encoder travel scale, start/stop behaviour, drift, gyro bias, directional learning and heading hold, developed through recorded bench and floor runs. | [Full study: Markdown](../docs/engineering/BJ-FST-001/BJ-FST-001_Firmware_Study_Straight_Motion.md) / [PDF, 57 pages](../docs/engineering/BJ-FST-001_Firmware_Study_Straight_Motion.pdf); [figures and data tables](../docs/engineering/BJ-FST-001/). |

[Read the visual motion chapter](https://alepistella.github.io/blackjack/blog/13-driving-straight/) or [replay the recorded wheel and sensor channels](https://alepistella.github.io/blackjack/blog/10-waveshare-ugv02-motion/#wheel-workbench). The accompanying [UGV02 firmware, tests and toolchain](../firmware/ugv02/) and [firmware manuals](../docs/engineering/#ugv02-firmware-and-movement) connect the study to its implementation.

## Follow the wider build

The [engineering-manual index](../docs/engineering/) covers requirements, interfaces, architecture and verification for the firmware and released ROS 2 stack. The [weekly notebook](https://alepistella.github.io/blackjack/) connects these studies to the physical build and its timeline.
