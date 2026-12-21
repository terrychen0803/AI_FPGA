"""Verify real model -> serialized bytes -> RF-decoded fields and quantization limits."""
import argparse,json
from pathlib import Path
import cv2
from payload import encode,decode

def verify(observations,received,images,out):
    observations=json.loads(Path(observations).read_text());received=json.loads(Path(received).read_text())
    by_payload={r['payload_hex']:decode(bytes.fromhex(r['payload_hex'])) for r in received}
    results=[];sizes={}
    for observation in observations:
        name=Path(observation['image']).name
        if name not in sizes:
            image=cv2.imread(str(Path(images)/name))
            if image is None:raise ValueError('Missing source image '+name)
            height,width=image.shape[:2];sizes[name]=(width,height)
        width,height=sizes[name];selected=observation['selected']
        payload=encode(selected,observation['sequence'],width,height)
        reconstructed=decode(payload);actual=by_payload.get(payload.hex())
        item={'sequence':observation['sequence'],'serialized_bytes_match':payload.hex()==observation['payload_hex'],
          'rf_fields_match':actual==reconstructed,'class_name_match':actual is not None and actual['class_name']==(selected['class_name'] if selected else None)}
        if selected:
            cerror=abs(reconstructed['confidence']-selected['confidence'])
            normalized=[v/d for v,d in zip(selected['bbox_xyxy'],[width,height,width,height])]
            berror=max(abs(a-b) for a,b in zip(normalized,reconstructed['bbox_normalized']))
            item.update(confidence_absolute_error=cerror,bbox_normalized_max_absolute_error=berror,
              quantization_within_bound=cerror<=.5/255+1e-12 and berror<=.5/65535+1e-12)
        else:item['quantization_within_bound']=True
        item['passed']=all(item[k] for k in ['serialized_bytes_match','rf_fields_match','class_name_match','quantization_within_bound'])
        results.append(item)
    report={'passed':bool(results) and all(r['passed'] for r in results),'records':len(results),
      'confidence_error_bound':.5/255,'bbox_normalized_error_bound':.5/65535,
      'max_confidence_error':max((r.get('confidence_absolute_error',0) for r in results),default=0),
      'max_bbox_normalized_error':max((r.get('bbox_normalized_max_absolute_error',0) for r in results),default=0),
      'scope':'Serialization quantization and received field consistency; does not measure model accuracy',
      'details':results}
    Path(out).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='details'},indent=2))
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('observations');p.add_argument('received');p.add_argument('--images',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    if not verify(a.observations,a.received,a.images,a.out)['passed']:raise SystemExit(1)
