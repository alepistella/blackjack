# Licensing

Copyright 2026 Alessandro Pistella.

Blackjack uses separate terms for source code, technical documentation and project media.

| Material | Licence | What you may do | What you must do |
|---|---|---|---|
| Original source code (ROS 2 packages, VENTUNO Q sketch, scripts) | Apache License 2.0 ([licence text](LICENSES/Apache-2.0.txt), also `LICENSE`) | use, modify, redistribute, also commercially | keep the copyright lines and the `NOTICE` file, state your changes |
| Documents, drawings, flat patterns, studies, diagrams, this README | Creative Commons Attribution 4.0 International ([licence text](LICENSES/CC-BY-4.0.txt)) | copy, adapt, build the parts, also commercially | give credit, link the licence, say if you changed something |
| Renderings, photographs, videos | all rights reserved ([media terms](LICENSES/LicenseRef-Blackjack-AllRightsReserved.txt)) | view, link, embed from this repository with credit | ask before copying them elsewhere, modifying them or using them commercially |

## Waveshare-derived UGV02 firmware

The combined ESP32 firmware under `firmware/ugv02/firmware` derives from Waveshare ugv_base_ros and is distributed under GPL-3.0-or-later. See [the retained licence](firmware/ugv02/LICENSE) and [upstream attribution and modification notice](firmware/ugv02/NOTICE). This exception takes precedence over the general Apache-2.0 row above. Individual original additions and build/test tools retain their own SPDX notices. Downloaded dependencies remain under their respective licences.

## How to credit

> Blackjack Rover by Alessandro Pistella, github.com/alepistella/blackjack

This applies wherever the work is shown: a video, a product page, a wiki, a derived design.

## What is not covered

Third-party CAD models, data sheets and standards are not in this repository: they are cited by name, link and checksum and remain under the terms of their owners. Arduino, VENTUNO, Qualcomm, Dragonwing and Waveshare are trademarks of their respective owners. The licences above do not grant any right on the name "Blackjack" as the name of this project.

The file-by-file statement follows the REUSE Specification 3.3 (`REUSE.toml`).
