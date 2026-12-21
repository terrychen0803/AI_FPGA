#!/usr/bin/env python3
"""Host one-command sequential DPU -> actual OFDM RF -> received records demo."""
import argparse,subprocess,shlex,json,sys,re,os,hashlib
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
REMOTE='/home/xilinx/fpga_class/edge_ai_traffic'
PYTHON='/usr/local/share/pynq-venv/bin/python'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--host',default='100.109.2.34');p.add_argument('--records',type=int,default=6);p.add_argument('--snapshots',type=int,default=3)
    p.add_argument('--replay-observations',type=Path,help='Replay retained model observations; explicitly not fresh inference');p.add_argument('--fft-advance',type=int);p.add_argument('--whitening',action='store_true',help='Public fixed PRBS7 data whitening before QAM');p.add_argument('--run-id',default=datetime.now(ZoneInfo('Asia/Taipei')).strftime('demo_%Y%m%dT%H%M%S'));a=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+',a.run_id) or not 1<=a.records<=65535:raise ValueError('Invalid run id/record count')
    if a.fft_advance is not None and not -60<=a.fft_advance<=60:raise ValueError('Invalid FFT advance')
    runtime=ROOT/'deployment/ofdm_payload'
    if not (runtime/'overlay/lab7.bit').is_file():raise RuntimeError('Timing-passing payload overlay must be packaged first')
    out=ROOT/'results'/a.run_id;out.mkdir(exist_ok=False)
    target='xilinx@'+a.host;remote_out=REMOTE+'/results/'+a.run_id
    def ssh(args,log=None):
        command=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=8',target,shlex.join(args)]
        if log:
            with (out/log).open('x') as f:subprocess.run(command,stdout=f,stderr=subprocess.STDOUT,check=True)
        else:subprocess.run(command,check=True)
    try:
        if a.replay_observations:
            raw=a.replay_observations.read_bytes();records=json.loads(raw)
            if len(records)<a.records:raise ValueError('Replay source contains fewer records than requested')
            (out/'dpu').mkdir();(out/'dpu/observations.json').write_text(json.dumps(records[:a.records],indent=2)+'\n')
            origin={'mode':'replay_of_retained_model_observations_no_new_inference','source':str(a.replay_observations.resolve()),'source_sha256':hashlib.sha256(raw).hexdigest()}
            print('Stage1: replay retained model observations (no new inference)',flush=True)
        else:
            print('Stage1: real YOLO26 DPU inference',flush=True)
            ssh(['sudo','-n','env','BOARD=RFSoC4x2','XILINX_XRT=/usr',PYTHON,REMOTE+'/src/run_dpu_application.py','--out',remote_out+'/dpu','--repeats',str(a.records)],'dpu.log')
            subprocess.run(['rsync','-a',target+':'+remote_out+'/dpu/',str(out/'dpu')+'/'],check=True)
            origin={'mode':'fresh_board_dpu_inference'}
        (out/'input_origin.json').write_text(json.dumps(origin,indent=2)+'\n')
        print('Stage2: bit-accurate transmit headroom preflight',flush=True)
        subprocess.run([str(ROOT/'.venv/bin/python'),str(ROOT/'src/prepare_tx_records.py'),str(out/'dpu/observations.json'),'--out',str(out/'tx_observations.json')]+(['--whitening'] if a.whitening else []),check=True)
        ssh(['mkdir','-p',REMOTE+'/inputs'])
        tx_path=REMOTE+'/inputs/'+a.run_id+'.json'
        subprocess.run(['rsync','-a',str(out/'tx_observations.json'),target+':'+tx_path],check=True)
        print('Stage3: actual RF application payload, pilot-only RX alignment',flush=True)
        try:
            ssh(['sudo','-n','env','BOARD=RFSoC4x2','XILINX_XRT=/usr',PYTHON,REMOTE+'/src/run_payload_rf.py',
                '--runtime',REMOTE+'/deployment/ofdm_payload','--observations',tx_path,'--out',remote_out+'/rf',
                '--limit',str(a.records),'--snapshots',str(a.snapshots)]+(['--fft-advance',str(a.fft_advance)] if a.fft_advance is not None else []),'rf.log')
        finally:
            subprocess.run(['rsync','-a',target+':'+remote_out+'/rf/',str(out/'rf')+'/'],check=True)
        cache=ROOT/'.cache/matplotlib';cache.mkdir(parents=True,exist_ok=True)
        analysis_env=dict(os.environ,MPLCONFIGDIR=str(cache))
        subprocess.run([str(ROOT/'.venv/bin/python'),str(runtime/'analyze.py'),str(out/'rf/reference_capture.csv'),'--out',str(out/'rf/reference_metrics')],check=True,env=analysis_env)
        from export_received_records import export
        from analyze_application_rf import analyze
        from render_receiver_report import render
        export(out/'rf');analyze(out/'rf')
        render(out/'rf/received_records.json',out/'receiver_display')
        from verify_serialization import verify
        verify(out/'dpu/observations.json',out/'rf/received_records.json',ROOT/'images',out/'serialization_verification.json')
        from summarize_demo import summarize
        report=summarize(out);passed=report['passed']
        print(json.dumps(report,indent=2),flush=True)
        if not passed:raise RuntimeError('Demo did not pass all gates; evidence retained')
    except Exception as e:
        (out/'error.txt').write_text(repr(e)+'\n');raise
if __name__=='__main__':main()
