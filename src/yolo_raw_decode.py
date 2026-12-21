"""YOLO26 reg_max=1 one-to-one raw head decode; common ARM/DPU logic."""
import numpy as np

def raw_heads_to_predictions(pairs, input_hw=(640,640), max_det=300):
    boxes=[];scores=[];height,width=input_hw
    for box,cls in pairs:
        # Canonical input is NCHW float32, already dequantized.
        if box.ndim!=4 or box.shape[0]!=1 or box.shape[1]!=4 or cls.ndim!=4:
            raise ValueError('Expected batch=1, reg_max=1 raw heads')
        if cls.shape[0]!=1 or cls.shape[2:]!=box.shape[2:]:raise ValueError('Box/class spatial mismatch')
        h,w=box.shape[2:]
        sy,sx=height/h,width/w
        if sy!=sx:raise ValueError('Nonuniform grid stride')
        yy,xx=np.meshgrid(np.arange(h,dtype=np.float32)+.5,np.arange(w,dtype=np.float32)+.5,indexing='ij')
        anchors=np.stack([xx.ravel(),yy.ravel()])
        distances=box[0].reshape(4,-1)
        xy1=anchors-distances[:2];xy2=anchors+distances[2:]
        boxes.append(np.concatenate([xy1,xy2],axis=0).T*sx)
        logits=cls[0].reshape(cls.shape[1],-1).T
        scores.append(1/(1+np.exp(-np.clip(logits,-80,80))))
    boxes=np.concatenate(boxes);scores=np.concatenate(scores)
    # Matches YOLO26 end2end: select candidates by max score, then top class scores.
    k=min(max_det,len(boxes));indices=np.argsort(-scores.max(axis=1),kind='stable')[:k]
    boxes=boxes[indices];scores=scores[indices]
    k=min(max_det,scores.size);flat=np.argsort(-scores.ravel(),kind='stable')[:k]
    box_indices,classes=np.divmod(flat,scores.shape[1])
    return np.concatenate([boxes[box_indices],scores.ravel()[flat,None],classes[:,None].astype(np.float32)],axis=1)[None]
