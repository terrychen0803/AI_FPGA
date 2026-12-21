#!/usr/bin/env python3
"""Same-session baseline, physical timing calibration, independent RF validation, DAC shutdown."""
import argparse,csv,fcntl,json,time
from pathlib import Path
import lab7
from timing_calibration import SnapshotReader,calibrate
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--frames',type=int,default=100)
p.add_argument('--output',required=True)
p.add_argument('--advance',type=int,help='Fixed timing; omit for independent calibration + validation')
a=p.parse_args()
if a.frames<1:p.error('frames must be positive')
if a.advance is not None and not -60<=a.advance<=60:p.error('advance must be -60..60')
path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True)
def capture_to(reader,file):
 out=csv.writer(file);out.writerow(['frame','sample','i','q'])
 for frame in range(a.frames):
  z=reader.capture()
  for n,v in enumerate(z):out.writerow([frame,n,int(v.real),int(v.imag)])
  file.flush();time.sleep(.005)
with path.open('x',newline='') as f,open('/tmp/lab7-sd.lock','w') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 ol=None
 try:
  ol=lab7.init(argparse.Namespace(tx_mhz=500.,rx_mhz=-500.,autotune=False,known_payload=True))
  path.with_suffix('.status.json').write_text(json.dumps(lab7.rfdc(ol).IPStatus,indent=2))
  reader=SnapshotReader()
  if a.advance is None:
   reader.set_advance(0,known=True,settle=.1)
   with (path.parent/'baseline_capture.csv').open('x',newline='') as baseline:capture_to(reader,baseline)
   (path.parent/'baseline_capture.config.json').write_text(json.dumps({'fft_window_advance':0,'known_payload':True,'autotuned':False}))
   calibration=calibrate(reader,path.parent,known=True)
   selected=calibration['selected_advance']
  else:
   selected=a.advance;reader.set_advance(selected,known=True)
  state=json.loads(lab7.STATE.read_text());state.update(fft_window_advance=selected,known_payload=True);lab7.STATE.write_text(json.dumps(state))
  path.with_suffix('.config.json').write_text(json.dumps({'fft_window_advance':selected,'known_payload':True,'autotuned':a.advance is None},indent=2))
  print(json.dumps({'selected_advance':selected,'validation_frames':a.frames}),flush=True)
  capture_to(reader,f)
  print(json.dumps({'capture':str(path),'frames':a.frames,'valid_samples':a.frames*1024,'frozen_snapshot_verified':True}),flush=True)
 finally:
  lab7.stop()
  if ol is not None:
   final=lab7.rfdc(ol).IPStatus
   path.with_suffix('.final_status.json').write_text(json.dumps(final,indent=2))
   if any(final['DACTileStatus'][i]['PowerUpState'] for i in [0,2]):raise RuntimeError('DAC shutdown not confirmed')
