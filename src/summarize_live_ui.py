#!/usr/bin/env python3
"""Summarize browser observations and sampled component power."""
import argparse
import collections
import json
from pathlib import Path
import numpy as np


def stats(values):
    if not values:
        return None
    return dict(n=len(values), p50=float(np.percentile(values, 50)),
                p95=float(np.percentile(values, 95)), mean=float(np.mean(values)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('measurements', type=Path)
    parser.add_argument('--power', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    rows = json.loads(args.measurements.read_text())
    power = collections.defaultdict(list)
    if args.power:
        for line in args.power.read_text().splitlines():
            sample = json.loads(line)
            if sample['status'] in {'checking', 'inference', 'preflight', 'rf', 'processing'}:
                power[sample['job']].append(sample)
    result = {}
    for backend in ('arm', 'dpu', 'gpu'):
        runs = [r for r in rows if r['backend'] == backend]
        complete = [r for r in runs if r['status'] == 'complete'
                    and len(r['frames']) == 6 and all(
                        f['success'] and f['crc'] == 'PASS' for f in r['frames'])]
        cold, continuous, gaps, evm = [], [], [], []
        errors = bits = 0
        for row in complete:
            times = [f['ms'] for f in row['frames']]
            cold.append(times[0])
            continuous.extend(times[1:])
            gaps.extend(np.diff(times).tolist())
            metrics = row['metrics']
            evm.append(metrics['rms_evm_percent'])
            errors += metrics['bit_errors']
            bits += metrics['bits']
        rail_power, gpu_power, rail_energy, gpu_energy = [], [], [], []
        for row in complete:
            samples = power[row['job']]
            if len(samples) >= 2 and samples[-1]['t'] - samples[0]['t'] >= row['frames'][-1]['ms']/1000 - 4:
                t = [sample['t'] for sample in samples]
                # Integrate only the actually sampled interval, omitting missing startup/shutdown time.
                rail_energy.append(float(np.trapz([sum(sample['board_rails_w']) for sample in samples], t))/6)
                gpu_energy.append(float(np.trapz([sample['gpu_w'] for sample in samples], t))/6)
            for sample in samples:
                rail_power.append(sum(sample['board_rails_w']))
                gpu_power.append(sample['gpu_w'])
        result[backend] = dict(attempts=len(runs), complete=len(complete),
            successful_records=sum(sum(f['success'] and f['crc']=='PASS' for f in r['frames']) for r in runs),
            cold_ms=stats(cold), continuous_ms=stats(continuous), display_gap_ms=stats(gaps),
            evm_percent=stats(evm), bit_errors=errors, bits=bits,
            sampled_board_rail_w=stats(rail_power), sampled_host_gpu_w=stats(gpu_power),
            sampled_interval_board_rail_j_per_record=stats(rail_energy),
            sampled_interval_host_gpu_j_per_record=stats(gpu_energy))
    args.out.write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    main()
