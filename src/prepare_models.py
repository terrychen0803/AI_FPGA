"""Export exact YOLO26 course checkpoint to ONNX without changing its weights."""
import hashlib,json,sys,zipfile
from pathlib import Path
import torch
from ultralytics import YOLO
ROOT=Path(__file__).resolve().parents[1]
model=ROOT/'vendor/course_yolo26/best.pt'
y=YOLO(str(model),task='detect')
print('NAMES',y.names,'PARAMETERS',sum(p.numel() for p in y.model.parameters()),flush=True)
# Export the checkpoint's own end-to-end inference graph, retaining end-to-end semantics.
onnx_path=Path(y.export(format='onnx',imgsz=640,batch=1,opset=13,simplify=False,device='cpu',dynamic=False))
target=ROOT/'models/yolo26_course_person_640.onnx';target.write_bytes(onnx_path.read_bytes())
manifest={'model_family':'YOLO26','source':'User-supplied course zip/best.pt','ultralytics_version':__import__('ultralytics').__version__,
 'torch_version':torch.__version__,'names':y.names,'input_size':[640,640],
 'checkpoint_sha256':hashlib.sha256(model.read_bytes()).hexdigest(),'onnx_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
 'onnx_file':target.name,'end2end':bool(y.model.model[-1].end2end),'precision':'FP32','device_for_export':'host CPU',
 'checkpoint_yaml':y.model.yaml,'notes':'Course checkpoint is pedestrian-only. Not a COCO vehicle detector. No weight substitution.'}
(ROOT/'models/course_model_manifest.json').write_text(json.dumps(manifest,indent=2,default=str)+'\n')
if (ROOT/'vendor/course_yolo26/val_images.zip').exists():
    with zipfile.ZipFile(ROOT/'vendor/course_yolo26/val_images.zip') as z:
     names=[n for n in z.namelist() if n.lower().endswith(('.jpg','.png','.jpeg'))]
     picks=names[:5]
     for i,n in enumerate(picks):
      (ROOT/'images'/f'course_{i:02d}.jpg').write_bytes(z.read(n))
     (ROOT/'images/source_manifest.json').write_text(json.dumps({'source':'User-supplied course calibration zip','selection':picks,'not_accuracy_validation':'No ground-truth evaluation; calibration/demo images only'},indent=2))
print('EXPORTED',target,flush=True)
