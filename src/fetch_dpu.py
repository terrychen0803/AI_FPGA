import json,hashlib,urllib.request,concurrent.futures
from pathlib import Path
root=Path(__file__).resolve().parents[1];out=root/'hardware/dpu_reference';out.mkdir(exist_ok=True)
repo=root/'vendor/DPU-PYNQ/pynq_dpu'
def fetch(ext):
    spec=json.loads((repo/f'dpu.{ext}.link').read_text())['RFSoC4x2'];target=out/f'dpu.{ext}'
    req=urllib.request.Request(spec['url'],headers={'User-Agent':'Mozilla/5.0'})
    with urllib.request.urlopen(req,timeout=60) as response,target.open('wb') as f:
        while True:
            chunk=response.read(1024*1024)
            if not chunk:break
            f.write(chunk)
    actual=hashlib.md5(target.read_bytes()).hexdigest()
    if actual!=spec['md5sum']:raise RuntimeError(f'{ext}: vendor file checksum mismatch')
    return {'file':target.name,'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'source':'Xilinx DPU-PYNQ official RFSoC4x2 2.5 reference','vendor_checksum_verified':True}
with concurrent.futures.ThreadPoolExecutor(3) as pool:
    records=list(pool.map(fetch,['bit','hwh','xclbin']))
(out/'manifest.json').write_text(json.dumps(records,indent=2)+'\n');print(json.dumps(records,indent=2))
