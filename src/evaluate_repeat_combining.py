"""Offline repeated-record median experiment; raw BER remains separately reported."""
import argparse,json,csv,math
from collections import Counter
from pathlib import Path
import numpy as np
from payload import data_nibbles,from_nibbles,decode
from decode_ofdm import decode_snapshot,LEVELS
from whitening import whiten,MODE

def hard(v):
    i=np.argmin(abs(v.real[:,None]-LEVELS[None,:]),axis=1)
    q=np.argmin(abs(v.imag[:,None]-LEVELS[None,:]),axis=1)
    return i+(q<<2)
def bit_errors(actual,expected):return sum(int(v).bit_count() for v in np.bitwise_xor(actual,expected))
def evaluate(rf,repeat):
    rows=json.loads((rf/'records.json').read_text());errors=bits=raw_errors=raw_bits=unlocked=0
    error_power=reference_power=0.;groups=Counter();valid=matched=0
    for rec in rows:
        original=bytes.fromhex(rec['expected_payload_hex']);pre=rec['model_observation']['ofdm_preflight']
        wire=bytes.fromhex(pre.get('wire_payload_hex',original.hex()));expected=np.array(data_nibbles(wire));ideal=LEVELS[expected&3]+1j*LEVELS[expected>>2]
        frames={}
        with (rf/('record_%04d.csv'%rec['generation'])).open() as f:
            for r in csv.DictReader(f):frames.setdefault(int(r['frame']),[]).append(int(r['i'])+1j*int(r['q']))
        for values in frames.values():
            z=np.array(values)
            try:lock=decode_snapshot(z)
            except ValueError:unlocked+=1;continue
            ids=(np.arange(len(z))+lock['phase'])%66;gain=complex(lock['gain_real'],lock['gain_imag'])
            packets=[z[start:start+33]/gain for start in np.where(ids==33)[0] if start>=132 and start+33<=len(z)]
            for packet in packets:
                raw_errors+=bit_errors(hard(packet)[:32],expected[:32]);raw_bits+=128
            for n in range(0,len(packets),repeat):
                selected=np.array(packets[n:n+repeat]);groups[len(selected)]+=1
                # Selection and median never see TX expected labels.
                combined=np.median(selected.real,axis=0)+1j*np.median(selected.imag,axis=0)
                actual=hard(combined);errors+=bit_errors(actual[:32],expected[:32]);bits+=128
                error_power+=float(np.sum(abs(combined[:32]-ideal[:32])**2));reference_power+=float(np.sum(abs(ideal[:32])**2))
                try:
                    payload=from_nibbles(actual.tolist())
                    if pre.get('whitening')==MODE:payload=whiten(payload)
                    decode(payload);valid+=1;matched+=payload==original
                except ValueError:pass
    report={'raw_complete_frame_bit_errors':raw_errors,'raw_complete_frame_bits':raw_bits,
      'combined_bit_errors':errors,'combined_bits':bits,'combined_evm_percent':100*math.sqrt(error_power/reference_power),
      'maximum_repeats_per_group':repeat,'group_contributor_counts':dict(groups),'unlocked_snapshots':unlocked,
      'combined_crc_valid':valid,'combined_crc_valid_and_exact':matched,
      'scope':'Offline controlled repeated-record median; all complete evaluation frames included, including CRC failures. Final partial group uses fewer repeats. Structural partial frames excluded from both compared complete-frame metrics; original raw metrics file untouched. Not continuous PER or new RF evidence.',
      'not_a_phy_gate_replacement':True}
    (rf/'repeat_combining_experiment.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('rf',type=Path);p.add_argument('--repeat',type=int,default=5);a=p.parse_args()
    if not 1<=a.repeat<=32:raise ValueError('Repeat must be1..32')
    evaluate(a.rf,a.repeat)
