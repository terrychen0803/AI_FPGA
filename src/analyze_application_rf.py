"""Measure application EVM/BER on all locked evaluation symbols, including CRC failures."""
import argparse,json,csv,math
from pathlib import Path
import numpy as np
from scipy.stats import beta
from payload import data_nibbles
from decode_ofdm import decode_snapshot,LEVELS

def analyze(rf):
    rf=Path(rf);records=json.loads((rf/'records.json').read_text())
    points=[];reference_points=[]
    errors=bits=frames=unlocked=0;error_power=reference_power=0.;details=[]
    for rec in records:
        expected=np.array(data_nibbles(bytes.fromhex(rec['model_observation']['ofdm_preflight'].get('wire_payload_hex',rec['expected_payload_hex'])))[:32])
        ideal=LEVELS[expected&3]+1j*LEVELS[expected>>2]
        groups={}
        with (rf/('record_%04d.csv'%rec['generation'])).open() as f:
            for row in csv.DictReader(f):groups.setdefault(int(row['frame']),[]).append(row)
        record_errors=record_bits=0
        before_error_power=error_power;before_reference_power=reference_power
        for frame,rows in sorted(groups.items()):
            if [int(r['sample']) for r in rows]!=list(range(1024)):raise ValueError('Incomplete snapshot')
            z=np.array([int(r['i'])+1j*int(r['q']) for r in rows])
            try:lock=decode_snapshot(z)
            except ValueError:unlocked+=1;continue
            frames+=1;gain=complex(lock['gain_real'],lock['gain_imag'])
            ids=(np.arange(1024)+lock['phase'])%66
            for start in np.where(ids==33)[0]:
                if start<132 or start+33>1024:continue
                measured=z[start:start+32]/gain
                i=np.argmin(abs(measured.real[:,None]-LEVELS[None,:]),axis=1)
                q=np.argmin(abs(measured.imag[:,None]-LEVELS[None,:]),axis=1)
                xor=np.bitwise_xor(i+(q<<2),expected)
                wrong=sum(int(v).bit_count() for v in xor)
                errors+=wrong;bits+=128;record_errors+=wrong;record_bits+=128
                points.extend(measured);reference_points.extend(ideal)
                error_power+=float(np.sum(abs(measured-ideal)**2))
                reference_power+=float(np.sum(abs(ideal)**2))
        details.append({'generation':rec['generation'],'bit_errors':record_errors,'bits':record_bits,
          'pre_ifft_shift':rec['model_observation']['ofdm_preflight']['selected_shift'],
          'error_power':error_power-before_error_power,'reference_power':reference_power-before_reference_power})
    if not bits:raise ValueError('No locked application evaluation bits')
    interval=[0. if errors==0 else float(beta.ppf(.025,errors,bits-errors+1)),
      1. if errors==bits else float(beta.ppf(.975,errors+1,bits-errors))]
    result={'rms_evm_percent':100*math.sqrt(error_power/reference_power),'bit_errors':errors,'bits':bits,
      'ber':errors/bits,'ber_exact_95pct_ci':interval,'locked_snapshots':frames,'unlocked_snapshots':unlocked,
      'normalization':'One gain fitted only on first132 pilot training samples per snapshot; actual transmitted wire-payload reference power',
      'evaluation':'All complete evaluation data symbols from locked snapshots, including CRC/format failures; 32 nibbles /128bits, padding excluded',
      'alignment':'pilot-only; expected payload used after synchronization for evaluation, never for phase selection',
      'scope':'Controlled repeated payload in frozen snapshots; not a continuous link BER or independent-trials confidence guarantee',
      'records':details}
    import os
    cache=Path(__file__).resolve().parents[1]/'.cache/matplotlib';cache.mkdir(parents=True,exist_ok=True)
    os.environ.setdefault('MPLCONFIGDIR',str(cache))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    values=np.array(points);refs=np.array(reference_points)
    selection=np.linspace(0,len(values)-1,min(50000,len(values)),dtype=int)
    fig,axes=plt.subplots(1,2,figsize=(12,5))
    axes[0].scatter(values[selection].real,values[selection].imag,s=2,alpha=.15,label='RF application samples')
    ideal_points=np.array([i+1j*q for i in LEVELS for q in LEVELS])
    axes[0].scatter(ideal_points.real,ideal_points.imag,marker='x',color='red',s=45,label='Ideal16-QAM')
    axes[0].set(xlabel='I',ylabel='Q',title=f"Application EVM {result['rms_evm_percent']:.2f}% | BER {errors}/{bits}")
    axes[0].set_aspect('equal','box');axes[0].grid(alpha=.25);axes[0].legend(fontsize=8)
    magnitude=100*abs(values-refs)/np.sqrt(np.mean(abs(refs)**2))
    axes[1].hist(magnitude,bins=60);axes[1].set(xlabel='Error magnitude / RMS reference (%)',ylabel='Symbols',title='All locked evaluation symbols, including CRC failures')
    fig.tight_layout();fig.savefig(rf/'application_constellation.png',dpi=160);plt.close(fig)
    (rf/'application_metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['rms_evm_percent','bit_errors','bits','ber','locked_snapshots','unlocked_snapshots']},indent=2))
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('rf');a=p.parse_args();analyze(a.rf)
