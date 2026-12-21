"""Offline comparison of pilot and decision-directed equalizers; no TX labels used for channel fitting."""
import json,csv,sys
from pathlib import Path
import numpy as np
from decode_ofdm import decode_snapshot,PILOT,LEVELS
from payload import data_nibbles

def run(rf):
    entries=json.loads((rf/'records.json').read_text());stats={m:[0,0,0.,0.] for m in ['training_scalar','preceding_pilot_scalar','training_carrier','snapshot_carrier_offline','dd_training_scalar']}
    for rec in entries:
        expected=np.array(data_nibbles(bytes.fromhex(rec['expected_payload_hex']))[:32]);ideal=LEVELS[expected&3]+1j*LEVELS[expected>>2]
        frames={}
        with (rf/('record_%04d.csv'%rec['generation'])).open() as f:
            for r in csv.DictReader(f):frames.setdefault(int(r['frame']),[]).append(int(r['i'])+1j*int(r['q']))
        for zz in frames.values():
            z=np.array(zz)
            try:lock=decode_snapshot(z)
            except ValueError:continue
            ids=(np.arange(1024)+lock['phase'])%66;g=complex(lock['gain_real'],lock['gain_imag'])
            channels={}
            for m,mask in [('training_carrier',np.arange(1024)<132),('snapshot_carrier_offline',np.ones(1024,dtype=bool))]:
                channels[m]=np.array([np.mean(z[(ids==k)&mask])/PILOT[k] for k in range(33)])
            train=z[(np.arange(1024)<132)&(ids>=33)]
            dd=g
            for _ in range(3):
                v=train/dd
                ih=np.argmin(abs(v.real[:,None]-LEVELS[None,:]),axis=1);qh=np.argmin(abs(v.imag[:,None]-LEVELS[None,:]),axis=1)
                decided=LEVELS[ih]+1j*LEVELS[qh]
                dd=np.vdot(decided,train)/np.vdot(decided,decided)
            for start in np.where(ids==33)[0]:
                if start<132 or start+33>1024:continue
                preceding=z[start-33:start];local=np.vdot(PILOT,preceding)/np.vdot(PILOT,PILOT)
                for mode,gg in [('dd_training_scalar',dd),('training_scalar',g),('preceding_pilot_scalar',local),('training_carrier',channels['training_carrier'][:32]),('snapshot_carrier_offline',channels['snapshot_carrier_offline'][:32])]:
                    measured=z[start:start+32]/gg
                    i=np.argmin(abs(measured.real[:,None]-LEVELS[None,:]),axis=1);q=np.argmin(abs(measured.imag[:,None]-LEVELS[None,:]),axis=1)
                    s=stats[mode];s[0]+=sum(int(v).bit_count() for v in np.bitwise_xor(i+(q<<2),expected));s[1]+=128
                    s[2]+=float(np.sum(abs(measured-ideal)**2));s[3]+=float(np.sum(abs(ideal)**2))
    result={m:{'bit_errors':s[0],'bits':s[1],'evm_percent':100*np.sqrt(s[2]/s[3])} for m,s in stats.items()}
    result['scope']='Offline algorithm experiment; DD uses nearest constellation decisions on training samples only. snapshot_carrier_offline uses future pilots, not a causal streaming receiver. TX data labels used only for metrics.'
    (rf/'pilot_tracking_experiment.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':run(Path(sys.argv[1]))
