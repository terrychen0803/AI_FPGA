"""Verify common raw-head decoder against original checkpoint's end2end output."""
from pathlib import Path
import sys,json
import numpy as np
import torch,torch.nn as nn
import cv2
from ultralytics import YOLO
from ultralytics.nn.modules import Detect
from yolo_raw_decode import raw_heads_to_predictions
from infer_onnx import preprocess
root=Path(__file__).resolve().parents[1]
source=(root/'vendor/course_yolo26/quantize_yolo26n.py').read_text()
block=source[source.index('class YoloRawHeadWrapper'):source.index('def parse_args')]
from typing import Tuple,List,Optional
exec(block)
y=YOLO(str(root/'vendor/course_yolo26/best.pt'));y.model.fuse(verbose=False)
wrapper=YoloRawHeadWrapper(y.model).eval();torch.set_num_threads(4)
image=cv2.imread(str(root/'images/bus.jpg'));x,_=preprocess(image,(640,640));x=torch.from_numpy(x)
with torch.no_grad():
    raw=wrapper(x)
    original=y.model(x)
    if isinstance(original,tuple):original=original[0]
    if isinstance(original,dict):raise ValueError('Unexpected original model output')
    original=original.numpy()
pred=raw_heads_to_predictions([(raw[i].numpy(),raw[i+1].numpy()) for i in range(0,6,2)])
a=original[0][original[0,:,4]>.25];b=pred[0][pred[0,:,4]>.25]
a=a[np.argsort(-a[:,4])];b=b[np.argsort(-b[:,4])]
if a.shape!=b.shape or not np.allclose(a,b,atol=.001,rtol=1e-5):raise RuntimeError('Raw head decoder disagrees with checkpoint')
report={'decoder_matches_original':True,'detections':len(a),'max_absolute_difference':float(np.max(abs(a-b))),
 'scope':'Same FP32 checkpoint raw heads vs original end2end decode, not quantized accuracy validation'}
(root/'results/raw_decoder_verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
