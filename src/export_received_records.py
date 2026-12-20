"""Export only CRC-valid RF decoded records, with snapshot error statistics."""
import argparse,json,csv
from pathlib import Path
from collections import Counter

def export(rf):
    rf=Path(rf);entries=json.loads((rf/'records.json').read_text())
    counts=Counter({k:0 for k in ['attempted_data_symbols','crc_or_format_failures','crc_valid_records','matched_expected_records','unexpected_crc_valid_records','unlocked_snapshots']});unique={}
    for entry in entries:
        for snapshot in entry['snapshots']:
            counts['attempted_data_symbols']+=snapshot['attempted_data_symbols']
            counts['crc_or_format_failures']+=len(snapshot['failures'])
            for rec in snapshot['records']:
                counts['crc_valid_records']+=1
                # Comparison occurs only after the receiver has independently decoded the payload.
                counts['matched_expected_records' if rec['payload_hex']==entry['expected_payload_hex'] else 'unexpected_crc_valid_records']+=1
                unique[rec['payload_hex']]=rec
        counts['unlocked_snapshots']+=len(entry['decode_errors'])
    rows=list(unique.values())
    (rf/'received_records.json').write_text(json.dumps(rows,indent=2)+'\n')
    report=dict(counts,unique_received_payloads=len(rows),
      scope='Frozen EQ snapshot data symbols only; repeated records, not continuous packet error rate',
      reference='Reference EVM/BER is separately measured on the known-pattern capture')
    (rf/'snapshot_decode_statistics.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('rf');a=p.parse_args();export(a.rf)
