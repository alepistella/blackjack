BLACKJACK / COMPUTE EFFICIENCY / COMPACT EVIDENCE

All times are relative. Original clocks, device details and large electrical
recordings remain in the local measurement archive. Source SHA-256 hashes are
in efficiency-summary.json.

throughput-bins.csv: raw Joulescope energy integrals matched to application
reporting intervals. Logged client rate counts emitted text chunks. Counts are
reconstructed from rates rounded to 0.1/s; they are not tokenizer-exact IDs.
runtime-throughput.csv: native service generation-rate rolling averages, using
the streaming counter rather than word-estimated Turn COMPLETED usage.
npu-activity.csv: recorded App Lab max(Q6,HVX,HMX), with initial subscription
snapshots excluded. These are separate trials from the electrical recordings.
efficiency-summary.json: units, assumptions, source hashes and all eight
power/output interval selections. No cross-run power/rate division is used.
delivered-energy.svg: measured-system energy per reconstructed output unit.
reproduce.py: standard-library recalculation of every published profile.

Run python reproduce.py from this folder. The compact package reproduces the
published arithmetic. Repeating raw integration requires the original JLS
recordings, identified by hash. No large files are committed to Git.

Raw sample excerpts:
example-output-window.jls is the complete interval in the worked example.
original-interruption.jls and workaround-maintenance.jls retain the relevant
electrical context. Each includes original float32 I/V/P samples at10kHz.
The JLS clock is deliberately rebased to a neutral2000-01-01 epoch; it is NOT
the acquisition date. Real clocks and device serials stay in the private archive.
jls-excerpts.json gives source recording hashes and original sample-index ranges.
verify_jls.py checks file and sample hashes and recomputes energy from these JLS
files. Install numpy and pyjls, then run python verify_jls.py. The optional
--original ID=PATH mode additionally checks the arrays against the full original.
method-example.svg illustrates the worked interval; the web article explains
the native streaming counter, word-estimated turn usage and client output rate.
