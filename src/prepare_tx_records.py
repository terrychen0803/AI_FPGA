"""Select per-record OFDM amplitude with AMD bit-accurate IFFT overflow checking."""
import argparse,json,os,subprocess,hashlib
from pathlib import Path
import numpy as np
from payload import data_nibbles,decode
from whitening import whiten,MODE
OLD=Path(os.environ.get('RFSOC_FFT_DIR', Path(__file__).resolve().parents[1]/'fft')).resolve()
LEVELS=np.array([7772,2591,-7772,-2591]);BINS=np.array(list(range(17))+list(range(48,64)))
PATTERN=int('0001011011110101111111011010011001111101101000011100110010111011',2)

def check(data,shift):
    n=np.array(data_nibbles(data));f=np.zeros(64,complex)
    f[BINS]=(LEVELS[n&3]>>shift)+1j*(LEVELS[n>>2]>>shift)
    pilot=np.zeros(64,complex)
    for b in list(range(18))+list(range(47,64)):pilot[b]=(8192 if (PATTERN>>b)&1 else -8192)>>shift
    text=''.join(f'{v.real} {v.imag}\n' for signal in [pilot,f] for v in signal)
    env=dict(os.environ);env['LD_LIBRARY_PATH']=str(OLD/'cmodel')
    p=subprocess.run([str(OLD/'model_probe')],input=text,text=True,capture_output=True,env=env,check=True)
    overflow=any('overflow 1' in l for l in p.stderr.splitlines())
    peak=max(abs(v) for l in p.stdout.splitlines() for v in list(map(int,l.split(',')))[2:])
    return {'overflow':overflow,'peak_component':peak,'shift':shift}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('observations');p.add_argument('--out',required=True);p.add_argument('--whitening',action='store_true',help='Fixed public PRBS7 XOR before QAM mapping');p.add_argument('--mapping-only',action='store_true',help='Raw16-byte mapping vectors; no application CRC/field validation');a=p.parse_args()
    observations=json.loads(Path(a.observations).read_text());results=[]
    for o in observations:
        data=bytes.fromhex(o['payload_hex'])
        if len(data)!=16:raise ValueError('Record must be16 bytes')
        if not a.mapping_only:decode(data)
        wire=whiten(data) if a.whitening else data
        trials=[]
        for shift in range(3):
            trial=check(wire,shift);trials.append(trial)
            if not trial['overflow'] and trial['peak_component']<=32000:break
        else:raise RuntimeError('No safe IFFT amplitude for record')
        results.append({**o,'ofdm_preflight':{'method':'AMD FFT v9.1 bit-accurate C model, actual RTL scaling and pilot/data; no encryption',
            'payload_sha256':hashlib.sha256(data).hexdigest(),'wire_payload_hex':wire.hex(),
            'wire_payload_sha256':hashlib.sha256(wire).hexdigest(),'whitening':MODE if a.whitening else 'none','selected_shift':shift,'trials':trials}})
    Path(a.out).write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps({'records':len(results),'selected_shifts':[r['ofdm_preflight']['selected_shift'] for r in results]}))
if __name__=='__main__':main()
