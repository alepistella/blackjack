"""Verify compact JLS data and recompute energy. Requires numpy and pyjls.
Run: python verify_jls.py
Optional: --original ID=PATH checks selected arrays against a retained original.
IDs are original-electrical and workaround-electrical. No original is modified.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from pyjls import Reader
parser=argparse.ArgumentParser();parser.add_argument('--original',action='append',default=[]);args=parser.parse_args()
originals=dict(value.split('=',1) for value in args.original)
root=Path(__file__).resolve().parent
manifest=json.loads((root/'jls-excerpts.json').read_text())
for rec in manifest['excerpts']:
 path=root/rec['file'];assert hashlib.sha256(path.read_bytes()).hexdigest()==rec['sha256']
 with Reader(str(path)) as reader:
  signals={s.name:s for s in reader.signals.values() if s.sample_rate}
  for entry in rec['signals']:
   sig=signals[entry['name']];assert sig.length==entry['samples'];assert sig.sample_rate==entry['sample_rate_Hz']
   values=reader.fsr(sig.signal_id,0,sig.length)
   assert hashlib.sha256(values.tobytes()).hexdigest()==entry['float32_sha256']
   if entry['name']=='power':
    energy=float(np.sum(values[np.isfinite(values)],dtype=np.float64))/sig.sample_rate
    assert abs(energy-rec['energy_J'])<1e-9
   if rec['original_recording_id'] in originals:
    source=Path(originals[rec['original_recording_id']])
    with source.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==rec['original_sha256']
    with Reader(str(source)) as original:
     orig=next(s for s in original.signals.values() if s.name==entry['name'] and s.sample_rate)
     raw=original.fsr(orig.signal_id,entry['original_first_sample'],entry['samples'])
     assert raw.tobytes()==values.tobytes()
 print(rec['file'],f"{rec['energy_J']:.9f} J",'PASS: file and float32 hashes, channel lengths, sample rates and energy')
print('The JLS UTC epoch is deliberately neutral; use the manifest relative times.')
