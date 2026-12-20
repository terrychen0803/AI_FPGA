"""Actual YOLO observation payload over RF; always stop DAC, no TX-label receiver alignment."""
import os,sys,argparse,json,time,csv,fcntl,struct,hashlib,math
from pathlib import Path
import numpy as np
from payload import decode
from decode_ofdm import decode_snapshot
from whitening import whiten,MODE

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--runtime',required=True);p.add_argument('--observations',required=True)
    p.add_argument('--out',required=True);p.add_argument('--limit',type=int,default=100);p.add_argument('--snapshots',type=int,default=3);p.add_argument('--reuse-overlay',action='store_true',help='Reuse verified coexist bitstream, never redownload during live DPU context');p.add_argument('--fft-advance',type=int,help='Fixed -60..60 window for controlled comparisons; skips automatic calibration');p.add_argument('--mapping-only',action='store_true',help='Explicit raw mapping test, not application CRC delivery')
    p.add_argument('--hardware-lock-fd',type=int,help='Inherited lock descriptor from the board coexist controller')
    p.add_argument('--stop-file',type=Path,help='Graceful stop before the next payload; RF is closed in finally')
    p.add_argument('--reference-retries',type=int,choices=(0,1,2),default=0,help='Repeat the qualification capture with RF left on; preserve failed captures')
    p.add_argument('--live-link-gate',action='store_true',help='Live display: qualify acquisition by EVM and pilot lock, preserve reference BER; payload CRC still mandatory')
    a=p.parse_args()
    runtime=Path(a.runtime).resolve();sys.path.insert(0,str(runtime))
    import lab7
    from timing_calibration import SnapshotReader,calibrate
    from analyze import analyze_frame
    from pynq import MMIO
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    features=json.loads((runtime/'features.json').read_text())
    if features.get('application_payload',{}).get('enabled_bit')!=12:raise RuntimeError('Application-capable overlay required')
    if a.reuse_overlay and not features.get('dpu_coexist',{}).get('reuse_loaded_overlay_supported'):raise RuntimeError('Runtime does not support safe overlay reuse')
    if a.hardware_lock_fd is None:
        lock=open('/tmp/lab7-sd.lock','w')
    else:
        inherited=os.fstat(a.hardware_lock_fd);expected=os.stat('/tmp/lab7-sd.lock')
        if (inherited.st_dev,inherited.st_ino)!=(expected.st_dev,expected.st_ino):raise RuntimeError('Inherited descriptor is not the hardware lock')
        lock=os.fdopen(os.dup(a.hardware_lock_fd),'a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    observations=json.loads(Path(a.observations).read_text())[:a.limit]
    if not observations:raise ValueError('No genuine model observations')
    modes={o['ofdm_preflight'].get('whitening','none') for o in observations}
    if len(modes)!=1 or not modes<={'none',MODE}:raise ValueError('Mixed or unsupported whitening modes')
    whitening=next(iter(modes))==MODE
    results=[]
    boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    def activity(event,**details):
        with (out/'rf_activity.jsonl').open('a') as log:
            log.write(json.dumps({'event':event,'monotonic_ns':time.monotonic_ns(),
                'pid':os.getpid(),'boot_id':boot_id,**details})+'\n')
    try:
        lab7.init(argparse.Namespace(tx_mhz=500.,rx_mhz=-500.,autotune=a.fft_advance is None,known_payload=True,reuse_loaded_overlay=a.reuse_overlay))
        activity('rf_initialized',reuse_overlay=a.reuse_overlay)
        state=json.loads(lab7.STATE.read_text());reader=SnapshotReader();control=MMIO(0xA0000000,0x2000)
        if a.fft_advance is not None:
            reader.set_advance(a.fft_advance,True,settle=.1)
            state['fft_window_advance']=a.fft_advance
            state['window_selection']='manual_fixed_for_controlled_comparison'
            lab7.STATE.write_text(json.dumps(state))
            print(json.dumps({'fixed_fft_window_advance':a.fft_advance}),flush=True)
        # Revalidate known-reference PHY quality on the NEW hardware before application mode.
        for attempt in range(a.reference_retries+1):
            reference_scores=[]
            with (out/'reference_capture.csv').open('x',newline='') as f:
                writer=csv.writer(f);writer.writerow(['frame','sample','i','q'])
                for frame in range(100):
                    if a.stop_file and a.stop_file.exists():
                        (out/'summary.json').write_text(json.dumps({'requested_records':len(observations),
                            'successful_records':0,'all_records_received':False,'transmitted_records':0,
                            'stopped':True,'manifest':json.loads((runtime/'manifest.json').read_text()),
                            'calibration_state':state},indent=2)+'\n')
                        return
                    began=time.monotonic_ns()
                    z=reader.capture()
                    activity('reference_capture',frame=frame,attempt=attempt+1,begin_monotonic_ns=began)
                    score,_,_=analyze_frame(z);reference_scores.append(score)
                    for n,v in enumerate(z):writer.writerow([frame,n,int(v.real),int(v.imag)])
            (out/'reference_capture.config.json').write_text(json.dumps({
                'known_payload':True,'sample_rate_hz':600000,'fft_window_advance':state['fft_window_advance'],
                'tx_gain':1,'rx_cic_digital_gain':128,'calibration_qualified':state.get('window_selection','automatic_calibration')=='automatic_calibration','window_selection':state.get('window_selection','automatic_calibration'),
                'manifest':json.loads((runtime/'manifest.json').read_text())},indent=2)+'\n')
            reference_evm=100*math.sqrt(sum(r['error_power'] for r in reference_scores)/sum(r['reference_power'] for r in reference_scores))
            reference_errors=sum(r['bit_errors'] for r in reference_scores)
            lock_passed=reference_evm<=12.5 and max(r['pilot_alignment_nmse'] for r in reference_scores)<.1
            benchmark_passed=lock_passed and reference_errors==0
            gate={'passed':lock_passed if a.live_link_gate else benchmark_passed,
              'benchmark_passed':benchmark_passed,'mode':'live_acquisition' if a.live_link_gate else 'strict_benchmark',
              'rms_evm_percent':reference_evm,'bit_errors':reference_errors,'bits':sum(r['bits'] for r in reference_scores),
              'criteria':'Reference EVM<=12.5%, pilot NMSE<0.1; reference BER reported; payload CRC/bytes checked separately' if a.live_link_gate else 'Reference EVM<=12.5%, zero observed reference bit errors, pilot NMSE<0.1',
              'fft_window_advance':state['fft_window_advance'],'application_records_sent_at_gate_check':0,'attempt':attempt+1}
            (out/'reference_gate.json').write_text(json.dumps(gate,indent=2)+'\n')
            print(json.dumps({'reference_gate':gate}),flush=True)
            if gate['passed']:
                break
            if attempt < a.reference_retries:
                failed=out/f'reference_attempt_{attempt+1:02d}'
                failed.mkdir()
                for filename in ('reference_capture.csv','reference_capture.config.json','reference_gate.json'):
                    (out/filename).rename(failed/filename)
                activity('reference_retry',attempt=attempt+2,rf_reinitialized=False)
                if reference_evm>12.5 or max(r['pilot_alignment_nmse'] for r in reference_scores)>=.1:
                    result=calibrate(reader,failed/'recalibration',known=True)
                    state['fft_window_advance']=result['selected_advance']
                    state['window_selection']='automatic_calibration'
                    lab7.STATE.write_text(json.dumps(state))

        if not gate['passed']:raise RuntimeError('Reference PHY gate failed before application transmission')
        idle_deadline=time.monotonic()+2
        while True:
            requested=control.read(20);acknowledged=control.read(24)
            if requested==acknowledged and requested==control.read(20):break
            if time.monotonic()>idle_deadline:raise RuntimeError('Prior TX commit is still pending; refusing generation reuse')
            time.sleep(.001)
        first_generation=(acknowledged+1)&0xffffffff
        for index,observation in enumerate(observations):
            if a.stop_file and a.stop_file.exists():
                break
            generation=(first_generation+index)&0xffffffff
            data=bytes.fromhex(observation['payload_hex'])
            if len(data)!=16:raise ValueError('Record must be16 bytes')
            expected={'sequence':observation['sequence']} if a.mapping_only else decode(data)
            preflight=observation['ofdm_preflight'];shift=int(preflight['selected_shift'])
            if shift not in (0,1,2) or preflight['payload_sha256']!=hashlib.sha256(data).hexdigest():
                raise RuntimeError('Missing or mismatched IFFT headroom preflight')
            wire=whiten(data) if whitening else data
            if preflight.get('wire_payload_hex',data.hex())!=wire.hex():raise RuntimeError('Wire bytes do not match preflight')
            control.write(0,(control.read(0)&~(3<<13))|(shift<<13))
            for i,word in enumerate(struct.unpack('>4I',wire)):control.write(4+4*i,word)
            control.write(20,generation)
            deadline=time.monotonic()+2
            while control.read(24)!=generation:
                if time.monotonic()>deadline:raise RuntimeError('TX payload acknowledgement timeout')
                time.sleep(.001)
            word=control.read(0);control.write(0,word|(1<<12));time.sleep(.01)
            activity('application_record_active',generation=generation,sequence=expected['sequence'])
            captures=[];received=[];errors=[]
            csv_path=out/f'record_{generation:04d}.csv'
            with csv_path.open('x',newline='') as f:
                writer=csv.writer(f);writer.writerow(['frame','sample','i','q'])
                for frame in range(a.snapshots):
                    began=time.monotonic_ns()
                    z=reader.capture()
                    activity('application_capture',generation=generation,frame=frame,begin_monotonic_ns=began)
                    for i,v in enumerate(z):writer.writerow([frame,i,int(v.real),int(v.imag)])
                    try:
                        decoded=decode_snapshot(z,whitening=whitening);captures.append(decoded)
                        received.extend(r for r in decoded['raw_records' if a.mapping_only else 'records'] if r['payload_hex']==data.hex())
                    except ValueError as e:errors.append(str(e))
            result={'generation':generation,'sequence':expected['sequence'],'expected_payload_hex':data.hex(),'model_observation':observation,
                'matched_rf_records':len(received),'success':bool(received),'snapshots':captures,'decode_errors':errors,
                'expected_used_only_for_verification':True,'record_kind':'raw_mapping_vector' if a.mapping_only else 'application_crc_record'}
            results.append(result)
            (out/'records.json').write_text(json.dumps(results,indent=2)+'\n')
            print(json.dumps({'generation':generation,'sequence':expected['sequence'],'matched_rf_records':len(received),'success':bool(received)}),flush=True)
        report={'requested_records':len(observations),'successful_records':sum(r['success'] for r in results),'all_records_received':len(results)==len(observations) and all(r['success'] for r in results),
            'transmitted_records':len(results),'stopped':len(results)<len(observations) and bool(a.stop_file and a.stop_file.exists()),
            'calibration_state':state,'manifest':json.loads((runtime/'manifest.json').read_text()),
            'whitening':MODE if whitening else 'none',
            'test_mode':'raw_mapping_only_no_application_crc' if a.mapping_only else 'application_crc',
            'receiver':'Pilot-only blind alignment and QAM hard decision; CRC16; expected bytes used after demapping only',
            'rf':'500MHz DAC B antenna to ADC C; actual frozen PL EQ snapshots',
            'scope':'Single-board RF loopback, controlled repeated records; not continuous packet error rate or independent remote receiver'}
        (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    finally:
        lab7.stop()
        activity('rf_stopped')
        status=lab7.rfdc(lab7.overlay()).IPStatus
        (out/'final_rf_status.json').write_text(json.dumps(status,indent=2)+'\n')
if __name__=='__main__':main()
