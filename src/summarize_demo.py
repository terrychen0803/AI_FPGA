"""Summarize retained RF evidence without rerunning radio transmission."""
import json,argparse
from pathlib import Path

def summarize(out):
    out=Path(out)
    rf=json.loads((out/'rf/summary.json').read_text())
    quality=json.loads((out/'rf/reference_metrics/metrics.json').read_text())
    status=json.loads((out/'rf/final_rf_status.json').read_text())
    application=json.loads((out/'rf/application_metrics.json').read_text())
    snapshot=json.loads((out/'rf/snapshot_decode_statistics.json').read_text())
    consistency=json.loads((out/'serialization_verification.json').read_text())
    dac_off=all(status['DACTileStatus'][i]['PowerUpState']==0 for i in [0,2])
    report={'passed':rf['all_records_received'] and quality['passes_internal_criteria'] and dac_off and snapshot.get('unexpected_crc_valid_records',0)==0 and consistency['passed'],
      'serialization_and_received_fields_verified':consistency['passed'],
      'application_evm_percent':application['rms_evm_percent'],
      'application_bit_errors':application['bit_errors'],'application_bits':application['bits'],
      'application_ber':application['ber'],
      'snapshot_crc_or_format_failures':snapshot['crc_or_format_failures'],
      'unexpected_crc_valid_records':snapshot.get('unexpected_crc_valid_records',0),
      'gate_scope':'All requested records received exactly; known-reference PHY criteria; no unexpected CRC-valid payloads; DAC off. Does not assert zero application raw BER.',
      'whitening':rf.get('whitening','none'),
      'input_origin':json.loads((out/'input_origin.json').read_text()) if (out/'input_origin.json').exists() else {'mode':'legacy_run_see_original_logs'},
      'integration':'Sequential overlays; not simultaneous DPU+OFDM',
      'records':rf['requested_records'],'successful_rf_records':rf['successful_records'],
      'reference_evm_percent':quality['rms_evm_percent'],
      'reference_bit_errors':quality['totals']['bit_errors'],'reference_bits':quality['totals']['bits'],
      'dac_off':dac_off,
      'source':'Actual YOLO26 DPU observations; receiver uses RF EQ samples and pilot-only alignment; expected bytes compared after demapping',
      'scope':'Single-board controlled repeated-record RF loopback; not continuous packet error rate or an independent remote receiver'}
    if (out/'session_summary.json').exists():
        session=json.loads((out/'session_summary.json').read_text())
        overlap=json.loads((out/'overlap.json').read_text()) if (out/'overlap.json').exists() else {}
        verified=bool(session.get('completed') and session.get('dac_off') and
          session.get('global_reference_firmware_unchanged') and session.get('manifest')==rf.get('manifest') and
          overlap.get('application_capture_overlap_observed'))
        report['coexist_session_verified']=verified
        report['actual_vart_capture_overlap_verified']=bool(overlap.get('application_capture_overlap_observed'))
        report['integration']='Same-image DPU+OFDM with observed VART/RF capture overlap' if verified else 'Same-image coexist validation incomplete or failed'
        report['passed']=report['passed'] and verified
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out');a=p.parse_args()
    result=summarize(a.out);print(json.dumps(result,indent=2))
    if not result['passed']:raise SystemExit(1)
