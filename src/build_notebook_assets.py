"""Collect measured results into the asset folder used by the Jupyter dashboard."""
import json
import shutil
import sys
from pathlib import Path

from PIL import Image


def size(path):
    with Image.open(path) as image:
        return list(image.size)


ROOT = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
old = ROOT / 'results/final_demo/jupyter/assets'
for f in old.iterdir():
    shutil.copy(f, out / f.name)

bench = {}
for key, name in (('arm', 'arm'), ('dpu', 'dpu'), ('gpu', 'host_gpu')):
    base = ROOT / f'results/final_{name}_100'
    d = json.loads((base / 'benchmark.json').read_text())
    obs = json.loads((base / 'observations.json').read_text())
    images = {}
    for o in obs:                                   # one entry per image, first pass
        images.setdefault(Path(o['image']).name, {'image_size': size(out / Path(o['image']).name), 'detections': o['detections']})
    bench[key] = {'metrics': d['metrics'], 'fps': d['loop_wall_fps'],
                  'total_ms': [t['total_ms'] for t in json.loads((base / 'timings.json').read_text())],
                  'images': images}
# Routed reports of the image now on the board (hardware/batch_work/native_225).
bench['build'] = {'dpu_mhz': 225, 'dsp_mhz': 450, 'wns': 0.039, 'whs': 0.009,
                  'resources': [['CLB LUT', 85850, 425280], ['CLB Registers', 149994, 850560],
                                ['Block RAM', 275.5, 1080], ['DSP', 731, 4272], ['URAM', 0, 80]]}
(out / 'benchmarks.json').write_text(json.dumps(bench))
