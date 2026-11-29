# Test vectors of the rover base

Lines recorded on the real base through the Blackjack Console with `ros2_ws/tools/record_base_vectors.py`. One JSON object per line: `dir` (`RX` from the base, `TX` to the base), `t` (time of the console, UTC), `text` (the line as it crossed the link). They are replayed by the component tests; they are data, never edited by hand.

| Folder | Bench | Base | Record |
|---|---|---|---|
| `2026-11-27/` | rover on a stand, tracks off the ground | Waveshare UGV02, firmware with the frame of `ugv_base_ros` | `evidence/ros2_risk_reduction_2026-11-27.md` |

| File | Scenario |
|---|---|
| `rest_and_queries.jsonl` | at rest; commands 126, 128, 139, 605, 130 sent once each |
| `forward_backward.jsonl` | 0.2 m/s forward 5 s, stop, 0.2 m/s backward 5 s, stop |
| `spin_left_right.jsonl` | 1.0 rad/s left 5 s, stop, right 5 s, stop |
| `arc_and_speed_steps.jsonl` | arc 0.2 m/s with 0.5 rad/s; then 0.1, 0.3, 0.5 m/s, 3 s each |
| `single_command_then_silence.jsonl` | one command of 0.15 m/s, then nothing for 10 s |
| `emergency_stop_and_reset.jsonl` | motion, `{"T":0}`, motion commands, `{"T":999}`, motion commands |
