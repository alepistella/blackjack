# blackjack_bringup

Launch file and parameters of the whole system.

    ros2 launch blackjack_bringup blackjack.launch.py

| Argument | Meaning |
|---|---|
| `namespace` | namespace of the robot; every name of the system is relative to it |
| `sim` | run against the simulated base |
| `gateway` | start the gateway for the page (rosbridge) |
| `fusion` | start the fusion of the odometry (wheel odometry and yaw rate) |

`config/blackjack.yaml` holds only what differs from the defaults of the nodes; parameters are written under `/**` so that they hold in any namespace. On the rover the system is started by the container (`ros2_ws/docker/compose.yaml`). Licence: Apache-2.0.

## Quality declaration

This package claims Quality Level 4 of REP 2004 at version 0.9.0, and states requirement by requirement what separates it from the higher levels: [QUALITY_DECLARATION.md](QUALITY_DECLARATION.md).
