"""No PYNQ imports: run golden DPU under isolated legacy-XRT user libraries."""
import sys,json,time
from pathlib import Path
sys.path.append('/usr/lib/python3/site-packages')
import numpy as np
import xir,vart
root=Path(__file__).resolve().parents[1]
g=xir.Graph.deserialize(str(root/'hardware/dpu_reference/hardware_smoke_resnet50.xmodel'))
sg=[s for s in g.get_root_subgraph().toposort_child_subgraph() if s.has_attr('device') and s.get_attr('device').upper()=='DPU']
assert len(sg)==1
print('CREATING_GOLDEN_RUNNER',flush=True)
r=vart.Runner.create_runner(sg[0],'run')
ins=r.get_input_tensors();outs=r.get_output_tensors()
x=[np.zeros(tuple(t.dims),dtype=np.int8) for t in ins];y=[np.zeros(tuple(t.dims),dtype=np.int8) for t in outs]
t=time.perf_counter();job=r.execute_async(x,y);rc=r.wait(job);ms=(time.perf_counter()-t)*1000
if rc!=0:raise RuntimeError(f'DPU wait return {rc}')
report={'purpose':'Hardware/runtime smoke only, not YOLO26','pass':True,'call_ms':ms,'input_shapes':[list(t.dims) for t in ins],
 'output_shapes':[list(t.dims) for t in outs],'model_fingerprint':hex(sg[0].get_attr('dpu_fingerprint')),'nonzero':[int(np.count_nonzero(o)) for o in y]}
(root/'results/dpu_runtime_smoke.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)
