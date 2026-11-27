"""Prepare public camera images and identifier-free radiometric datasets.

Original RJPEG files remain untouched. All JPEG segments other than APP1 FLIR
are copied byte-for-byte, including the complete encoded visible image stream.
Requires numpy, Pillow and flyr for original radiometric decoding/verification.
"""
from pathlib import Path
import hashlib,io,json
import numpy as np
from PIL import Image
import flyr
from flyr.records import extract_flir_app1,parse_flir_records
from flyr.thermal import parse_raw_data
import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--originals',type=Path,required=True,help='Directory containing the 48 original RJPEG captures')
parser.add_argument('--output',type=Path,required=True,help='Separate destination directory for public derivatives')
args=parser.parse_args()
ORIGINALS=args.originals.resolve();PUBLIC=args.output.resolve()
assert ORIGINALS != PUBLIC and ORIGINALS not in PUBLIC.parents, 'Choose a destination outside the original capture directory'
PUBLIC.mkdir(parents=True,exist_ok=True)
DATA=PUBLIC/'radiometric'
DATA.mkdir(exist_ok=True)

def sha(data):return hashlib.sha256(data).hexdigest()
def strip_flir_app1(data):
    assert data[:2]==b'\xff\xd8'
    output=bytearray(data[:2]);pos=2;removed=0
    while pos<len(data):
        assert data[pos]==255,(pos,data[pos:pos+4])
        start=pos
        while data[pos]==255:pos+=1
        marker=data[pos];pos+=1
        if marker in [0xda,0xd9]:
            # Preserve the entire encoded visible image stream without parsing
            # or re-encoding its entropy-coded data.
            output.extend(data[start:]);break
        if marker in [0x01,*range(0xd0,0xd9)]:
            output.extend(data[start:pos]);continue
        length=int.from_bytes(data[pos:pos+2],'big')
        assert length>=2
        end=pos+length
        assert end<=len(data)
        payload=data[pos+2:end]
        if marker==0xe1 and payload.startswith(b'FLIR\x00'):removed+=1
        else:output.extend(data[start:end])
        pos=end
    assert removed>0
    return bytes(output),removed

rows=[];physical={};private=[]
files=sorted(ORIGINALS.glob('FLIR*.jpg'));assert len(files)==48
for src in files:
    original=src.read_bytes();old_public=(PUBLIC/src.name).read_bytes() if (PUBLIC/src.name).exists() else None
    stripped,removed=strip_flir_app1(original)
    assert old_public in [None,original,stripped],'Public source differs unexpectedly; stop and review'
    stream=extract_flir_app1(io.BytesIO(original));records=parse_flir_records(stream)
    width,height,counts=parse_raw_data(stream,records[1])
    assert np.min(counts)>=0 and np.max(counts)<=65535
    counts=np.asarray(counts,dtype='<u2')
    thermogram=flyr.unpack(io.BytesIO(original))
    temperature=np.asarray(thermogram.celsius,dtype='<f8')
    # The archive contains only the numerical arrays; no original FFF bytes,
    # camera metadata, capture clock, unique image ID or serial is copied.
    archive=DATA/(src.stem+'.npz')
    np.savez_compressed(archive,raw_counts_u16=counts,temperature_c_f64=temperature)
    with np.load(archive,allow_pickle=False) as check:
        assert np.array_equal(check['raw_counts_u16'],counts)
        assert check['temperature_c_f64'].tobytes()==temperature.tobytes()
        reconstructed=flyr.FlyrThermogram(check['raw_counts_u16'],thermogram.metadata).celsius
        assert reconstructed.tobytes()==temperature.tobytes(),'Exact recalculation changed'
    rgb_before=np.asarray(Image.open(io.BytesIO(original)).convert('RGB'))
    rgb_after=np.asarray(Image.open(io.BytesIO(stripped)).convert('RGB'))
    assert rgb_before.tobytes()==rgb_after.tobytes(),'Visible pixels changed'
    # The filter copies every retained segment and the whole scan stream.
    try:
        extract_flir_app1(io.BytesIO(stripped))
    except ValueError:
        pass
    else:
        raise AssertionError('FLIR radiometric APP1 remains')
    (PUBLIC/src.name).write_bytes(stripped)
    physical[src.stem]=thermogram.metadata
    row=dict(file=src.name,original_radiometric_jpeg_sha256=sha(original),public_camera_image_sha256=sha(stripped),public_camera_image_bytes=len(stripped),radiometric_archive='radiometric/'+archive.name,radiometric_archive_sha256=sha(archive.read_bytes()),raw_counts_sha256=sha(counts.tobytes()),temperature_array_sha256=sha(temperature.tobytes()),visible_rgb_sha256=sha(rgb_before.tobytes()),width=width,height=height)
    rows.append(row)
    private.append(dict(file=src.name,removed_flir_APP1_segments=removed,original_bytes=len(original),derived_bytes=len(stripped),visible_pixels_byte_exact=True,decoded_raw_counts_equal=True,stored_temperature_array_byte_exact=True,recalculated_from_raw_and_parameters_byte_exact=True))
(DATA/'calibration.json').write_text(json.dumps(physical,indent=2)+'\n')
manifest=dict(version=1,method='Public camera images preserve every non-FLIR JPEG segment and the encoded visible image stream; FLIR APP1 blocks carrying instrument identifiers are omitted. Original radiometric JPEGs remain unchanged in the private archive. Identifier-free archives retain decoded raw counts and the exact original calculated temperature array. Calibration contains only physical coefficients and camera measurement settings.',calibration='radiometric/calibration.json',calibration_sha256=sha((DATA/'calibration.json').read_bytes()),temperature_method='The same original calibration and environmental settings used by flyr5.1.0. The public independent NumPy verifier checks an algebraically equivalent atmospheric/window/Planck calculation against the retained array.',files=rows)
(PUBLIC/'thermal-derivatives.json').write_text(json.dumps(manifest,indent=2)+'\n')
(PUBLIC/'radiometric-export-report.json').write_text(json.dumps(dict(images=private,originals_modified=False,zip_modified=False,status='48 camera images and numerical archives verified; visible JPEG stream and decoded pixels unchanged; exact original celsius arrays and physical parameters retained.'),indent=2)+'\n')
print('Prepared 48 camera images and 48 identifier-free arrays. Exact visible pixels, counts and stored/recalculated temperatures verified. No originals or ZIP changed.')
