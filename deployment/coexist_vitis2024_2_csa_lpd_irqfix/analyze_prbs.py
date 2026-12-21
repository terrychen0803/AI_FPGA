#!/usr/bin/env python3
"""Decision-directed constellation diagnostics for PRBS mode; does not claim true BER."""
import argparse,csv,json
from pathlib import Path
import numpy as np
from timing_calibration import blind_score
from analyze import LEVELS
p=argparse.ArgumentParser(description=__doc__);p.add_argument('csv');p.add_argument('--out',required=True);a=p.parse_args()
out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
groups={}
for r in csv.DictReader(open(a.csv)):groups.setdefault(int(r['frame']),[]).append(r)
stats=[];points=[]
for f,rows in groups.items():
 assert [int(r['sample']) for r in rows]==list(range(1024))
 z=np.array([int(r['i'])+1j*int(r['q']) for r in rows]);s=blind_score(z);s['frame']=f;stats.append(s)
 ids=(np.arange(1024)+s['phase'])%66
 points.extend(z[(np.arange(1024)>=132)&(ids>=33)]/complex(s['gain_real'],s['gain_imag']))
evm=100*np.sqrt(sum(x['error_power'] for x in stats)/sum(x['reference_power'] for x in stats))
report={'modulation':'Original PRBS-driven16-QAM','frames':len(groups),'decision_directed_evm_percent':float(evm),
        'ber':None,'ber_note':'TX PRBS phase is not captured. Nearest-point error is not a true bit-error rate.',
        'per_frame':stats}
(out/'prbs_metrics.json').write_text(json.dumps(report,indent=2)+'\n')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
z=np.array(points);ideal=np.array([i+1j*q for i in LEVELS for q in LEVELS]);fig,ax=plt.subplots(figsize=(6,6))
ax.scatter(z.real,z.imag,s=3,alpha=.2);ax.scatter(ideal.real,ideal.imag,c='red',marker='x',s=50)
ax.set(xlabel='I',ylabel='Q',title=f'PRBS 16-QAM: DD EVM {evm:.2f}% (BER not measured)');ax.set_aspect('equal',adjustable='box');ax.grid(alpha=.3);fig.tight_layout();fig.savefig(out/'prbs_constellation.png',dpi=170)
print(json.dumps({'frames':len(groups),'decision_directed_evm_percent':float(evm),'ber':None}))
