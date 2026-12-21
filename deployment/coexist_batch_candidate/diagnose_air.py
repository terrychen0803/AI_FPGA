#!/usr/bin/env python3
"""Acquire ADC C before equalization with DAC on/off; always shut DAC down."""
import argparse,fcntl,json,time
from pathlib import Path
import numpy as np
import lab7
from timing_calibration import SnapshotReader
from pynq import MMIO
p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--frames',type=int,default=100);a=p.parse_args()
out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
for name in ['manifest.json','features.json']:
 (out/name).write_bytes((lab7.BASE/name).read_bytes())
def save(reader,name):
 frames=[];retries=0
 for _ in range(a.frames):
  for attempt in range(5):
   try:frames.append(reader.capture());break
   except RuntimeError as error:
    if str(error)!='Snapshot timeout' or attempt==4:raise
    retries+=1;time.sleep(.02)
 z=np.array(frames)
 np.savez_compressed(out/(name+'.npz'),iq=z,sample_rate_hz=307200000.)
 return {'trigger_retries':retries,'rms':float(np.sqrt(np.mean(abs(z)**2))),'peak':float(np.max(abs(z))), 'component_clip_count':int(np.count_nonzero(abs(z.real)>=32760)+np.count_nonzero(abs(z.imag)>=32760))}
with open('/tmp/lab7-sd.lock','w') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 try:
  ol=lab7.init(argparse.Namespace(tx_mhz=500.,rx_mhz=-500.,autotune=False,known_payload=True))
  rf=lab7.rfdc(ol);reader=SnapshotReader();reader.mem=MMIO(0xA0002000,0x2000)
  cfg={}
  for tile in [0,2]:
   for block in [0,1]:
    b=rf.adc_tiles[tile].blocks[block]
    d={}
    for key in ['MixerSettings','DSA','NyquistZone','DecimationFactor','BlockStatus']:
     try:d[key]=getattr(b,key)
     except Exception as e:d[key]=str(e)
    cfg[f'ADC{tile}.{block}']=d
  for tile in [0,2]:
   b=rf.dac_tiles[tile].blocks[0];d={}
   for key in ['MixerSettings','QMCSettings','NyquistZone','BlockStatus']:
    try:d[key]=getattr(b,key)
    except Exception as e:d[key]=str(e)
   cfg[f'DAC{tile}.0']=d
  (out/'rfdc_config.json').write_text(json.dumps(cfg,indent=2,default=str))
  reader.gain_shift=0;reader.set_advance(0,known=True)
  result={'gain1':save(reader,'adc_c_gain1')}
  reader.gain_shift=2;reader.set_advance(0,known=True)
  result['on']=save(reader,'adc_c_tx_on')
  result['tx_gain_on']=4
  lab7.stop();time.sleep(.1)
  result['off']=save(reader,'adc_c_tx_off')
  result['final_status']=rf.IPStatus
  (out/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
 finally:lab7.stop()
