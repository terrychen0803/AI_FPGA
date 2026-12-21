"""Locate reference bit errors without excluding failed snapshots."""
import argparse,json,csv,sys
from pathlib import Path
import numpy as np

def main():
    p=argparse.ArgumentParser();p.add_argument('capture');p.add_argument('--runtime',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    sys.path.insert(0,str(Path(a.runtime).resolve()))
    from analyze import analyze_frame,LEVELS,NIBBLE
    frames={}
    with Path(a.capture).open() as f:
        for r in csv.DictReader(f):frames.setdefault(int(r['frame']),[]).append(int(r['i'])+1j*int(r['q']))
    failed=[];total_errors=total_bits=0
    for frame,values in sorted(frames.items()):
        z=np.array(values);metrics,corrected,_=analyze_frame(z)
        total_errors+=metrics['bit_errors'];total_bits+=metrics['bits']
        if not metrics['bit_errors']:continue
        ids=(np.arange(len(z))+metrics['phase'])%66
        positions=np.where((np.arange(len(z))>=132)&(ids>=33))[0]
        ih=np.argmin(abs(corrected.real[:,None]-LEVELS[None,:]),axis=1);qh=np.argmin(abs(corrected.imag[:,None]-LEVELS[None,:]),axis=1)
        actual=ih+4*qh;expected=NIBBLE[ids[positions]-33];bad=np.where(actual!=expected)[0]
        errors=[{'sample':int(positions[k]),'data_slot':int(ids[positions[k]]-33),'expected_nibble':int(expected[k]),'received_nibble':int(actual[k]),'i':float(corrected[k].real),'q':float(corrected[k].imag)} for k in bad]
        failed.append({'frame':frame,'bit_errors':metrics['bit_errors'],'phase':metrics['phase'],'errors':errors})
    result={'frames':len(frames),'frames_with_bit_errors':len(failed),'total_bit_errors':total_errors,'total_bits':total_bits,'failed_frames':failed,
      'scope':'All snapshots retained; error concentration is diagnostic evidence, not proof of a root cause'}
    Path(a.out).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='failed_frames'},indent=2))
if __name__=='__main__':main()
