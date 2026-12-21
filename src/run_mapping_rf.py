"""Host controlled raw mapping tests. No model inference or application-CRC claim."""
import argparse,subprocess,shlex,json,os
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
REMOTE='/home/xilinx/fpga_class/edge_ai_traffic'

def main():
    p=argparse.ArgumentParser();p.add_argument('--whitening',action='store_true');p.add_argument('--host',default='100.109.2.34');p.add_argument('--run-id',default=datetime.now(ZoneInfo('Asia/Taipei')).strftime('mapping_%Y%m%dT%H%M%S'));a=p.parse_args()
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]+',a.run_id):raise ValueError('Invalid run id')
    out=ROOT/'results'/a.run_id;out.mkdir(exist_ok=False)
    vectors=[('all_zero',bytes(16)),('all_one',bytes([255])*16),('alternating',bytes([0xaa,0x55])*8),('incrementing',bytes(range(16)))]
    records=[{'sequence':i,'vector_name':n,'payload_hex':v.hex(),'source':'Controlled raw16-byte mapping vector; not model inference or application CRC frame'} for i,(n,v) in enumerate(vectors)]
    (out/'vectors.json').write_text(json.dumps(records,indent=2)+'\n')
    subprocess.run([str(ROOT/'.venv/bin/python'),str(ROOT/'src/prepare_tx_records.py'),str(out/'vectors.json'),'--mapping-only','--out',str(out/'tx_vectors.json')]+(['--whitening'] if a.whitening else []),check=True)
    target='xilinx@'+a.host;remote_input=REMOTE+'/inputs/'+a.run_id+'.json';remote_out=REMOTE+'/results/'+a.run_id+'/rf'
    def ssh(args,**kwargs):return subprocess.run(['ssh','-o','BatchMode=yes',target,shlex.join(args)],check=True,**kwargs)
    ssh(['mkdir','-p',REMOTE+'/inputs'])
    subprocess.run(['rsync','-a',str(out/'tx_vectors.json'),target+':'+remote_input],check=True)
    with (out/'rf.log').open('x') as f:
        ssh(['sudo','-n','env','BOARD=RFSoC4x2','XILINX_XRT=/usr','/usr/local/share/pynq-venv/bin/python',REMOTE+'/src/run_payload_rf.py',
          '--runtime',REMOTE+'/deployment/ofdm_payload','--observations',remote_input,'--out',remote_out,'--limit','4','--snapshots','3','--mapping-only'],stdout=f,stderr=subprocess.STDOUT)
    subprocess.run(['rsync','-a',target+':'+remote_out+'/',str(out/'rf')+'/'],check=True)
    from analyze_application_rf import analyze
    metrics=analyze(out/'rf')
    result=json.loads((out/'rf/summary.json').read_text());status=json.loads((out/'rf/final_rf_status.json').read_text())
    dac_off=all(status['DACTileStatus'][i]['PowerUpState']==0 for i in [0,2])
    summary={'passed':result['all_records_received'] and dac_off,'vectors':4,'matched_vectors':result['successful_records'],
      'dac_off':dac_off,'mapping_evm_percent':metrics['rms_evm_percent'],'mapping_bit_errors':metrics['bit_errors'],'mapping_bits':metrics['bits'],
      'scope':'Raw mapping only; controlled repeated vectors; exact received bytes and padding checked; no application CRC/frame semantics claimed'}
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
    if not summary['passed']:raise SystemExit(1)
if __name__=='__main__':main()
