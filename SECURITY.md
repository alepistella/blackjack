# Security policy

## Supported versions

The latest released version of the packages of this repository receives corrections. Earlier versions do not.

## Reporting a vulnerability

Report a vulnerability privately, through the private vulnerability reporting of the repository on GitHub (tab Security, "Report a vulnerability"). Do not open a public issue for it.

Give what is needed to reproduce it: the version, the configuration, the steps, and what an attacker gains.

## What happens next

| Step | Time from the report |
|---|---|
| Acknowledgement of the report | 7 days |
| Assessment, with a first answer on severity and plan | 30 days |
| Correction released, or a written reason why none will be | 90 days |

The report stays private until a correction is released or the 90 days have passed, whichever comes first; the reporter is credited in the release notes unless they ask otherwise.

## Scope and known limits

The robot is a research and hobby platform. Its network interfaces (the console on port 7000, the gateway on port 9090, the ROS 2 middleware) carry no authentication and are meant for a trusted local network: this is a declared and accepted risk of the present phase (BJ-HAZ-001), not a vulnerability to report. A way to defeat the stop latch, the speed limits or the watchdog of the microcontroller is in scope and is treated as the highest severity.
