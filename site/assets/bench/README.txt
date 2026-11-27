BLACKJACK / BENCH EVIDENCE / 2026-11-25

Measured at VENTUNO Q DC IN using Joulescope JS110.
The 1 s CSV retains mean/min/max of the 10 kHz samples, not a 1 Hz measurement.
Camera-annotated JPEGs preserve their displayed pixels, with instrument-identifying
FLIR metadata omitted. The separate radiometric/ archives retain raw counts and
temperature arrays; calibration.json retains the physical acquisition settings.
thermal-derivatives.json maps original source hashes to public image/array hashes.
Run radiometric/verify_radiometry.py with NumPy to recalculate temperatures.
The original radiometric JPEGs remain unchanged in the private archive.
Raw high-rate JLS and videos are preserved privately because of their size.
Their SHA-256 hashes are in source-manifest.json. This package can reproduce
CSV-based plots; replaying the high-rate reduction requires those JLS files.
App timestamps use UTC. Run3 thermal EXIF is converted from local time to UTC and
referenced to JLS start:681.732-836.732s, with no additional manual offset.
The as-run app prints v0.1.0 although clear_memory was added (working copy v0.1.1).

Content and measurements: Alessandro Pistella. See repository licence.

Reduced-data reproduction:
  python -m pip install numpy matplotlib
  python replot_csv.py
This regenerates overview and profile plots from the included CSV files.
The full App Lab application and exact as-run source are in app/.

Service investigation and verification / 26 November 2026:
llm-investigation/ contains selected message text with relative-time labels, neutral
source IDs and original line numbers, paired 1 s electrical reductions from two recordings,
source hashes, process-event matching and verified trial counts. The original
configuration remains distinguishable from the scoped facts-request workaround.
The App Lab electrical run is separate from the two INFO-level extraction trials.
Absolute clocks and original validation filenames remain in the private archive.
Relative-time excerpts are explicitly labelled as transformed displays; source
SHA-256 hashes identify the unchanged private originals.
Full third-party source, native libraries, core dumps and device backups are not
included. The small sampling-argument comparison retains attribution and license.

Cold-start analysis / 26 November 2026:
boot-first-5ms-2msps.csv retains every 0.5 us sample from -200 us to +5 ms.
boot-2msps-v1.json retains every sample through 1 ms, then merges time-ordered
I/V/P extrema for the 50 ms explorer. Integrals are computed before reduction.
boot-2msps-metrics.json contains window integrals, signed charge and event durations.
boot-method-v1.json records derived-file hashes and reference schematic parameters.
The current crest contains 14 identical acquisition-ceiling samples; its physical
peak and the missing crest contribution are not reconstructed.
characterise_boot_2msps.py is the original reduction script. With numpy and pyjls,
place it in scripts/ beside originals/raw/joulescope/ containing the named raw JLS;
create processed/ first, then run the script. Results go to processed/boot-2msps-2026-11-26/.
The application source is not required for this dedicated raw waveform reduction.

Independent-review update26November2026: startup-energy-reference.json defines the
planner allowance as recording0–140s,0.259974475Wh DC-IN, rounded260mWh. Mission
duration is postboot; this differs from the separate microsecond cold-start pulse.

Portable supplementary reductions:
  python crosscheck_bench_v1.py --measurement-root PATH --output OUTPUT
  python derive_service_limits_v2.py --measurement-root PATH --output OUTPUT
PATH contains originals/raw/ and processed/. Large rawJLS files are retained
in the measurement archive; the compactZIP does not contain them.
The sampling-argument excerpt retains its BSD-3-Clause-Clear attribution; the
full license and source notice are included in llm-investigation/.

Compute efficiency / 26 November 2026:
compute-efficiency/ contains matched electrical/output intervals, runtime
streaming-rate metrics, separate accelerator observations and the source hashes.
Use its reproduce.py to recalculate all profile summaries from compact CSV data.
Output-stream counts and word-estimated turn usage are explicitly distinguished.
The high-rate originals stay local, excluded from Git.
