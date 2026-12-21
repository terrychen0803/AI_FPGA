"""Actual YOLO observation payload over RF; always stop DAC, no TX-label receiver alignment."""
import os,sys,argparse,json,time,csv,fcntl,struct,hashlib,math
from pathlib import Path
import numpy as np
from payload import decode
from decode_ofdm import decode_snapshot
from whitening import whiten,MODE

SCAN = tuple(range(-60, 61, 12))
SCAN_EVM_LIMIT = 10.


def scan_window(reader):
    """Find the FFT window after an RF start; the good span (about 64 wide) moves every time.

    Uses pilots and nearest QAM points only. Returns the window and its EVM; the full
    reference check still follows. A high EVM at the best window means this start is poor.
    """
    from timing_calibration import blind_score, longest_run
    scores = {}
    for advance in SCAN:
        reader.set_advance(advance, True, settle=.02)
        score = blind_score(reader.capture())
        scores[advance] = score['dd_evm_percent'] if score['pilot_nmse'] < .1 else 999.
    best = min(scores.values())
    run = longest_run([x for x in SCAN if scores[x] <= max(3., 1.5*best)], 12)
    selected = run[len(run)//2] if run else min(scores, key=scores.get)
    reader.set_advance(selected, True, settle=.1)
    return selected, scores[selected], scores


def main(argv=None, emit=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--runtime',required=True);p.add_argument('--observations',required=True)
    p.add_argument('--out',required=True);p.add_argument('--limit',type=int,default=100);p.add_argument('--snapshots',type=int,default=3);p.add_argument('--reuse-overlay',action='store_true',help='Reuse verified coexist bitstream, never redownload during live DPU context');p.add_argument('--fft-advance',type=int,help='Fixed -60..60 window for controlled comparisons; skips automatic calibration');p.add_argument('--mapping-only',action='store_true',help='Explicit raw mapping test, not application CRC delivery')
    p.add_argument('--hardware-lock-fd',type=int,help='Inherited lock descriptor from the board coexist controller')
    p.add_argument('--scan-window',action='store_true',help='Find the FFT window with a quick scan after the RF start')
    p.add_argument('--allow-restart',action='store_true',help='With --scan-window: give up at once on a poor RF start, the caller starts RF again')
    p.add_argument('--stop-file',type=Path,help='Graceful stop before the next payload; RF is closed in finally')
    p.add_argument('--reference-retries',type=int,choices=(0,1,2),default=0,help='Repeat the qualification capture with RF left on; preserve failed captures')
    p.add_argument('--live-link-gate',action='store_true',help='Live display: qualify acquisition by EVM and pilot lock, preserve reference BER; payload CRC still mandatory')
    p.add_argument("--reference-snapshots", type=int, choices=range(1,101), default=100)
    p.add_argument('--capture-until-match', action='store_true', help='Stop sampling this record once CRC and decoded payload match')
    p.add_argument("--batch-dma", action="store_true", help="Use the TX queue and continuous RX DMA in the batch overlay")
    a=p.parse_args(argv)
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
        if emit and event in ('rf_initialized', 'reference_retry'):
            emit('rf_stage', stage=event, **details)
        with (out/'rf_activity.jsonl').open('a') as log:
            log.write(json.dumps({'event':event,'monotonic_ns':time.monotonic_ns(),
                'pid':os.getpid(),'boot_id':boot_id,**details})+'\n')
    try:
        lab7.init(argparse.Namespace(tx_mhz=500.,rx_mhz=-500.,autotune=a.fft_advance is None and not a.scan_window,known_payload=True,reuse_loaded_overlay=a.reuse_overlay))
        activity('rf_initialized',reuse_overlay=a.reuse_overlay)
        state=json.loads(lab7.STATE.read_text());reader=SnapshotReader();control=MMIO(0xA0000000,0x2000)
        if a.scan_window:
            selected,evm,scores=scan_window(reader)
            activity('window_scan',selected=selected,dd_evm_percent=evm,scores=scores)
            print(json.dumps({'window_scan':scores,'selected':selected}),flush=True)
            if a.allow_restart and evm>SCAN_EVM_LIMIT:
                raise RuntimeError(f'No qualified FFT window: poor RF start, EVM {evm:.1f}%')
            state['fft_window_advance']=selected
            state['window_selection']='quick_scan'
            lab7.STATE.write_text(json.dumps(state))
        elif a.fft_advance is not None:
            reader.set_advance(a.fft_advance,True,settle=.1)
            state['fft_window_advance']=a.fft_advance
            state['window_selection']='manual_fixed_for_controlled_comparison'
            lab7.STATE.write_text(json.dumps(state))
            print(json.dumps({'fixed_fft_window_advance':a.fft_advance}),flush=True)
        # Revalidate known-reference PHY quality on the NEW hardware before application mode.
        for attempt in range(a.reference_retries+1):
            reference_scores=[]
            quick_retry = a.live_link_gate and a.reference_snapshots < 100 and attempt == 1 and a.fft_advance not in (None, 0)
            with (out/'reference_capture.csv').open('x',newline='') as f:
                writer=csv.writer(f);writer.writerow(['frame','sample','i','q'])
                for frame in range(a.reference_snapshots if attempt == 0 or quick_retry else 100):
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
            # A marginal alternate window loses records; recalibrate instead.
            evm_limit=8. if quick_retry else 12.5
            lock_passed=reference_evm<=evm_limit and max(r['pilot_alignment_nmse'] for r in reference_scores)<.1
            benchmark_passed=lock_passed and reference_errors==0
            gate={'passed':lock_passed if a.live_link_gate else benchmark_passed,
              'benchmark_passed':benchmark_passed,'mode':'live_acquisition' if a.live_link_gate else 'strict_benchmark',
              'rms_evm_percent':reference_evm,'bit_errors':reference_errors,'bits':sum(r['bits'] for r in reference_scores),
              'criteria':'Reference EVM<=12.5%, pilot NMSE<0.1; reference BER reported; payload CRC/bytes checked separately' if a.live_link_gate else 'Reference EVM<=12.5%, zero observed reference bit errors, pilot NMSE<0.1',
              'fft_window_advance':state['fft_window_advance'],'application_records_sent_at_gate_check':0,'attempt':attempt+1,'snapshots':len(reference_scores)}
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
                if a.live_link_gate and a.reference_snapshots < 100 and attempt == 0 and a.fft_advance not in (None, 0):
                    alternate = -a.fft_advance
                    reader.set_advance(alternate, True, settle=.1)
                    state['fft_window_advance'] = alternate
                    state['window_selection'] = 'alternate_fft_window'
                    lab7.STATE.write_text(json.dumps(state))
                else:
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
        dma_windows = None
        if a.batch_dma:
            if not features.get('batch_dma'):
                raise RuntimeError('This overlay has no verified batch DMA capability')
            from ofdm_batch_dma import capture_chunk, decode_chunk, QUEUE_MASK
            dma = lab7.overlay().rx_dma
            dma_windows = {}
            planned = {obs['payload_hex']: obs for obs in observations}
            pending = observations
            for attempt in range(3):
                # One queue slot is used by the capture preamble.
                for begin in range(0, len(pending), QUEUE_MASK-1):
                    group = pending[begin:begin+QUEUE_MASK-1]
                    train = []
                    for obs in group:
                        data = bytes.fromhex(obs['payload_hex'])
                        decode(data)
                        proof = obs['ofdm_preflight']
                        wire = whiten(data) if whitening else data
                        shift = int(proof['selected_shift'])
                        if (shift not in (0,1,2) or proof['wire_payload_hex'] != wire.hex()
                                or hashlib.sha256(data).hexdigest() != proof['payload_sha256']):
                            raise RuntimeError('Missing or mismatched batch IFFT preflight')
                        train.append((wire, shift))
                    activity('dma_chunk_begin', records=len(group), attempt=attempt+1)
                    try:
                        captured = capture_chunk(control, dma, train, a.stop_file)
                    except InterruptedError:
                        if not a.stop_file or not a.stop_file.exists():
                            raise
                        break
                    activity('dma_chunk_received', words=len(captured), attempt=attempt+1)
                    np.save(out/f'dma_chunk_{attempt:02d}_{begin:04d}.npy', captured)
                    received = decode_chunk(captured, whitening)
                    unexpected = received.keys() - planned.keys()
                    if unexpected:
                        raise RuntimeError('Unexpected CRC-valid records in RX DMA capture')
                    dma_windows.update(received)
                pending = [obs for obs in observations if obs['payload_hex'] not in dma_windows]
                if not pending or (a.stop_file and a.stop_file.exists()):
                    break
                activity('dma_retry_missing', records=len(pending), attempt=attempt+2)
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
            if dma_windows is None:
                control.write(0,(control.read(0)&~(3<<13))|(shift<<13))
                for i,word in enumerate(struct.unpack('>4I',wire)):control.write(4+4*i,word)
                control.write(20,generation)
                deadline=time.monotonic()+2
                while control.read(24)!=generation:
                    if time.monotonic()>deadline:raise RuntimeError('TX payload acknowledgement timeout')
                    time.sleep(.001)
                word=control.read(0);control.write(0,word|(1<<12));time.sleep(.01)
                activity('application_record_active',generation=generation,sequence=expected['sequence'])
            captures=[];received=[];errors=[];points=[]
            csv_path=out/f'record_{generation:04d}.csv'
            with csv_path.open('x',newline='') as f:
                writer=csv.writer(f);writer.writerow(['frame','sample','i','q'])
                if dma_windows is None:
                    def snapshots():
                        for frame in range(a.snapshots):
                            began=time.monotonic_ns()
                            raw=reader.capture()
                            activity('application_capture',generation=generation,frame=frame,begin_monotonic_ns=began)
                            yield raw, None
                    sample_windows = snapshots()
                else:
                    sample_windows = dma_windows.get(data.hex(), [])
                for frame, (z, decoded) in enumerate(sample_windows):
                    f.write(''.join(f'{frame},{i},{int(v.real)},{int(v.imag)}\r\n' for i,v in enumerate(z.tolist())))
                    try:
                        if decoded is None:
                            decoded=decode_snapshot(z,whitening=whitening)
                        captures.append(decoded)
                        if emit:
                            phase=decoded['phase']
                            gain=complex(decoded['gain_real'],decoded['gain_imag'])
                            for start in np.flatnonzero((np.arange(len(z))+phase)%66==33):
                                if 132 <= start <= len(z)-33:
                                    points.extend(z[start:start+32:4]/gain)
                        received.extend(r for r in decoded['raw_records' if a.mapping_only else 'records'] if r['payload_hex']==data.hex())
                    except ValueError as e:errors.append(str(e))
                    if a.capture_until_match and received:
                        break
            result={'generation':generation,'sequence':expected['sequence'],'expected_payload_hex':data.hex(),'model_observation':observation,
                'matched_rf_records':len(received),'success':bool(received),'snapshots':captures,'decode_errors':errors,
                'expected_used_only_for_verification':True,'record_kind':'raw_mapping_vector' if a.mapping_only else 'application_crc_record'}
            results.append(result)
            if emit:
                emit('record', record=result, completed=len(results),
                     iq=[[round(float(z.real)),round(float(z.imag))] for z in points])
            else:
                (out/'records.json').write_text(json.dumps(results,indent=2)+'\n')
            print(json.dumps({'generation':generation,'sequence':expected['sequence'],'matched_rf_records':len(received),'success':bool(received)}),flush=True)
        if emit:
            (out/'records.json').write_text(json.dumps(results, separators=(',', ':'))+'\n')
        report={'requested_records':len(observations),'successful_records':sum(r['success'] for r in results),'all_records_received':len(results)==len(observations) and all(r['success'] for r in results),
            'transmitted_records':len(results),'stopped':len(results)<len(observations) and bool(a.stop_file and a.stop_file.exists()),
            'calibration_state':state,'manifest':json.loads((runtime/'manifest.json').read_text()),
            'whitening':MODE if whitening else 'none',
            'test_mode':'raw_mapping_only_no_application_crc' if a.mapping_only else 'application_crc',
            'capture_mode':'continuous_rx_dma' if a.batch_dma else 'legacy_snapshots',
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
