# blackjack_description

Model of the Blackjack Rover: links, joints and frames.

| Frame | Meaning |
|---|---|
| `base_footprint` | projection of the centre of the base on the ground |
| `base_link` | body of the rover |
| `imu_link` | inertial unit of the base |
| `left_track_link`, `right_track_link` | the tracks, moved by `joint_states` |

The tree follows REP 105; `odom` to `base_footprint` is published by the fusion node of `blackjack_bringup`. Dimensions: BJ-ICD-001, chapter 3.4. Licence: Apache-2.0.

## Quality declaration

This package claims Quality Level 4 of REP 2004 at version 0.9.0, and states requirement by requirement what separates it from the higher levels: [QUALITY_DECLARATION.md](QUALITY_DECLARATION.md).
