#!/usr/bin/env python3
import argparse,fcntl,json,shutil
from pathlib import Path
import lab7
p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--frames',type=int,default=100);a=p.parse_args()
out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
with open('/tmp/lab7-sd.lock','w') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);ol=None
 try:
  # Exercise normal initialization, including default payload-blind calibration.
  ol=lab7.init(argparse.Namespace(tx_mhz=500.,rx_mhz=-500.,known_payload=False))
  state=json.loads(lab7.STATE.read_text());(out/'capture.config.json').write_text(json.dumps(state,indent=2))
  for name in ['manifest.json','features.json']:(out/name).write_bytes((lab7.BASE/name).read_bytes())
  cal=max((lab7.BASE/'data').glob('calibration_*'),key=lambda x:x.stat().st_mtime)
  for name in ['calibration.json','timing_sweep.png','calibration_capture.csv']:shutil.copyfile(cal/name,out/name)
  lab7.capture(argparse.Namespace(source='eq',frames=a.frames,samples=1024,interval=.005,output=str(out/'capture.csv')))
  lab7.capture(argparse.Namespace(source='raw',frames=1,samples=1024,interval=0.,output=str(out/'raw_capture.csv')))
 finally:
  lab7.stop()
  if ol is not None:
   status=lab7.rfdc(ol).IPStatus;(out/'final_status.json').write_text(json.dumps(status,indent=2))
   if any(status['DACTileStatus'][i]['PowerUpState'] for i in [0,2]):raise RuntimeError('DAC shutdown not confirmed')
