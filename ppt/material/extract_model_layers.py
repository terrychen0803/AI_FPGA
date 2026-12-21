#!/usr/bin/env python3
"""Trace the actual checkpoint at 640x640 and export logical/primitive layer specs."""
import hashlib
import json
from pathlib import Path
import torch
from ultralytics import YOLO

here=Path(__file__).resolve().parent
checkpoint=here.parents[1]/'vendor/course_yolo26/best.pt'
out=here/'data'
torch.set_num_threads(4)

def shape(x):
    if isinstance(x,torch.Tensor):
        return list(x.shape)
    if isinstance(x,(tuple,list)):
        return [shape(t) for t in x]
    if isinstance(x,dict):
        return {k:shape(v) for k,v in x.items()}
    return None

def trace(fused):
    model=YOLO(str(checkpoint)).model.eval()
    if fused:
        model.fuse(verbose=False)
    logical=[]
    primitive=[]
    for i,layer in enumerate(model.model):
        row={'id':i,'section':'Backbone' if i<11 else 'Neck' if i<23 else 'Head',
             'module':layer.type.split('.')[-1],'from':layer.f,
             'parameters':sum(p.numel() for p in layer.parameters())}
        logical.append(row)
        layer.register_forward_hook(lambda m,a,b,r=row:r.update(input_shape=shape(a),output_shape=shape(b)))
    for name,module in model.named_modules():
        if not name or list(module.children()):
            continue
        row={'name':name,'module':type(module).__name__,
             'parameters':sum(p.numel() for p in module.parameters(recurse=False)),'invocations':[]}
        primitive.append(row)
        module.register_forward_hook(lambda m,a,b,r=row:r['invocations'].append({'input_shape':shape(a),'output_shape':shape(b)}))
    with torch.inference_mode():
        output=model(torch.zeros(1,3,640,640))
    total=sum(p.numel() for p in model.parameters())
    assert sum(r['parameters'] for r in logical)==total
    return {'parameters':total,'logical_layers':logical,'primitive_layers':primitive,'output_shape':shape(output)}

d={'checkpoint_sha256':hashlib.sha256(checkpoint.read_bytes()).hexdigest(),'input_shape':[1,3,640,640],
   'torch_version':torch.__version__,'unfused_checkpoint':trace(False),'fused_inference':trace(True)}
assert d['unfused_checkpoint']['parameters']==2516350
assert d['fused_inference']['parameters']==2388151
(out/'yolo26_actual_layers.json').write_text(json.dumps(d,indent=2)+'\n')
print('Checkpoint',d['unfused_checkpoint']['parameters'],'fused',d['fused_inference']['parameters'])
