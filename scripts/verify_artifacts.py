#!/usr/bin/env python3
import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
runtime=root/'deployment/coexist_vitis2024_2_csa_lpd_irqfix'
for name,expected in json.loads((runtime/'manifest.json').read_text()).items():
    assert sha(runtime/'overlay'/name)==expected,name
m=json.loads((root/'models/course_model_manifest.json').read_text())
assert sha(root/'models'/m['onnx_file'])==m['onnx_sha256']
assert sha(root/'vendor/course_yolo26/best.pt')==m['checkpoint_sha256']
d=json.loads((root/'models/dpu_deployment_manifest.json').read_text())
assert sha(root/'models/course_compiled/yolo26_person.xmodel')==d['compiled_model_sha256']
parts=root/'hardware/ross_recovery/platform_parts'
h=hashlib.sha256()
for p in sorted(parts.glob('*.part[0-9][0-9]')):
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''): h.update(block)
assert h.hexdigest()==(parts/'SHA256SUM').read_text().split()[0]
print('Verified: final BIT/HWH/XCLBIN, original checkpoint, ONNX, XModel, and extensible XSA parts.')
