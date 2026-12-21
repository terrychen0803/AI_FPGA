"""Board controller: one overlay load, retained active DPU Runner, then RF with the same hardware lock.

Requires a successful DAC-off compatibility result for this exact package first.
After the `preflight_required` JSON notification, the host prepares the saved fresh
observations with prepare_tx_records.py and atomically uploads tx_records.json.
No RF is enabled before that upload and all preceding compatibility checks.
"""
import argparse,fcntl,hashlib,json,os,signal,subprocess,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PYNQ='/usr/local/share/pynq-venv/bin/python'
AI=str(ROOT.parent/'edge_ai_traffic_venv/bin/python')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def terminate(process):
    if process is None:return None
    if process.poll() is None:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=10)
    return process.returncode

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime',type=Path,required=True)
    p.add_argument('--compatibility',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--repeats',type=int,default=6)
    p.add_argument('--snapshots',type=int,default=3)
    p.add_argument('--timeout',type=float,default=900)
    a=p.parse_args();runtime=a.runtime.resolve();out=a.out.resolve()
    if not 1<=a.repeats<=65535 or not 1<=a.snapshots<=100 or not 60<=a.timeout<=3600:p.error('Invalid workload bounds')
    features=json.loads((runtime/'features.json').read_text());coexist=features.get('dpu_coexist',{})
    if (runtime/'INCOMPLETE_DO_NOT_DEPLOY').exists() or not coexist.get('reuse_loaded_overlay_supported'):raise RuntimeError('Complete coexist package with overlay reuse required')
    manifest=json.loads((runtime/'manifest.json').read_text())
    for name in ('lab7.bit','lab7.hwh','lab7.xclbin'):
        if manifest.get(name)!=sha(runtime/'overlay'/name):raise RuntimeError('Package checksum mismatch: '+name)
    proof=json.loads(a.compatibility.read_text())
    if proof.get('manifest')!=manifest or any(not proof.get(k) for k in ('dpu_process_completed','global_reference_firmware_unchanged','dac_off','pl_state_preserved_across_vart')):raise RuntimeError('Successful DAC-off compatibility proof for this exact package required')
    if int(proof.get('physical_fingerprint','0'),0)!=int(coexist['expected_fingerprint'],0):raise RuntimeError('Compatibility fingerprint mismatch')
    lock=open('/tmp/lab7-sd.lock','w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    out.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,BOARD='RFSoC4x2',XILINX_XRT='/usr')
    env.pop('LD_LIBRARY_PATH',None);env.pop('XLNX_VART_FIRMWARE',None)
    global_files=[Path('/etc/vart.conf'),Path('/usr/lib/dpu.xclbin')]
    before={str(x):sha(x) if x.exists() else None for x in global_files}
    ready=out/'runner_ready.json';stop=out/'runner_stop';prepared=out/'tx_records.json'
    worker=None;rf_process=None;worker_log=None;rf_log=None
    report={'completed':False,'manifest':manifest,'scope':'Fresh DPU observations, host preflight, retained Runner plus RF; successful overlap and RF quality require their separate reports'}
    expected_fp=int(coexist['expected_fingerprint'],0);base=int(coexist['control_base'],0)
    load=f'''import json,sys
sys.path.insert(0,{str(ROOT/'src')!r})
from pynq_coexist_loader import load_coexist_overlay
state=load_coexist_overlay({str(runtime/'overlay/lab7.bit')!r},{base},{expected_fp})
print(json.dumps(state,sort_keys=True),flush=True)
'''
    inspect=f'''from pynq import PL,Overlay,MMIO
from pathlib import Path
import xrfdc,json
if Path(PL.bitfile_name).resolve()!=Path({str(runtime/'overlay/lab7.bit')!r}).resolve():raise RuntimeError('Overlay was replaced')
o=Overlay(PL.bitfile_name,download=False)
marker=MMIO(0xA0000000,0x2000).read(0x100)
if marker!=0x434f4558:raise RuntimeError('Runner initialization reset or replaced PL state')
print(json.dumps({{'marker':marker,'bitfile':PL.bitfile_name}}))
'''
    shutdown=f'''import json,sys
sys.path.insert(0,{str(ROOT/'src')!r})
import xrfdc
from pynq import PL,Overlay
from pynq_coexist_loader import resolve_rfdc,power_down_all_dacs
o=Overlay(PL.bitfile_name,download=False)
rf,name=resolve_rfdc(o)
states=power_down_all_dacs(rf,"coexist_session_cleanup")
print(json.dumps({{"rfdc_ip":name,"dac_power_up_states":states}},sort_keys=True),flush=True)
'''
    def pynq_step(code,name):
        result=subprocess.run([PYNQ,'-c',code],env=env,capture_output=True,text=True,timeout=180)
        (out/name).write_text(result.stdout+result.stderr)
        if result.returncode:raise RuntimeError('PYNQ step failed: '+name)
        return json.loads(result.stdout.splitlines()[-1])
    started=time.monotonic()
    def check_worker():
        if (out/'cancel').exists():raise RuntimeError('Host requested session cancellation')
        if worker.poll() is not None:raise RuntimeError('Retained DPU worker exited before RF completion')
        if time.monotonic()-started>a.timeout:raise TimeoutError('Coexist session timeout')
    def interrupted(signum,frame):raise RuntimeError('Controller interrupted by signal '+str(signum))
    for signum in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):signal.signal(signum,interrupted)
    try:
        report['initial_state']=pynq_step(load,'overlay_load.log')
        legacy=Path('/home/xilinx/fpga_class/edge_ai_xrt213_build/runtime_src/core')
        child=dict(env,LD_LIBRARY_PATH=str(legacy/'edge/user')+':'+str(legacy/'common'),
          XLNX_VART_FIRMWARE=str(runtime/'overlay/lab7.xclbin'),XLNX_ENABLE_FINGERPRINT_CHECK='1',DEBUG_DPU_RUNNER_DRY_RUN='0')
        for key in list(child):
            if key.endswith('.fingerprint'):child.pop(key)
        command=([AI,str(ROOT/'src/infer_dpu.py'),'--model',str(ROOT/'models/course_compiled/yolo26_person.xmodel'),
          '--manifest',str(ROOT/'models/course_model_manifest.json'),'--images',str(ROOT/'images/bus.jpg')]+
          [str(ROOT/'images'/('traffic_%02d.jpg'%i)) for i in range(1,6)]+[
          '--out',str(out/'dpu'),'--warmup','3','--repeats',str(a.repeats),
          '--keep-alive-ready',str(ready),'--keep-alive-stop',str(stop),'--keep-alive-timeout',str(a.timeout)])
        worker_log=(out/'dpu_process.log').open('x')
        worker=subprocess.Popen(command,env=child,stdout=worker_log,stderr=subprocess.STDOUT)
        while not ready.exists():check_worker();time.sleep(.2)
        identity=json.loads(ready.read_text())
        if identity['pid']!=worker.pid:raise RuntimeError('Runner readiness PID mismatch')
        report['after_runner_initialization']=pynq_step(inspect,'after_runner_initialization.log')
        print(json.dumps({'event':'preflight_required','fresh_observations':str(out/'dpu/observations.json'),
          'upload_prepared_observations_atomically_to':str(prepared),'runner_pid':worker.pid}),flush=True)
        while not prepared.exists():check_worker();time.sleep(.2)
        raw=json.loads((out/'dpu/observations.json').read_text());tx=json.loads(prepared.read_text())
        if len(raw)!=a.repeats or len(tx)!=len(raw) or any((r['sequence'],r['payload_hex'])!=(t['sequence'],t['payload_hex']) for r,t in zip(raw,tx)):raise RuntimeError('Prepared records are not the fresh Runner observations')
        report['fresh_observations_sha256']=sha(out/'dpu/observations.json');report['prepared_records_sha256']=sha(prepared)
        check_worker()
        rf_command=[PYNQ,str(ROOT/'src/run_payload_rf.py'),'--runtime',str(runtime),'--observations',str(prepared),
          '--out',str(out/'rf'),'--limit',str(a.repeats),'--snapshots',str(a.snapshots),'--reuse-overlay','--hardware-lock-fd',str(lock.fileno())]
        rf_log=(out/'rf_process.log').open('x')
        rf_process=subprocess.Popen(rf_command,env=env,stdout=rf_log,stderr=subprocess.STDOUT,pass_fds=(lock.fileno(),))
        while rf_process.poll() is None:check_worker();time.sleep(.2)
        if rf_process.returncode:raise RuntimeError('RF validation failed; inspect RF gate and process log')
        report['rf_delivery']=json.loads((out/'rf/summary.json').read_text())
        report['reference_gate']=json.loads((out/'rf/reference_gate.json').read_text())
        if not report['rf_delivery'].get('all_records_received') or not report['reference_gate'].get('passed'):raise RuntimeError('RF delivery or reference quality gate failed')
        check_worker();report['after_rf']=pynq_step(inspect,'after_rf.log')
        stop.write_text('Requested after RF child completed.\n');worker.wait(timeout=30)
        if worker.returncode:raise RuntimeError('DPU worker failed')
        background=json.loads((out/'dpu/coexist_workload_summary.json').read_text())
        if background['stop_reason']!='requested_stop' or not background['iterations']:raise RuntimeError('Worker did not remain active until requested stop')
        subprocess.run([PYNQ,str(ROOT/'src/verify_coexist_overlap.py'),'--ready',str(ready),
          '--workload',str(out/'dpu/coexist_workload.jsonl'),'--rf-activity',str(out/'rf/rf_activity.jsonl'),
          '--out',str(out/'overlap.json')],env=env,check=True,timeout=60)
        report['completed']=True
    except BaseException as e:
        report['failure']=type(e).__name__+': '+str(e)
        raise
    finally:
        report['rf_process_returncode']=terminate(rf_process)
        stop.write_text('Controller cleanup.\n')
        if worker is not None and worker.poll() is None:
            try:worker.wait(timeout=15)
            except subprocess.TimeoutExpired:terminate(worker)
        report['dpu_process_returncode']=None if worker is None else worker.returncode
        if worker_log:worker_log.close()
        if rf_log:rf_log.close()
        cleanup=subprocess.run([PYNQ,'-c',shutdown],env=env,capture_output=True,text=True,timeout=180)
        (out/'shutdown.log').write_text(cleanup.stdout+cleanup.stderr)
        report['dac_off']=False
        if cleanup.returncode==0:
            report['final_state']=json.loads(cleanup.stdout.splitlines()[-1])
            report['dac_off']=all(x==0 for x in report['final_state']['dac_power_up_states'])
        after={str(x):sha(x) if x.exists() else None for x in global_files}
        report['global_reference_firmware_unchanged']=before==after
        report['global_hashes_before']=before;report['global_hashes_after']=after
        report['completed']=report['completed'] and report['dac_off'] and before==after
        (out/'session_summary.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'event':'session_finished',**report}),flush=True)
        if not report['dac_off'] or before!=after:raise RuntimeError('RF cleanup or global firmware invariant failed')

if __name__=='__main__':main()
