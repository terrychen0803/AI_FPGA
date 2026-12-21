#!/usr/bin/env python3
"""YOLO26 ONNX CPU inference and explicit end-to-end timing on ARM or host."""
import argparse,json,time,hashlib,platform,resource
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort
from payload import encode,decode,NAME_TO_ID

def preprocess(image,size):
    h,w=image.shape[:2]; oh,ow=size
    r=min(oh/h,ow/w); nw,nh=round(w*r),round(h*r)
    resized=cv2.resize(image,(nw,nh),interpolation=cv2.INTER_LINEAR)
    dw,dh=(ow-nw)/2,(oh-nh)/2
    left,right=round(dw-.1),round(dw+.1);top,bottom=round(dh-.1),round(dh+.1)
    padded=cv2.copyMakeBorder(resized,top,bottom,left,right,cv2.BORDER_CONSTANT,value=(114,114,114))
    tensor=np.ascontiguousarray(padded[:,:,::-1].transpose(2,0,1)[None],dtype=np.float32)/255.
    return tensor,(r,left,top)

def postprocess(outputs,info,shape,names,threshold):
    out=outputs[0]
    if out.ndim!=3 or out.shape[0]!=1 or out.shape[-1]!=6:
        raise ValueError(f'Expected YOLO26 end2end [1,N,6], got {out.shape}; do not guess output layout')
    r,left,top=info;h,w=shape[:2];detections=[]
    for row in out[0]:
        x1,y1,x2,y2,score,cls=map(float,row)
        if not np.isfinite(row).all() or score<threshold:continue
        cls=int(cls);name=names.get(str(cls),names.get(cls,str(cls)))
        box=[float(np.clip((x1-left)/r,0,w)),float(np.clip((y1-top)/r,0,h)),float(np.clip((x2-left)/r,0,w)),float(np.clip((y2-top)/r,0,h))]
        if box[0]>=box[2] or box[1]>=box[3]:continue
        detections.append(dict(class_id_model=cls,class_name=name,confidence=score,bbox_xyxy=box))
    return sorted(detections,key=lambda x:x['confidence'],reverse=True)

def summary(x):
    return {'mean':float(np.mean(x)),'p50':float(np.percentile(x,50)),'p95':float(np.percentile(x,95)),'min':float(np.min(x)),'max':float(np.max(x))}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',required=True);p.add_argument('--manifest',required=True)
    p.add_argument('--images',nargs='+',required=True);p.add_argument('--out',required=True)
    p.add_argument('--threads',type=int,default=4);p.add_argument('--warmup',type=int,default=3);p.add_argument('--repeats',type=int,default=20);p.add_argument('--conf',type=float,default=.25)
    p.add_argument('--provider', choices=['cpu', 'cuda'], default='cpu')
    a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    manifest=json.loads(Path(a.manifest).read_text());names=manifest['names']
    if a.repeats<1 or a.threads<1:raise ValueError('positive repeats/threads required')
    opt=ort.SessionOptions();opt.intra_op_num_threads=a.threads;opt.inter_op_num_threads=1
    provider = 'CUDAExecutionProvider' if a.provider == 'cuda' else 'CPUExecutionProvider'
    if provider not in ort.get_available_providers():
        raise RuntimeError(f'{provider} unavailable')
    start=time.perf_counter_ns();session=ort.InferenceSession(a.model,sess_options=opt,providers=[provider])
    if session.get_providers()[0] != provider:
        raise RuntimeError(f'ONNX Runtime did not activate {provider}')
    session.disable_fallback()
    load_ms=(time.perf_counter_ns()-start)/1e6
    inp=session.get_inputs()[0];size=tuple(inp.shape[-2:])
    images=[]
    for n in a.images:
        im=cv2.imread(n)
        if im is None:raise ValueError(f'Cannot read {n}')
        images.append((n,im))
    x,_=preprocess(images[0][1],size)
    for _ in range(a.warmup):session.run(None,{inp.name:x})
    timings=[];records=[];begin=time.perf_counter();cpu_begin=time.process_time()
    for i in range(a.repeats):
        name,im=images[i%len(images)];t0=time.perf_counter_ns()
        x,info=preprocess(im,size);t1=time.perf_counter_ns()
        outputs=session.run(None,{inp.name:x});t2=time.perf_counter_ns()
        detections=postprocess(outputs,info,im.shape,names,a.conf);t3=time.perf_counter_ns()
        timings.append(dict(sequence=i,image=name,preprocess_ms=(t1-t0)/1e6,inference_call_ms=(t2-t1)/1e6,postprocess_ms=(t3-t2)/1e6,total_ms=(t3-t0)/1e6))
        selected=next((d for d in detections if d['class_name'] in NAME_TO_ID),None)
        data=encode(selected,i%65536,im.shape[1],im.shape[0]);decoded=decode(data)
        records.append(dict(sequence=i,image=name,image_size=[im.shape[1],im.shape[0]],detections=detections,selected=selected,payload_hex=data.hex(),payload_decoded=decoded))
        if i<len(images):
            picture=im.copy()
            for d in detections:
                x1,y1,x2,y2=map(round,d['bbox_xyxy']);cv2.rectangle(picture,(x1,y1),(x2,y2),(0,220,0),2)
                cv2.putText(picture,f"{d['class_name']} {d['confidence']:.3f}",(x1,max(y1-5,15)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,220,0),1)
            cv2.imwrite(str(out/f'detection_{i:02d}.jpg'),picture)
        print(json.dumps({'iteration':i,'inference_ms':timings[-1]['inference_call_ms'],'detections':len(detections),'payload':data.hex()}),flush=True)
    wall=time.perf_counter()-begin;cpu=time.process_time()-cpu_begin
    report=dict(backend=f'ONNX Runtime {provider}',providers=session.get_providers(),machine=platform.machine(),hostname=platform.node(),ort_version=ort.__version__,threads=a.threads,
        model_sha256=hashlib.sha256(Path(a.model).read_bytes()).hexdigest(),manifest=manifest,load_ms=load_ms,warmup=a.warmup,repeats=a.repeats,
        timing_scope='preprocessing+submit/wait+postprocessing; image decoding and payload/visualization excluded from per-iteration total',
        metrics={k:summary([t[k] for t in timings]) for k in ['preprocess_ms','inference_call_ms','postprocess_ms','total_ms']},
        inference_pipeline_fps=1000/np.mean([t['total_ms'] for t in timings]),loop_wall_fps=a.repeats/wall,
        process_cpu_percent_single_core_100=100*cpu/wall,maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        detections_not_accuracy_certification=True)
    (out/'benchmark.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'timings.json').write_text(json.dumps(timings,indent=2)+'\n')
    (out/'observations.json').write_text(json.dumps(records,indent=2)+'\n')
    (out/'payload.bin').write_bytes(bytes.fromhex(records[0]['payload_hex']))
    print(json.dumps(report['metrics'],indent=2),flush=True)
if __name__=='__main__':main()
