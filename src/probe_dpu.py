"""Official reference overlay hardware smoke only; does not replace YOLO26 work."""
import sys,os,json,time,fcntl,shutil
from pathlib import Path
os.environ.setdefault('BOARD','RFSoC4x2');os.environ.setdefault('XILINX_XRT','/usr')
sys.path.append('/usr/lib/python3/site-packages')
ROOT=Path(__file__).resolve().parents[1]
from vendor_dpu import DpuOverlay
import numpy as np
sys.path.insert(0,'/home/xilinx/fpga_class/lab7_air_narrow')
import lab7
out=ROOT/'results'/('dpu_hardware_smoke_'+str(time.time_ns()));out.mkdir(exist_ok=False)
lock=open('/tmp/lab7-sd.lock','w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
    lab7.stop()
    d=ROOT/'hardware/dpu_reference'
    config=Path('/etc/vart.conf');firmware=Path('/usr/lib/dpu.xclbin')
    for p in [config,firmware]:
        if p.exists():shutil.copy2(p,out/(p.name+'.before'))
    config.write_text('firmware: /usr/lib/dpu.xclbin\n')
    print('LOADING_OFFICIAL_DPU_REFERENCE',flush=True)
    overlay=DpuOverlay(str(d/'dpu.bit'))
    print('DPU_OVERLAY_LOADED',flush=True)
    overlay.load_model(str(d/'hardware_smoke_resnet50.xmodel'))
    runner=overlay.runner
    ins=runner.get_input_tensors();outs=runner.get_output_tensors()
    print('RUNNER_CREATED',flush=True)
    inputs=[np.zeros(tuple(t.dims),dtype=np.int8) for t in ins]
    outputs=[np.zeros(tuple(t.dims),dtype=np.int8) for t in outs]
    start=time.perf_counter();job=runner.execute_async(inputs,outputs);rc=runner.wait(job);elapsed=(time.perf_counter()-start)*1000
    if rc!=0:raise RuntimeError(f'DPU wait returned {rc}')
    graph=overlay.graph
    sub=[s for s in graph.get_root_subgraph().toposort_child_subgraph() if s.has_attr('device') and s.get_attr('device').upper()=='DPU']
    report={'purpose':'DPU reference hardware smoke, NOT YOLO26 inference','hardware_smoke_passed':True,'elapsed_ms':elapsed,'return_code':rc,
      'input_shapes':[list(t.dims) for t in ins],'output_shapes':[list(t.dims) for t in outs],
      'fingerprints':[str(s.get_attr('dpu_fingerprint')) if s.has_attr('dpu_fingerprint') else None for s in sub],
      'output_nonzero':[int(np.count_nonzero(x)) for x in outputs]}
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)
except Exception as e:
    (out/'error.txt').write_text(repr(e)+'\n');raise
finally:
    print('RESTORING_OFDM_WITH_RF_OFF',flush=True)
    lab7.overlay(download=True)
    lab7.stop()
