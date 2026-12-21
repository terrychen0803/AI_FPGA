#!/usr/bin/env python3
"""Reference-based lab7 16-QAM EVM/BER. Each input frame is a valid-only frozen snapshot."""
import argparse,csv,json,math
from pathlib import Path
import numpy as np
from scipy.stats import beta
PATTERN=int('0001011011110101111111011010011001111101101000011100110010111011',2)
BINS=np.array(list(range(17))+list(range(48,64)))
LEVELS=np.array([7772.,2591.,-7772.,-2591.])
SLOT=np.arange(33)
NIBBLE=SLOT%16
DATA=LEVELS[NIBBLE&3]+1j*LEVELS[(NIBBLE>>2)&3]
PILOT=np.array([8192. if ((PATTERN>>int(b))&1) else -8192. for b in BINS],dtype=complex)
REFERENCE=np.concatenate([PILOT,DATA])

def analyze_frame(z,training=132):
    if len(z)<training+132:raise ValueError('Not enough samples for separate alignment and evaluation')
    candidates=[]
    for phase in range(66):
        ids=(np.arange(training)+phase)%66
        r=REFERENCE[ids]
        gain=np.vdot(r,z[:training])/np.vdot(r,r)
        pilot_mask=ids<33
        pilot_r=r[pilot_mask];pilot_z=z[:training][pilot_mask]
        pilot_gain=np.vdot(pilot_r,pilot_z)/np.vdot(pilot_r,pilot_r)
        cost=float(np.sum(abs(pilot_z-pilot_gain*pilot_r)**2)/max(np.sum(abs(pilot_z)**2),1))
        candidates.append((cost,phase,gain))
    candidates.sort(key=lambda x:x[0])
    cost,phase,gain=candidates[0]
    if abs(gain)<1e-9:raise ValueError('Zero received gain')
    ids=(np.arange(len(z))+phase)%66
    evaluation=(np.arange(len(z))>=training)&(ids>=33)
    r=REFERENCE[ids[evaluation]]
    measured=z[evaluation]
    corrected=measured/gain
    expected=NIBBLE[ids[evaluation]-33]
    i_hat=np.argmin(abs(corrected.real[:,None]-LEVELS[None,:]),axis=1)
    q_hat=np.argmin(abs(corrected.imag[:,None]-LEVELS[None,:]),axis=1)
    received=i_hat+(q_hat<<2)
    xor=np.bitwise_xor(received,expected)
    errors=sum(int(v).bit_count() for v in xor)
    return dict(phase=phase,training_samples=training,pilot_alignment_nmse=cost,
                second_best_pilot_alignment_nmse=candidates[1][0],gain_real=float(gain.real),gain_imag=float(gain.imag),
                data_symbols=len(r),bit_errors=errors,bits=4*len(r),symbol_errors=int(np.count_nonzero(xor)),
                error_power=float(np.sum(abs(corrected-r)**2)),raw_error_power=float(np.sum(abs(measured-r)**2)),
                reference_power=float(np.sum(abs(r)**2))),corrected,r

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv');p.add_argument('--out',required=True)
    a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    frames={}
    with open(a.csv,newline='') as f:
        for row in csv.DictReader(f):frames.setdefault(int(row['frame']),[]).append(row)
    results=[];all_z=[];all_r=[]
    for frame,rows in sorted(frames.items()):
        if [int(x['sample']) for x in rows]!=list(range(1024)):raise ValueError('Frame is not a complete 1024-sample snapshot')
        z=np.array([int(x['i'])+1j*int(x['q']) for x in rows])
        result,corrected,r=analyze_frame(z)
        result['frame']=frame;results.append(result);all_z.extend(corrected);all_r.extend(r)
    if not results:raise ValueError('No frames')
    totals={k:sum(x[k] for x in results) for k in ['data_symbols','bits','bit_errors','symbol_errors','error_power','raw_error_power','reference_power']}
    evm=math.sqrt(totals['error_power']/totals['reference_power'])
    raw_evm=math.sqrt(totals['raw_error_power']/totals['reference_power'])
    errors,bits=totals['bit_errors'],totals['bits']
    low=0. if errors==0 else float(beta.ppf(.025,errors,bits-errors+1))
    high=1. if errors==bits else float(beta.ppf(.975,errors+1,bits-errors))
    upper95=float(beta.ppf(.95,errors+1,bits-errors)) if errors<bits else 1.
    config_path=Path(a.csv).with_suffix('.config.json')
    report={'configuration':json.loads(config_path.read_text()) if config_path.exists() else None,'overlay_manifest':json.loads((Path(__file__).parent/'manifest.json').read_text()) if (Path(__file__).parent/'manifest.json').exists() else None,'modulation':'16-QAM, RTL label order [00:+3,01:+1,10:-3,11:-1] on each axis',
            'reference':'Known deterministic test payload, slots 0..32, nibble=slot mod16; alternating BPSK pilot symbols',
            'capture':'1024 valid-only EQ samples per frozen BRAM snapshot',
            'alignment':'66 positions searched using the known BPSK pilots within first132 samples per frame, excluded from metrics; no phase search on evaluation data',
            'normalization':'RMS reference symbol power; one complex gain fitted on training samples only',
            'frames':len(results),'totals':totals,'rms_evm_percent':100*evm,
            'rms_evm_db':20*math.log10(evm) if evm else None,'raw_rms_evm_percent':100*raw_evm,
            'ber':errors/bits,'ber_exact_95pct_ci':[low,high],'ber_one_sided_95pct_upper':upper95,
            'ser':totals['symbol_errors']/totals['data_symbols'],
            'internal_acceptance_criteria':{'rms_evm_percent_max':12.5,'observed_bit_errors_max':0,
                                            'max_training_pilot_alignment_nmse':.1},
            'acceptance_note':'Engineering test limits, not a claim of compliance with a radio standard. BER confidence interval assumes independent bit trials; repeated payload and channel correlation limit that assumption.',
            'per_frame':results}
    report['receiver_lock_validated']=max(x['pilot_alignment_nmse'] for x in results)<.1
    report['metrics_interpretation']='Locked reference evaluation' if report['receiver_lock_validated'] else 'Acquisition failed: EVM/BER are diagnostic comparison values, not a locked-link quality measurement'
    report['passes_internal_criteria']=evm<=.125 and errors==0 and max(x['pilot_alignment_nmse'] for x in results)<.1
    (out/'metrics.json').write_text(json.dumps(report,indent=2)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    z=np.asarray(all_z);r=np.asarray(all_r)
    fig,axs=plt.subplots(1,2,figsize=(12,5))
    axs[0].scatter(z.real,z.imag,s=3,alpha=.2,label='RX evaluation samples')
    ideal=np.array([i+1j*q for i in LEVELS for q in LEVELS])
    axs[0].scatter(ideal.real,ideal.imag,c='red',marker='x',s=50,label='Ideal 16-QAM')
    axs[0].set(xlabel='I',ylabel='Q',title=f'Reference EVM {100*evm:.2f}% | BER {errors}/{bits}')
    axs[0].set_aspect('equal',adjustable='box');axs[0].grid(alpha=.3);axs[0].legend(fontsize=8)
    axs[1].hist(abs(z-r)/np.sqrt(np.mean(abs(r)**2))*100,bins=60)
    axs[1].set(xlabel='Normalized error magnitude (%)',ylabel='Symbols',title='Evaluation error distribution')
    fig.tight_layout();fig.savefig(out/'constellation_evm.png',dpi=180)
    print(json.dumps({k:report[k] for k in ['frames','rms_evm_percent','raw_rms_evm_percent','ber','ber_exact_95pct_ci','passes_internal_criteria']},indent=2))
if __name__=='__main__':main()
