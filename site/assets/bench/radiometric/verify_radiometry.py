"""Verify public radiometric arrays and independently recalculate Celsius.

Requires NumPy only. Run this script in its radiometric/ directory.
The physical coefficients and measurement settings are retained from the original
camera processing. The empirical atmospheric correction uses that pipeline's
water-vapour polynomial. Original JPEG metadata and identifiers are not required.
"""
from pathlib import Path
from math import exp,sqrt,fsum
import hashlib,json
import numpy as np

ROOT=Path(__file__).resolve().parent
manifest=json.loads((ROOT.parent/'thermal-derivatives.json').read_text())
calibration=json.loads((ROOT/'calibration.json').read_text())

def celsius_from_counts(counts,p):
    e=p['emissivity'];w=p['ir_window_transmission']
    air=p['atmospheric_temperature'];distance=p['object_distance']
    v=p['relative_humidity']*exp(1.5587+.06939*(air-273.15)-.00027816*(air-273.17)**2+.00000068455*(air-273.15)**3)
    a1=p['atmospheric_trans_alpha1'];a2=p['atmospheric_trans_alpha2'];b1=p['atmospheric_trans_beta1'];b2=p['atmospheric_trans_beta2'];x=p['atmospheric_trans_x']
    tau=x*exp(-sqrt(distance/2)*(a1+b1*sqrt(v)))+(1-x)*exp(-sqrt(distance/2)*(a2+b2*sqrt(v)))
    def radiance(k):return p['planck_r1']/(p['planck_r2']*(exp(p['planck_b']/k)-p['planck_f']))-p['planck_o']
    environmental=fsum([radiance(p['reflected_apparent_temperature'])*(1-e)/e,
                        radiance(air)*(1-tau)/e/tau,
                        radiance(p['ir_window_temperature'])*(1-w)/(e*tau*w),
                        radiance(air)*(1-tau)/(e*tau*w)/tau])
    object_signal=counts.astype(np.float64)/(e*tau*w*tau)-environmental
    argument=p['planck_r1']/((object_signal+p['planck_o'])*p['planck_r2'])+p['planck_f']
    return p['planck_b']/np.log(argument)-273.15

def sha(data):return hashlib.sha256(data).hexdigest()
assert sha((ROOT/'calibration.json').read_bytes())==manifest['calibration_sha256']
assert len(manifest['files'])==48
maximum=0.
for rec in manifest['files']:
    path=ROOT.parent/rec['radiometric_archive']
    assert sha(path.read_bytes())==rec['radiometric_archive_sha256']
    image=ROOT.parent/rec['file']
    if not image.is_file():image=ROOT.parent/'thermal'/rec['file']
    assert sha(image.read_bytes())==rec['public_camera_image_sha256']
    with np.load(path,allow_pickle=False) as z:
        raw=z['raw_counts_u16'];reference=z['temperature_c_f64']
        assert sha(raw.tobytes())==rec['raw_counts_sha256']
        assert sha(reference.tobytes())==rec['temperature_array_sha256']
        actual=celsius_from_counts(raw,calibration[Path(rec['file']).stem])
        delta=float(np.max(np.abs(actual-reference)))
        maximum=max(maximum,delta)
        assert delta<1e-9,(rec['file'],delta)
    print(rec['file'],'PASS raw/temperature/image hashes and independent radiometric calculation')
print('48 observations verified; maximum independent recomputation difference:',maximum,'C')
