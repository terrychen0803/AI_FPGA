#!/usr/bin/env python3
import argparse,csv,fcntl,json,time,traceback
from pathlib import Path
import numpy as np
import lab7
from timing_calibration import SnapshotReader,calibrate
from pynq import MMIO
p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--frames',type=int,default=100);a=p.parse_args()
out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
for name in ['manifest.json','features.json']:(out/name).write_bytes((lab7.BASE/name).read_bytes())
def raw_save(reader,name,full):
 reader.raw_fullrate=full;reader.set_advance(0,known=True,settle=.1)
 z=np.array([reader.capture() for _ in range(a.frames)])
 np.savez_compressed(out/(name+'.npz'),iq=z,sample_rate_hz=307200000. if full else 600000.)
 return {'rms':float(np.sqrt(np.mean(abs(z)**2))),'peak':float(np.max(abs(z))),'clipped_components':int(np.count_nonzero(abs(z.real)>=32760)+np.count_nonzero(abs(z.imag)>=32760))}
def eq_save(reader,name):
 with (out/name).open('x',newline='') as f:
  w=csv.writer(f);w.writerow(['frame','sample','i','q'])
  for frame in range(a.frames):
   z=reader.capture()
   for n,v in enumerate(z):w.writerow([frame,n,int(v.real),int(v.imag)])
  f.flush()
with open('/tmp/lab7-sd.lock','w') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);ol=None;summary={}
 try:
  ol=lab7.init(argparse.Namespace(tx_mhz=500.,rx_mhz=-500.,autotune=False,known_payload=True))
  rf=lab7.rfdc(ol);summary['initial_status']=rf.IPStatus
  raw=SnapshotReader();raw.mem=MMIO(0xA0002000,0x2000)
  summary['pre_cic_on']=raw_save(raw,'pre_cic_tx_on',True)
  summary['post_cic_on']=raw_save(raw,'adc_c_tx_on',False)
  reader=SnapshotReader();reader.set_advance(0,known=True);eq_save(reader,'baseline_capture.csv')
  try:cal=calibrate(reader,out,known=True)
  except RuntimeError as e:
   if 'No qualified' not in str(e):raise
   summary['calibration_error']=str(e);cal=json.loads((out/'calibration.json').read_text())
  summary['calibration_qualified']=cal['qualified']
  config={'fft_window_advance':cal['selected_advance'],'known_payload':True,'sample_rate_hz':600000,'tx_gain':1,'rx_cic_digital_gain':128,'rate_change':512,'calibration_qualified':cal['qualified']}
  (out/'capture.config.json').write_text(json.dumps(config,indent=2));eq_save(reader,'capture.csv')
  lab7.stop();time.sleep(.1)
  summary['pre_cic_off']=raw_save(raw,'pre_cic_tx_off',True)
  summary['post_cic_off']=raw_save(raw,'adc_c_tx_off',False)
 except Exception as e:
  summary['error']=repr(e);(out/'error.txt').write_text(traceback.format_exc());raise
 finally:
  lab7.stop()
  if ol is not None:
   summary['final_status']=lab7.rfdc(ol).IPStatus
  (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
  if ol is not None and any(summary['final_status']['DACTileStatus'][i]['PowerUpState'] for i in [0,2]):raise RuntimeError('DAC shutdown not confirmed')
