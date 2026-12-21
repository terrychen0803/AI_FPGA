#!/usr/bin/env python3
"""YOLO26 compiled raw-head VART inference; preserves evidence and reports real backend."""
import os,sys,time,json,argparse,hashlib,resource
from pathlib import Path
from functools import lru_cache
os.environ.setdefault('BOARD','RFSoC4x2');os.environ.setdefault('XILINX_XRT','/usr')
sys.path.append('/usr/lib/python3/site-packages')
import numpy as np
import cv2
import xir,vart
from infer_onnx import preprocess,postprocess,summary
from yolo_raw_decode import raw_heads_to_predictions
from payload import encode,decode,NAME_TO_ID

@lru_cache(maxsize=1)
def load_runner(model):
    graph=xir.Graph.deserialize(model)
    subgraphs=[s for s in graph.get_root_subgraph().toposort_child_subgraph() if s.has_attr('device') and s.get_attr('device').upper()=='DPU']
    if len(subgraphs)!=1:raise ValueError(f'Expected one complete DPU raw-head subgraph, got {len(subgraphs)}; handle partitioning explicitly')
    runner=vart.Runner.create_runner(subgraphs[0],'run')
    ins=runner.get_input_tensors();outs=runner.get_output_tensors()
    if len(ins)!=1 or list(ins[0].dims)!=[1,640,640,3]:raise ValueError('Input layout must match compiled NHWC 640 checkpoint')
    scale_in=2.**ins[0].get_attr('fix_point')
    output_buffers=[np.empty(tuple(t.dims),dtype=np.int8) for t in outs]
    specs=[]
    for t in outs:
        d=list(t.dims)
        if len(d)!=4 or d[0]!=1 or d[-1] not in (1,4):raise ValueError(f'Unsupported output tensor {t.name}: {d}')
        specs.append(dict(name=t.name,shape=d,scale=2.**(-t.get_attr('fix_point'))))
    return graph,runner,ins,scale_in,output_buffers,specs,len(subgraphs)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',required=True);p.add_argument('--manifest',required=True)
    p.add_argument('--images',nargs='+',required=True);p.add_argument('--out',required=True);p.add_argument('--warmup',type=int,default=3);p.add_argument('--repeats',type=int,default=100);p.add_argument('--conf',type=float,default=.25)
    p.add_argument('--keep-alive-ready',type=Path,help='After saving measured observations, keep this same Runner active for coexist verification and atomically publish readiness here')
    p.add_argument('--keep-alive-stop',type=Path,help='New stop-file path controlled by the coexist orchestrator')
    p.add_argument('--keep-alive-timeout',type=float,default=600,help='Maximum background workload duration in seconds')
    a=p.parse_args(argv)
    if bool(a.keep_alive_ready)!=bool(a.keep_alive_stop):p.error('Both keep-alive paths are required together')
    if a.repeats<1 or a.warmup<0 or not 0<a.keep_alive_timeout<=3600:p.error('Invalid iteration count or keep-alive timeout')
    if a.keep_alive_ready and (a.keep_alive_ready.resolve()==a.keep_alive_stop.resolve() or a.keep_alive_ready.exists() or a.keep_alive_stop.exists()):p.error('Keep-alive control paths must be distinct and new')
    out=Path(a.out);out.mkdir(exist_ok=False,parents=True)
    manifest=json.loads(Path(a.manifest).read_text());names=manifest['names']
    graph,runner,ins,scale_in,output_buffers,specs,subgraph_count = load_runner(a.model)
    execution_interval={}
    def infer(x):
        q=np.ascontiguousarray(np.clip(np.rint(x.transpose(0,2,3,1)*scale_in),-128,127).astype(np.int8))
        if not q.flags.c_contiguous:raise RuntimeError('DPU input must be contiguous NHWC')
        if a.keep_alive_ready:execution_interval['begin']=time.monotonic_ns()
        job=runner.execute_async([q],output_buffers);rc=runner.wait(job)
        if a.keep_alive_ready:execution_interval['end']=time.monotonic_ns()
        if rc!=0:raise RuntimeError(f'VART wait={rc}')
        grouped={}
        for buf,spec in zip(output_buffers,specs):
            f=buf.astype(np.float32)*spec['scale'];h,w,c=spec['shape'][1:]
            grouped.setdefault((h,w),{})[c]=f.transpose(0,3,1,2)
        if len(grouped)!=3 or any(set(v)!={1,4} for v in grouped.values()):raise ValueError('Expected three one-class box/class scale pairs')
        return [(v[4],v[1]) for _,v in sorted(grouped.items(),reverse=True)]
    images=[]
    for n in a.images:
        im=cv2.imread(n)
        if im is None:raise ValueError(n)
        images.append((n,im))
    x,_=preprocess(images[0][1],(640,640))
    for _ in range(a.warmup):infer(x)
    timings=[];records=[];begin=time.perf_counter();cpu_begin=time.process_time()
    for i in range(a.repeats):
        name,im=images[i%len(images)];t0=time.perf_counter_ns();x,info=preprocess(im,(640,640));t1=time.perf_counter_ns()
        heads=infer(x);t2=time.perf_counter_ns()
        pred=raw_heads_to_predictions(heads);det=postprocess([pred],info,im.shape,names,a.conf);t3=time.perf_counter_ns()
        selected=next((d for d in det if d['class_name'] in NAME_TO_ID),None)
        data=encode(selected,i%65536,im.shape[1],im.shape[0])
        records.append(dict(sequence=i,image=name,image_size=[im.shape[1],im.shape[0]],detections=det,selected=selected,payload_hex=data.hex(),payload_decoded=decode(data)))
        timings.append(dict(preprocess_ms=(t1-t0)/1e6,inference_call_ms=(t2-t1)/1e6,postprocess_ms=(t3-t2)/1e6,total_ms=(t3-t0)/1e6))
        print(json.dumps({'iteration':i,'detections':len(det),'inference_ms':timings[-1]['inference_call_ms']}),flush=True)
    wall=time.perf_counter()-begin;cpu=time.process_time()-cpu_begin
    report=dict(process_cpu_percent_single_core_100=100*cpu/wall,loop_wall_fps=a.repeats/wall,maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
      input_buffer_layout='C-contiguous NHWC int8',backend='Actual FPGA DPU via VART',model_sha256=hashlib.sha256(Path(a.model).read_bytes()).hexdigest(),source_manifest=manifest,
      subgraph_count=subgraph_count,outputs=specs,input_fix_point=ins[0].get_attr('fix_point'),warmup=a.warmup,repeats=a.repeats,
      scope='DPU call includes input quantization/packing, execute/wait and output dequantization; postprocess includes head decode; CPU fallback not silently supported',
      metrics={k:summary([t[k] for t in timings]) for k in timings[0]})
    (out/'benchmark.json').write_text(json.dumps(report,indent=2)+'\n');(out/'observations.json').write_text(json.dumps(records,indent=2)+'\n');(out/'timings.json').write_text(json.dumps(timings,indent=2)+'\n')
    (out/'payload.bin').write_bytes(bytes.fromhex(records[0]['payload_hex']))
    if a.keep_alive_ready:
        # Keep the exact Runner and buffers alive: creating another Runner during
        # RF transmission could initialize firmware again. This optional workload
        # has separate timings and never changes the measured benchmark above.
        ready={'pid':os.getpid(),'model_sha256':report['model_sha256'],
          'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
          'observations':str((out/'observations.json').resolve()),'runner_retained':True,
          'scope':'Background full inference workload; RF overlap requires independent monotonic-time evidence'}
        ready['monotonic_ns']=time.monotonic_ns()
        a.keep_alive_ready.parent.mkdir(parents=True,exist_ok=True)
        temporary=a.keep_alive_ready.with_name(a.keep_alive_ready.name+f'.{os.getpid()}.tmp')
        temporary.write_text(json.dumps(ready,indent=2)+'\n');temporary.replace(a.keep_alive_ready)
        start=time.monotonic();completed=0;reason='timeout';failure=None
        try:
            with (out/'coexist_workload.jsonl').open('x') as log:
                while time.monotonic()-start<a.keep_alive_timeout:
                    if a.keep_alive_stop.exists():reason='requested_stop';break
                    name,im=images[completed%len(images)]
                    began=time.monotonic_ns()
                    x,info=preprocess(im,(640,640));heads=infer(x)
                    det=postprocess([raw_heads_to_predictions(heads)],info,im.shape,names,a.conf)
                    selected=next((d for d in det if d['class_name'] in NAME_TO_ID),None)
                    data=encode(selected,completed%65536,im.shape[1],im.shape[0])
                    log.write(json.dumps({'iteration':completed,'begin_monotonic_ns':began,
                      'end_monotonic_ns':time.monotonic_ns(),'image':name,
                      'pid':os.getpid(),'boot_id':ready['boot_id'],
                      'execute_begin_monotonic_ns':execution_interval['begin'],
                      'execute_end_monotonic_ns':execution_interval['end'],
                      'detections':len(det),'payload_hex':data.hex()})+'\n');log.flush()
                    completed+=1
        except BaseException as e:
            reason='error';failure=type(e).__name__+': '+str(e);raise
        finally:
            (out/'coexist_workload_summary.json').write_text(json.dumps({
              'iterations':completed,'stop_reason':reason,'failure':failure,
              'begin_monotonic_ns':ready['monotonic_ns'],'end_monotonic_ns':time.monotonic_ns(),
              'runner_retained':True,'rf_overlap_verified':False,
              'scope':'Separate from benchmark; match timestamps against actual RF activity before claiming concurrent execution'},indent=2)+'\n')
def serve(model):
    load_runner(model)
    print('DPU_READY', flush=True)
    for line in sys.stdin:
        args, completion = json.loads(line)
        try:
            main(args)
        except Exception as exc:
            status = {'error': str(exc)}
        else:
            status = {'complete': True}
        path = Path(completion)
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(status))
        temporary.replace(path)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--serve':
        serve(sys.argv[2])
    else:
        main()

