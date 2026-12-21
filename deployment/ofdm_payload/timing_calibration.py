"""Physical FFT-window calibration; changes PL timing, never corrects samples per subcarrier."""
import csv,json,time
from pathlib import Path
import numpy as np
from analyze import PILOT,LEVELS

class SnapshotReader:
    def __init__(self):
        from pynq import MMIO
        self.mem=MMIO(0xA0004000,0x2000)
        self.trig=MMIO(0xA0010000,0x10000)
        self.control=MMIO(0xA0000000,0x2000)
        self.trig.write(4,0)
        self.known=True
        self.gain_shift=0
        self.raw_fullrate=False
    def set_advance(self,advance,known=True,settle=.05):
        if not -60<=advance<=60:raise ValueError('FFT advance must be -60..60')
        self.known=known
        word=(int(self.raw_fullrate)<<11)|(self.gain_shift<<9)|0x4c370000|(int(known)<<8)|(advance&255)
        self.control.write(0,word)
        time.sleep(settle)
        if self.control.read(0)!=word:raise RuntimeError('Control BRAM is not writable/stable: wrong overlay?')
    def capture(self):
        self.trig.write(0,0);time.sleep(.01)
        self.mem.write(2047*4,0)
        self.trig.write(0,1);time.sleep(.01);self.trig.write(0,0)
        deadline=time.monotonic()+2
        while self.mem.read(2047*4)!=0x4c374f4b:
            if time.monotonic()>deadline:raise RuntimeError('Snapshot timeout')
            time.sleep(.01)
        w=self.mem.array[:1024].copy()
        if not np.array_equal(w,self.mem.array[:1024]):raise RuntimeError('Snapshot not frozen')
        i=(w&65535).astype(np.int32);q=(w>>16).astype(np.int32)
        i[i>=32768]-=65536;q[q>=32768]-=65536
        return i+1j*q

def blind_score(z):
    # Locate output pilot positions with training samples only. Data labels are never used.
    candidates=[]
    for phase in range(66):
        ids=(np.arange(132)+phase)%66;mask=ids<33
        r=PILOT[ids[mask]];v=z[:132][mask]
        gain=np.vdot(r,v)/np.vdot(r,r)
        residual=float(np.sum(abs(v-gain*r)**2)/max(np.sum(abs(v)**2),1))
        candidates.append((residual,phase,gain))
    residual,phase,gain=min(candidates,key=lambda x:x[0])
    ids=(np.arange(len(z))+phase)%66
    if abs(gain)<1e-9: raise ValueError('No pilot gain: receiver is not locked')
    v=z[(np.arange(len(z))>=132)&(ids>=33)]/gain
    ih=np.argmin(abs(v.real[:,None]-LEVELS[None,:]),axis=1)
    qh=np.argmin(abs(v.imag[:,None]-LEVELS[None,:]),axis=1)
    nearest=LEVELS[ih]+1j*LEVELS[qh]
    err=float(np.sum(abs(v-nearest)**2));power=float(np.sum(abs(nearest)**2))
    return {'phase':phase,'gain_real':float(gain.real),'gain_imag':float(gain.imag),'pilot_nmse':residual,'error_power':err,'reference_power':power,
            'dd_evm_percent':100*np.sqrt(err/power),'occupied_points':len(set((ih+4*qh).tolist()))}

def longest_run(values,step):
    runs=[]
    for x in sorted(values):
        if not runs or x-runs[-1][-1]!=step:runs.append([x])
        else:runs[-1].append(x)
    return max(runs,key=len) if runs else []

def calibrate(reader,outdir,known=True):
    outdir=Path(outdir);outdir.mkdir(parents=True,exist_ok=True)
    measurements={};frame=0
    with (outdir/'calibration_capture.csv').open('x',newline='') as f:
        writer=csv.writer(f);writer.writerow(['advance','frame','sample','i','q'])
        def measure(advance):
            nonlocal frame
            if advance in measurements:return measurements[advance]
            reader.set_advance(advance,known)
            stats=[]
            for _ in range(3):
                z=reader.capture();s=blind_score(z);stats.append(s)
                for n,v in enumerate(z):writer.writerow([advance,frame,n,int(v.real),int(v.imag)])
                frame+=1
            f.flush()
            cost=100*np.sqrt(sum(s['error_power'] for s in stats)/sum(s['reference_power'] for s in stats))
            item={'advance':advance,'dd_evm_percent':float(cost),'snapshots':stats,
                  'pilot_lock':all(s['pilot_nmse']<.1 for s in stats)}
            measurements[advance]=item
            return item
        coarse=sorted(set(range(-60,61,8))|{0})
        for x in coarse:measure(x)
        minimum=min(measurements,key=lambda x:measurements[x]['dd_evm_percent'])
        best=measurements[minimum]['dd_evm_percent']
        threshold=min(12.5,max(3.,1.5*best))
        # Prefer the middle of a low-error region, not a noisy minimum at its edge.
        good=[x for x in coarse if measurements[x]['dd_evm_percent']<=threshold and measurements[x]['pilot_lock']]
        # The extra zero point should not split a step-8 coarse plateau.
        run=longest_run([x for x in good if x in range(-60,61,8)],8)
        center=int(round((run[0]+run[-1])/2)) if run else minimum
        fine=list(range(max(-60,center-6),min(60,center+6)+1))
        for x in fine:measure(x)
        goodfine=[x for x in fine if measurements[x]['dd_evm_percent']<=threshold and measurements[x]['pilot_lock']]
        run=longest_run(goodfine,1)
        selected=int(round((run[0]+run[-1])/2)) if run else min(measurements,key=lambda x:measurements[x]['dd_evm_percent'])
        reader.set_advance(selected,known,settle=.1)
    report={'algorithm':'Decision-directed 16-QAM window calibration; no TX payload bits used for selection',
            'selected_advance':selected,'known_payload':known,
            'qualified':bool(measurements[selected]['dd_evm_percent']<=12.5 and measurements[selected]['pilot_lock']),
            'baseline_dd_evm_percent':measurements[0]['dd_evm_percent'],
            'selected_calibration_dd_evm_percent':measurements[selected]['dd_evm_percent'],
            'plateau_threshold_percent':threshold,'calibration_snapshots':frame,
            'measurements':[measurements[x] for x in sorted(measurements)]}
    (outdir/'calibration.json').write_text(json.dumps(report,indent=2)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    xs=sorted(measurements);ys=[measurements[x]['dd_evm_percent'] for x in xs]
    fig,ax=plt.subplots(figsize=(8,4));ax.plot(xs,ys,'o-')
    ax.axvline(selected,color='green',label=f'selected advance {selected}')
    ax.axhline(12.5,color='red',ls='--',label='12.5% engineering limit')
    ax.set(xlabel='PL FFT-window advance (samples)',ylabel='Decision-directed calibration EVM (%)',title='Physical FFT window sweep (calibration data only)')
    ax.grid(alpha=.3);ax.legend();fig.tight_layout();fig.savefig(outdir/'timing_sweep.png',dpi=160)
    if not report['qualified']:
        raise RuntimeError('No qualified FFT window: acquisition failed; calibration diagnostics saved')
    return report
