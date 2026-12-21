#!/usr/bin/env python3
"""Recover exact calibration/demo images from the original course validation zip."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('archive',type=Path)
parser.add_argument('--bus-image',type=Path,help='Use an already acquired bus.jpg rather than downloading the recorded source')
args=parser.parse_args()
manifest=json.loads((root/'vendor/course_yolo26/calibration_manifest.json').read_text())
targets={r['sha256']:r['name'] for r in manifest}
cal=root/'vendor/course_yolo26/calibration'
cal.mkdir(exist_ok=True)
images=root/'images'
images.mkdir(exist_ok=True)
traffic=json.loads((images/'traffic_manifest.json').read_text())
matched=set()
with zipfile.ZipFile(args.archive) as archive:
    for record in traffic:
        if 'archive_member' in record:
            data=archive.read(record['archive_member'])
            assert hashlib.sha256(data).hexdigest()==record['sha256'],record['file']
            (images/record['file']).write_bytes(data)
        else:
            if args.bus_image:data=args.bus_image.read_bytes()
            else:
                with urllib.request.urlopen(record['source'],timeout=30) as response:data=response.read()
            assert hashlib.sha256(data).hexdigest()==record['sha256'],record['file']
            (images/record['file']).write_bytes(data)
    for name in archive.namelist():
        if not name.lower().endswith(('.jpg','.jpeg','.png')):continue
        data=archive.read(name)
        digest=hashlib.sha256(data).hexdigest()
        if digest in targets:
            (cal/targets[digest]).write_bytes(data)
            matched.add(digest)
assert matched==set(targets), f'Only {len(matched)}/{len(targets)} calibration files match'
print(f'Restored {len(matched)} calibration images and {len(traffic)} demo images.')
