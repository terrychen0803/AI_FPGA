"""Compare actual same-image ARM FP32 and FPGA INT8 deployments; disclose precision/scope."""
import argparse,json
from pathlib import Path
import numpy as np
import cv2

def iou(a,b):
    x1,y1=max(a[0],b[0]),max(a[1],b[1]);x2,y2=min(a[2],b[2]),min(a[3],b[3]);intersection=max(0,x2-x1)*max(0,y2-y1)
    return intersection/max((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-intersection,1e-9)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cpu',required=True);p.add_argument('--dpu',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    root=Path(__file__).resolve().parents[1];cpu=Path(a.cpu);dpu=Path(a.dpu);out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    c=json.loads((cpu/'benchmark.json').read_text());d=json.loads((dpu/'benchmark.json').read_text())
    co=json.loads((cpu/'observations.json').read_text());do=json.loads((dpu/'observations.json').read_text())
    if len(co)!=len(do):raise ValueError('Different sample counts')
    if c['manifest']['checkpoint_sha256']!=d['source_manifest']['checkpoint_sha256']:raise ValueError('Different checkpoints')
    comparisons=[]
    for i,(x,y) in enumerate(zip(co,do)):
        if Path(x['image']).name!=Path(y['image']).name:raise ValueError('Different image ordering')
        matches=[]
        for det in x['detections']:
            options=[v for v in y['detections'] if v['class_name']==det['class_name']]
            best=max(options,key=lambda v:iou(det['bbox_xyxy'],v['bbox_xyxy'])) if options else None
            matches.append({'cpu_confidence':det['confidence'],'best_dpu_confidence':best['confidence'] if best else None,'best_iou':iou(det['bbox_xyxy'],best['bbox_xyxy']) if best else 0})
        comparisons.append({'sequence':i,'image':Path(x['image']).name,'cpu_detections':len(x['detections']),'dpu_detections':len(y['detections']),'cpu_to_dpu_matches':matches})
        if i<6:
            im=cv2.imread(str(root/'images'/Path(x['image']).name))
            if im is None:raise ValueError('Missing input image')
            for tag,record in [('ARM_FP32',x),('DPU_INT8',y)]:
                pic=im.copy()
                for box in record['detections']:
                    x1,y1,x2,y2=map(round,box['bbox_xyxy']);cv2.rectangle(pic,(x1,y1),(x2,y2),(0,220,0),2)
                    cv2.putText(pic,f"{tag} {box['confidence']:.3f}",(x1,max(15,y1-3)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,220,0),1)
                cv2.imwrite(str(out/f'{i:02d}_{tag}.jpg'),pic)
    report={'sample_count':len(co),'checkpoint_sha256':c['manifest']['checkpoint_sha256'],
      'precision':'ARM ONNX FP32 versus FPGA DPU INT8; quantization/runtime effects are included',
      'primary_comparison':'Application pipeline time, identical images, batch1, preprocessing+inference+postprocessing',
      'application_speedup':c['metrics']['total_ms']['mean']/d['metrics']['total_ms']['mean'],
      'deployment_inference_call_ratio':c['metrics']['inference_call_ms']['mean']/d['metrics']['inference_call_ms']['mean'],
      'call_scope_caveat':'CPU ONNX call includes end2end head operators; DPU call includes input quantization/packing and output dequantization, raw head decode is in postprocessing. This is not a pure hardware kernel speedup.',
      'cpu_metrics':c['metrics'],'dpu_metrics':d['metrics'],'per_image_output_comparison':comparisons,
      'cpu_usage':{'cpu_single_core_100':c.get('process_cpu_percent_single_core_100'),'dpu_single_core_100':d.get('process_cpu_percent_single_core_100')},
      'scope':'Sequential backend benchmark; concurrent DPU/RF operation is verified separately. Bbox matching is qualitative agreement, not mAP.'}
    (out/'comparison.json').write_text(json.dumps(report,indent=2)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(8,4));names=['ARM FP32','DPU INT8'];values=[c['metrics']['total_ms']['mean'],d['metrics']['total_ms']['mean']]
    bars=ax.bar(names,values,color=['#4477aa','#ee9944']);ax.bar_label(bars,fmt='%.2f ms');ax.set_ylabel('Mean application pipeline time (ms)');ax.set_title(f"YOLO26, batch1: {report['application_speedup']:.2f}x deployment speedup");ax.set_ylim(0,max(values)*1.15);fig.tight_layout();fig.savefig(out/'latency_comparison.png',dpi=180)
    print(json.dumps({'application_speedup':report['application_speedup'],'sample_count':len(co)},indent=2))
if __name__=='__main__':main()
