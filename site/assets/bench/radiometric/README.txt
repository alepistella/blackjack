RADIOMETRIC DATA / 48 OBSERVATIONS

The FLIR0181.jpg through FLIR0228.jpg camera images are visual derivatives.
Only the FLIR APP1 metadata blocks were removed to exclude instrument identifiers.
All other JPEG segments and the complete encoded visible image stream are unchanged.
Decoded RGB pixels are identical to the original captures.

Each NPZ contains two lossless, non-pickled arrays:
  raw_counts_u16: original decoded 16-bit detector counts, shape (120,160).
  temperature_c_f64: the original calculated Celsius array, float64.
calibration.json retains the physical calibration coefficients and measurement
settings needed to recalculate temperature. It contains no camera serial number.
These settings reproduce the original processing, rather than replacing them with
new assumptions. All original RJPEG captures remain unchanged in the private archive.

The parent thermal-derivatives.json maps each original capture hash to its public
image and numerical archive hashes. source-manifest.json retains original identities.

VERIFY THE PUBLIC DATA
  python verify_radiometry.py
Requires NumPy. Checks image/archive/array hashes, then independently recalculates
Celsius from raw counts and calibration. The stored Celsius arrays are byte-exact
copies of the original processing output. The independent calculation agrees to
less than 1e-9 degrees C on every pixel of all 48 observations.

REPRODUCE THE EXPORT FROM ORIGINAL CAPTURES
  python export_radiometry.py --originals /path/to/originals --output /path/to/derived
Requires NumPy, Pillow and flyr 5.1.0. Choose a separate output directory.
The exporter reads original captures without modifying them, removes instrument
metadata from visual copies, writes arrays and calibration, and verifies both
visible pixels and radiometric reconstruction before recording the manifest.

The independent verification implementation uses the radiance, atmospheric/window
correction and inverse Planck calculation with the retained physical coefficients.
The optional exporter calls the installed flyr API; no third-party implementation
is vendored in this evidence package. See https://pypi.org/project/flyr/5.1.0/ .
