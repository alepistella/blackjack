# BJ-SDP-001 Software Development Plan

| Field | Value |
|---|---|
| Document | BJ-SDP-001 |
| Title | Blackjack Rover - Software development plan |
| Revision | 1.0.0 |
| Date | 2026-11-28 |
| Status | APPROVED, baseline |
| Prepared by | AI agent of the project, on the direction of Alessandro Pistella |
| Approved by | Alessandro Pistella, 2026-11-28, with the corrections of the independent review BJ-RVW-001 applied on his delegation |
| Reference standard | ISO/IEC/IEEE 12207, software life cycle processes (used as the map of the processes; tailored, see chapter 3) |

## Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1.0 | 2026-11-27 | First issue, for the requirements review |
| 1.0.0 | 2026-11-28 | Baseline. Corrections of the independent review BJ-RVW-001: every gate decided by the owner, review records, verification of the sketch on the host, branch and transition coverage, anomaly log, process requirements taken over from BJ-SRS-001, interface tables checked against the running system |

## 1. Purpose

This plan says how the software of the rover is specified, built, verified and released, who decides what, and what "done" means. It was asked by Alessandro Pistella on 2026-11-27 (D-121): a specification before the code, a test for every requirement, the method of an industrial robotics project applied to this rover.

## 2. Life cycle

A V-model. Each level of the left side is verified by the level of the right side at the same height.

| Left side, defines | Document | Right side, verifies | Evidence |
|---|---|---|---|
| What the users need | BJ-CON-001 | Acceptance on the rover | acceptance record |
| What the software shall do | BJ-SRS-001, BJ-HAZ-001 | System tests and bench demonstrations | BJ-VVR |
| How it is structured, where it runs | BJ-SAD-001, BJ-ICD-001 | Integration tests in the container | BJ-VVR |
| Each machine and module | code documentation, state tables | Unit and component tests | BJ-VVR |

Risk reduction comes first: what is not known about the hardware is measured on the bench before the requirements are written (record EV-1).

## 3. Tailoring

| Practice | Kept | Why |
|---|---|---|
| Requirements with identifiers, parents and verification methods | yes | they are what the tests verify |
| Hazard analysis | yes, FMEA method | the rover moves; no claim of compliance with a safety standard |
| Architecture description with views, interface control document | yes | two processors, three languages, one exclusive channel |
| Traceability requirement to test, enforced by a tool | yes | the only way to keep it true |
| Reviews at the gates | yes, four | chapter 6 |
| Independent verification team | no | one-person project; replaced by the quality gate, by an independent review of the documents at each baseline (a reviewer who did not write them, record BJ-RVW) and by the acceptance of the owner |
| Formal change control board | no | changes go through the decision register of the project and the revision of the documents |
| Certified tools, safety integrity levels | no | development platform, not a product |
| Separate documents for each test level | no | one verification plan, one report per campaign |

## 4. Roles

| Role | Who | Decides |
|---|---|---|
| Owner and chief engineer | Alessandro Pistella | requirements baseline, acceptance, every decision recorded in the decision register of the project, what is published |
| Development and verification | AI agents of the project, under written rules | nothing on their own: they propose, build, test and report |
| Independent reviewer | an agent with no part in the writing, briefed as a senior robotics systems engineer | nothing: it reports findings; the owner decides the dispositions or delegates them |

Every decision cites who took it. A proposal of an agent becomes a decision only when the owner accepts it.

## 5. Documents

Markdown sources in `docs/engineering/<id>/`, rendered with the identity kit of `docs/brand/blackjack/`. A document has a status: DRAFT, CHECKED (compared with its reference standard, the standards table of the project), APPROVED (by the owner). Revisions follow semantic versioning; a baseline is revision 1.0.0.

| Id | Document |
|---|---|
| BJ-SDP-001 | this plan |
| BJ-CON-001 | concept of operations |
| BJ-SRS-001 | software requirements specification |
| BJ-HAZ-001 | hazard analysis and software FMEA |
| BJ-ICD-001 | interface control document |
| BJ-SAD-001 | software architecture description |
| BJ-VVP-001 | verification and validation plan |
| BJ-VVR-nnn | verification reports |
| BJ-RVW-nnn | review records: findings, dispositions, actions |
| BJ-ANM-001 | anomaly log |

## 6. Reviews

| Review | Input | Question | Decided by |
|---|---|---|---|
| Requirements review | BJ-CON, BJ-SRS, BJ-HAZ, BJ-ICD | are these the right requirements, and can each be verified? | the owner |
| Design review | BJ-SAD, BJ-ICD frozen, BJ-VVP | does the design meet every requirement, and is every test planned? | the owner |
| Test readiness review | code, quality gate passed, bench procedure | is it safe and useful to go on the rover? | the owner |
| Acceptance | BJ-VVR | is every requirement verified, and what is left open? | the owner |

