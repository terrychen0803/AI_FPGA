"""Check actual application payloads against the established AMD IFFT bit-accurate model."""
import json,subprocess,os
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];old=Path('/home/icclz1/FPGA_class/lab7_verify/iteration3')
obs=json.loads((ROOT/'results/arm_course_bus_4threads/observations.json').read_text())
levels=np.array([7772,2591,-7772,-2591]);bins=np.array(list(range(17))+list(range(48,64)))
report={}
for mode in ['direct','slot_mask']:
    peaks=[];freq=[]
    for o in obs:
        data=bytes.fromhex(o['payload_hex']);n=np.array([x for b in data for x in [b>>4,b&15]]+[0])
        if mode=='slot_mask':n[:32]^=np.arange(32)%16
        f=np.zeros(64,complex);f[bins]=levels[n&3]+1j*levels[n>>2];freq.append(f)
        t=np.fft.ifft(f)*16;peaks.append(float(max(abs(t.real).max(),abs(t.imag).max())))
    env=dict(os.environ);env['LD_LIBRARY_PATH']=str(old/'cmodel')
    overflow=0;actual_peak=0
    for i in range(0,len(freq),2):
        pair=freq[i:i+2]
        if len(pair)<2:pair.append(pair[0])
        text=''.join(f'{v.real} {v.imag}\n' for f in pair for v in f)
        p=subprocess.run([str(old/'model_probe')],input=text,text=True,capture_output=True,env=env,check=True)
        overflow+=sum('overflow 1' in l for l in p.stderr.splitlines())
        for line in p.stdout.splitlines():
            _,_,ir,qr=map(int,line.split(','));actual_peak=max(actual_peak,abs(ir),abs(qr))
    report[mode]={'max_component_float_ifft':max(peaks),'records_over_16bit':int(sum(p>32767 for p in peaks)),
                  'records':len(peaks),'AMD_model_overflow_blocks':overflow,'AMD_model_observed_peak':actual_peak}
(ROOT/'results/payload_papr_analysis.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
