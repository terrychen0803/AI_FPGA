"""Blind payload decode from PL EQ snapshots using pilots, never TX payload labels."""
import argparse,csv,json
from functools import lru_cache
from pathlib import Path
import numpy as np
from payload import from_nibbles,decode
from whitening import whiten
PATTERN=int('0001011011110101111111011010011001111101101000011100110010111011',2)
BINS=list(range(17))+list(range(48,64))
PILOT=np.array([8192. if (PATTERN>>b)&1 else -8192. for b in BINS])
LEVELS=np.array([7772.,2591.,-7772.,-2591.])

@lru_cache(maxsize=8)
def pilot_indices(training):
    return tuple((np.flatnonzero(ids < 33), PILOT[ids[ids < 33]])
                 for ids in ((np.arange(training)+phase)%66 for phase in range(66)))


@lru_cache(maxsize=8)
def pilot_matrices(training):
    patterns = pilot_indices(training)
    indices = np.stack([item[0] for item in patterns])
    expected = np.stack([item[1] for item in patterns])
    return indices, expected, np.sum(expected**2, axis=1)


def decode_snapshot(z,training=132,whitening=False):
    if len(z)!=1024:raise ValueError('Expected 1024 valid-only EQ samples')
    if training < 66 or training > len(z):
        raise ValueError('Pilot training must span at least one complete period')
    patterns = pilot_indices(training)
    if training % 66 == 0:
        indices, expected, power = pilot_matrices(training)
        observed = z[indices]
        gains = np.sum(expected*observed, axis=1)/power
        costs = np.sum(abs(observed-gains[:,None]*expected)**2, axis=1)
        costs /= np.maximum(np.sum(abs(observed)**2,axis=1),1)
        order = np.argsort(costs, kind='stable')
        phase = int(order[0])
        gain, cost, second_cost = gains[phase], float(costs[phase]), float(costs[order[1]])
    else:
        candidates=[]
        for phase,(indices,expected) in enumerate(patterns):
            observed=z[indices]
            gain=np.vdot(expected,observed)/np.vdot(expected,expected)
            cost=float(np.sum(abs(observed-gain*expected)**2)/max(np.sum(abs(observed)**2),1))
            candidates.append((cost,phase,gain))
        candidates.sort(key=lambda item:item[0])
        cost,phase,gain=candidates[0]
        second_cost=candidates[1][0]
    if cost>=.1 or abs(gain)<1e-9:raise ValueError(f'No pilot lock: NMSE={cost}')
    ids=(np.arange(len(z))+phase)%66
    records=[];raw_records=[];attempts=0;failures=[]
    for start in np.where(ids==33)[0]:
        if start<training or start+33>len(z):continue
        measured=z[start:start+33]/gain
        i=np.argmin(abs(measured.real[:,None]-LEVELS[None,:]),axis=1)
        q=np.argmin(abs(measured.imag[:,None]-LEVELS[None,:]),axis=1)
        nibbles=(i+(q<<2)).tolist();attempts+=1
        try:
            data=from_nibbles(nibbles)
            if whitening:data=whiten(data)
            raw_records.append({'sample_start':int(start),'payload_hex':data.hex()})
            record=decode(data)
            records.append({'sample_start':int(start),'payload_hex':data.hex(),**record})
        except ValueError as e:failures.append({'sample_start':int(start),'reason':str(e)})
    return {'phase':phase,'training_pilot_nmse':cost,'second_best_nmse':second_cost,
      'gain_real':float(gain.real),'gain_imag':float(gain.imag),'attempted_data_symbols':attempts,'records':records,'raw_records':raw_records,'failures':failures}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture');p.add_argument('--out',required=True);a=p.parse_args()
    frames={}
    with open(a.capture) as f:
        for r in csv.DictReader(f):frames.setdefault(int(r['frame']),[]).append(r)
    decoded=[]
    for frame,rows in sorted(frames.items()):
        if [int(r['sample']) for r in rows]!=list(range(1024)):raise ValueError('Non-contiguous snapshot')
        z=np.array([int(r['i'])+1j*int(r['q']) for r in rows])
        try:decoded.append({'frame':frame,'locked':True,**decode_snapshot(z)})
        except ValueError as e:decoded.append({'frame':frame,'locked':False,'error':str(e)})
    records=[r for f in decoded if f['locked'] for r in f['records']]
    report={'input':'Actual PL EQ snapshot CSV','alignment':'pilot-only first132 samples; evaluation data labels never used',
      'frames':decoded,'valid_records':len(records),'unique_payloads':sorted(set(r['payload_hex'] for r in records)),
      'note':'Snapshot observations are not a continuous packet-error-rate measurement. CRC validates integrity, not radio authentication.'}
    Path(a.out).write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ['valid_records','unique_payloads']},indent=2))
if __name__=='__main__':main()
