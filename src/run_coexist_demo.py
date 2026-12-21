#!/usr/bin/env python3
"""Host workflow for a signoff-packaged DPU+OFDM image; never substitutes the old DPU firmware."""
import argparse,hashlib,json,os,re,selectors,shlex,subprocess,sys,time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
REMOTE='/home/xilinx/fpga_class/edge_ai_traffic'
PYNQ='/usr/local/share/pynq-venv/bin/python'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime',type=Path,required=True,help='New signoff-packaged coexist runtime under deployment/')
    p.add_argument('--host',default='100.109.2.34')
    p.add_argument('--records',type=int,default=6);p.add_argument('--snapshots',type=int,default=3)
    p.add_argument('--session-timeout',type=float,default=900)
    p.add_argument('--compatibility-only',action='store_true',help='Stop after the DAC-off board check; do not start the RF session')
    p.add_argument('--compatibility-phase',choices=('load-only','full'),default='full',help='load-only checks PL load/fingerprint; full also executes VART')
    p.add_argument('--compatibility-load-timeout',type=float,default=180,help='Per-process timeout for loading the PL image during the DAC-off gate')
    p.add_argument('--split-load-diagnostics',action='store_true',help='Observe firmware close and AXI width separately before XRT registration')
    p.add_argument('--trace-xrt-load',action='store_true',help='Capture board-side syscalls during the DAC-off load')
    p.add_argument('--run-id',default=datetime.now(ZoneInfo('Asia/Taipei')).strftime('coexist_%Y%m%dT%H%M%S'))
    a=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+',a.run_id) or not re.fullmatch(r'[A-Za-z0-9_.-]+',a.host):p.error('Invalid run ID or host')
    if not 1<=a.records<=65535 or not 1<=a.snapshots<=100 or not 60<=a.session_timeout<=3600:p.error('Invalid workload bounds')
    if not 30<=a.compatibility_load_timeout<=600:p.error('Invalid compatibility load timeout')
    if a.compatibility_phase=='load-only' and not a.compatibility_only:p.error('--compatibility-phase load-only requires --compatibility-only')
    runtime=a.runtime.resolve();relative=runtime.relative_to((ROOT/'deployment').resolve())
    features=json.loads((runtime/'features.json').read_text())
    if (runtime/'INCOMPLETE_DO_NOT_DEPLOY').exists() or not features.get('dpu_coexist',{}).get('reuse_loaded_overlay_supported'):raise RuntimeError('Complete signoff-packaged coexist runtime required')
    manifest=json.loads((runtime/'manifest.json').read_text())
    provenance=json.loads((runtime/'coexist_provenance.json').read_text())
    if provenance.get('overlay_sha256')!=manifest:raise RuntimeError('Package provenance mismatch')
    for name in ('lab7.bit','lab7.hwh','lab7.xclbin'):
        if hashlib.sha256((runtime/'overlay'/name).read_bytes()).hexdigest()!=manifest.get(name):raise RuntimeError('Package checksum mismatch: '+name)
    out=ROOT/'results'/a.run_id;out.mkdir(exist_ok=False)
    target='xilinx@'+a.host;remote_out=REMOTE+'/results/'+a.run_id
    remote_runtime=REMOTE+'/deployment/'+relative.as_posix();compat=remote_out+'_compatibility'
    ssh_base=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=8']
    transport=shlex.join(ssh_base)
    def ssh(args,log=None,timeout=None,stream=False):
        command=ssh_base+[target,shlex.join(args)]
        if log:
            with (out/log).open('x') as f:
                if not stream:
                    return subprocess.run(command,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=timeout)
                process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
                selector=selectors.DefaultSelector();selector.register(process.stdout,selectors.EVENT_READ)
                deadline=None if timeout is None else time.monotonic()+timeout
                try:
                    while True:
                        remaining=30 if deadline is None else deadline-time.monotonic()
                        if remaining<=0:
                            process.terminate()
                            try:process.wait(timeout=10)
                            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=10)
                            raise TimeoutError('SSH step timed out: '+log)
                        events=selector.select(min(0.5,remaining))
                        if events:
                            chunk=os.read(process.stdout.fileno(),65536)
                            if not chunk:break
                            f.write(chunk.decode('utf-8',errors='replace'));f.flush()
                            sys.stdout.write(chunk.decode('utf-8',errors='replace'));sys.stdout.flush()
                        elif process.poll() is not None:
                            continue
                    result=process.wait(timeout=10)
                finally:
                    selector.close()
                    if process.poll() is None:
                        process.terminate()
                        try:process.wait(timeout=5)
                        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
                if result:raise subprocess.CalledProcessError(result,command)
                return result
        return subprocess.run(command,check=True,timeout=timeout)
    def sync(source,destination):
        subprocess.run(['rsync','-a','-e',transport,source,destination],check=True,timeout=180)
    process=None;prepared=False;failure=None;started_session=False
    compatibility_attempted=False;compatibility_fetched=False
    try:
        ssh(['mkdir','-p',REMOTE+'/src',remote_runtime,REMOTE+'/inputs'])
        sync(str(ROOT/'src')+'/',target+':'+REMOTE+'/src/')
        sync(str(runtime)+'/',target+':'+remote_runtime+'/')
        print('Checking exact coexist package with DAC off (phase: '+a.compatibility_phase+')',flush=True)
        remote_limit='300s' if a.compatibility_phase=='load-only' else '585s'
        host_limit=330 if a.compatibility_phase=='load-only' else 615
        compatibility_attempted=True
        load_env=['LAB7_SPLIT_LOAD_DIAGNOSTICS=1'] if a.split_load_diagnostics else []
        trace_args=['--trace-load'] if a.trace_xrt_load else []
        ssh(['sudo','-n','timeout','--signal=TERM','--kill-after=15',remote_limit,
          'env','BOARD=RFSoC4x2','XILINX_XRT=/usr',*load_env,PYNQ,REMOTE+'/src/run_coexist_dpu_check.py',
          '--runtime',remote_runtime,'--out',compat,'--repeats','6','--phase',a.compatibility_phase,
          '--load-timeout',str(a.compatibility_load_timeout),*trace_args],
          'compatibility.log',timeout=host_limit,stream=True)
        sync(target+':'+compat+'/',str(out/'compatibility')+'/')
        compatibility_fetched=True
        proof=json.loads((out/'compatibility/summary.json').read_text())
        checks=['load_passed','dac_off','global_reference_firmware_unchanged','passed']
        if a.compatibility_phase=='full':checks+=['dpu_process_completed','pl_state_preserved_across_vart']
        if proof.get('manifest')!=manifest or not all(proof.get(k) for k in checks):raise RuntimeError('DAC-off package compatibility checks failed')
        if a.compatibility_only:
            print(json.dumps({'compatibility_only':True,'phase':a.compatibility_phase,'proof':proof},indent=2),flush=True)
            return
        args=['sudo','-n','env','BOARD=RFSoC4x2','XILINX_XRT=/usr',PYNQ,REMOTE+'/src/run_coexist_session.py',
          '--runtime',remote_runtime,'--compatibility',compat+'/summary.json','--out',remote_out,
          '--repeats',str(a.records),'--snapshots',str(a.snapshots),'--timeout',str(a.session_timeout)]
        process=subprocess.Popen(ssh_base+[target,shlex.join(args)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        started_session=True;deadline=time.monotonic()+a.session_timeout+420
        selector=selectors.DefaultSelector();selector.register(process.stdout,selectors.EVENT_READ);pending=b''
        with (out/'session.log').open('xb') as log:
            while True:
                if time.monotonic()>deadline:raise TimeoutError('Board session response deadline exceeded')
                if not selector.select(timeout=1):continue
                chunk=os.read(process.stdout.fileno(),65536)
                if not chunk:break
                log.write(chunk);log.flush();pending+=chunk
                while b'\n' in pending:
                    line,pending=pending.split(b'\n',1)
                    try:event=json.loads(line)
                    except (ValueError,UnicodeDecodeError):continue
                    if not isinstance(event,dict) or event.get('event')!='preflight_required':continue
                    if prepared:raise RuntimeError('Unexpected repeated preflight request')
                    if event.get('fresh_observations')!=remote_out+'/dpu/observations.json' or event.get('upload_prepared_observations_atomically_to')!=remote_out+'/tx_records.json':raise RuntimeError('Unexpected board session paths')
                    (out/'dpu').mkdir(exist_ok=True)
                    sync(target+':'+remote_out+'/dpu/observations.json',str(out/'dpu/observations.json'))
                    sync(target+':'+remote_out+'/dpu/benchmark.json',str(out/'dpu/benchmark.json'))
                    raw=(out/'dpu/observations.json').read_bytes()
                    (out/'input_origin.json').write_text(json.dumps({'mode':'fresh_board_dpu_inference_retained_runner',
                      'observations_sha256':hashlib.sha256(raw).hexdigest(),'runner_pid':event['runner_pid']},indent=2)+'\n')
                    print('Preparing fresh detections with bit-accurate IFFT checks; DPU Runner remains active',flush=True)
                    subprocess.run([str(ROOT/'.venv/bin/python'),str(ROOT/'src/prepare_tx_records.py'),
                      str(out/'dpu/observations.json'),'--out',str(out/'tx_observations.json'),'--whitening'],check=True,timeout=180)
                    temporary=REMOTE+'/inputs/'+a.run_id+'_prepared.json'
                    sync(str(out/'tx_observations.json'),target+':'+temporary)
                    ssh(['sudo','-n','mv',temporary,remote_out+'/tx_records.json'],timeout=30)
                    prepared=True
                    print('Running RF with the retained active DPU Runner',flush=True)
        selector.close();process.wait(timeout=30)
        if process.returncode or not prepared:raise RuntimeError('Board coexist session failed; inspect session.log')
    except BaseException as e:
        failure=e
        (out/'error.txt').write_text(type(e).__name__+': '+str(e)+'\n')
        if started_session and process is not None and process.poll() is None:
            try:ssh(['sudo','-n','touch',remote_out+'/cancel'],timeout=20)
            except Exception as cancel_error:(out/'cancellation_error.txt').write_text(repr(cancel_error)+'\n')
            try:process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:process.wait(timeout=15)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=15)
    finally:
        if compatibility_attempted and not compatibility_fetched:
            try:
                (out/'compatibility').mkdir(exist_ok=True)
                sync(target+':'+compat+'/',str(out/'compatibility')+'/')
                compatibility_fetched=True
            except Exception as fetch_error:
                (out/'compatibility_fetch_error.txt').write_text(repr(fetch_error)+'\n')
        if started_session:
            try:sync(target+':'+remote_out+'/',str(out)+'/')
            except Exception as fetch_error:
                (out/'fetch_error.txt').write_text(repr(fetch_error)+'\n')
                if failure is None:failure=fetch_error
    if failure is not None:raise failure
    state=json.loads((out/'session_summary.json').read_text())
    if not state.get('completed') or state.get('manifest')!=manifest:raise RuntimeError('Board session invariants or exact package identity did not pass')
    overlap=json.loads((out/'overlap.json').read_text())
    if not overlap.get('application_capture_overlap_observed'):raise RuntimeError('No actual application capture and VART overlap')
    cache=ROOT/'.cache/matplotlib';cache.mkdir(parents=True,exist_ok=True)
    subprocess.run([str(ROOT/'.venv/bin/python'),str(runtime/'analyze.py'),str(out/'rf/reference_capture.csv'),
      '--out',str(out/'rf/reference_metrics')],check=True,env=dict(os.environ,MPLCONFIGDIR=str(cache)))
    from export_received_records import export
    from analyze_application_rf import analyze
    from render_receiver_report import render
    from verify_serialization import verify
    from summarize_demo import summarize
    export(out/'rf');analyze(out/'rf')
    render(out/'rf/received_records.json',out/'receiver_display')
    verify(out/'dpu/observations.json',out/'rf/received_records.json',ROOT/'images',out/'serialization_verification.json')
    report=summarize(out)
    report['scope']='Single-board antenna loopback with active same-image DPU; not an independent RF receiver or continuous PER benchmark'
    (out/'coexist_demo_summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2),flush=True)
    if not report['passed']:raise RuntimeError('Coexist demo quality checks failed; evidence retained')

if __name__=='__main__':main()