Every review leaves a record BJ-RVW-nnn with its findings, the disposition of each (accepted, accepted in part, rejected with the reason) and the action taken. The revision history of a document cites the record that changed it. The owner may delegate the dispositions; the record says so.

## 7. Implementation rules

- Test first: the tests of a requirement are written from the requirement, before the code.
- Rules of construction of the machines: BJ-SAD-001 (one class per physical object or channel, common state numbering, one function to change state, declared transitions, no blocking instruction, log in four fields).
- Coding standards: the standards table of the project (PEP 8, PEP 257, PEP 484 with the ROS 2 choices; ROS 2 C++ style; Google TypeScript style).
- Every source file carries SPDX licence and copyright lines.

## 8. Verification

| Level | What | Where |
|---|---|---|
| Unit | every module alone, no ROS; the logic of the sketch (stop latch, watchdog, allow-list, limits) as C++ with no dependency on the hardware, built and tested on the host | host and container |
| Component | a machine against a simulated base or router; recorded data of the real base replayed | host and container |
| Integration | the nodes together, `launch_testing` | container |
| System, hardware in the loop | bench procedure on the rover, tracks off the ground | the rover |

Every automatic test names the requirements it verifies. A tool builds the traceability matrix and fails when a requirement verified by test has no test, when a test names no requirement, or when it names one that does not exist. The same tool checks, in both directions, the table of hazards against requirements of BJ-HAZ-001 and the table of scenarios against requirements of BJ-SRS-001.

The behaviour of the sketch on the microcontroller is verified by demonstration on the rover, with a written procedure and a recorded result. The tables of BJ-ICD-001 chapter 3 have a machine-readable source; an integration test compares it with the topics, types and quality of service of the running system.

## 9. Quality gate

One script, run in the container: formatters (`ruff format`, `clang-format`, Prettier), linters (`flake8` and `pydocstyle` through `ament_lint`, because they are the ones ROS 2 packages are checked with; `cpplint`, `cppcheck`, ESLint), type checks (`mypy` strict, TypeScript strict), unit, component and integration tests, coverage, traceability, SPDX. Nothing is reported as done unless the gate passes; its output is part of the verification report.

## 10. Configuration management

- One private repository, `blackjack-ws`, source of truth; the public repository receives only what the owner approves (the publication list of the project).
- Semantic versioning and a changelog for every package, for the sketch and for the console.
- A release records its configuration: image digest, version of every package, firmware of the sketch, firmware found on the base.
- Third-party source is copied into the repository with licence and origin (D-099); binary packages are listed with their versions.
- Superseded files are kept in an archive folder of the repository, never deleted.

## 11. Definition of done

A requirement is done when: its tests exist and name it; the code passes the quality gate, which includes the check of the interfaces against BJ-ICD-001; its bench demonstration, if any, is recorded; the documents that describe it are updated; the state is saved in the state log of the project.

## 12. Process requirements

Taken over from BJ-SRS-001 revision 0.2.0, where they were numbered as software requirements. They are verified by the quality gate or by inspection at each release.

| Id | Requirement | Verified by |
|---|---|---|
| BJ-SDP-PRC-001 | Every requirement of BJ-SRS-001 verified by test is named by at least one automatic test, and every automatic test names at least one requirement. | traceability tool |
| BJ-SDP-PRC-002 | Coverage of the tests: at least 90 % of the lines and 80 % of the branches of `core`, `channels`, `machines`, `models` and of the host-built logic of the sketch; at least 80 % of the lines of the ROS nodes; every declared transition of every machine exercised (values TBC at the first report). | coverage report in the gate |
| BJ-SDP-PRC-003 | The code passes the formatters, linters and type checks of chapter 9 with no finding. | quality gate |
| BJ-SDP-PRC-004 | Every source file carries its SPDX licence and copyright lines. | quality gate |
| BJ-SDP-PRC-005 | Every ROS package documents its interfaces (topics, services, parameters, frames) in its README, consistent with BJ-ICD-001. | inspection |
| BJ-SDP-PRC-006 | Every release records its configuration: image digest, version of every package, firmware of the sketch, firmware found on the base. | inspection |
| BJ-SDP-PRC-007 | Third-party source code used by the system is copied into the repository with its licence and its origin; binary packages are listed with their versions. | inspection |

## 13. Anomalies

Anything seen on the bench or in a test that is not explained goes into the anomaly log BJ-ANM-001 with an identifier, the date, where it was seen, its state (OPEN, EXPLAINED, CLOSED) and what closed it. An open anomaly that touches a hazard of BJ-HAZ-001 blocks the test readiness review.
