#!/usr/bin/env python3
"""Fresh observations and one continuous RF transfer; hold the existing overlay and hardware lock."""
import argparse
import fcntl
import hashlib
import json
import os
import signal
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYNQ = '/usr/local/share/pynq-venv/bin/python'
AI = str(ROOT.parent / 'edge_ai_traffic_venv/bin/python')
RUNTIME = ROOT / 'deployment/coexist_vitis2024_2_csa_lpd_irqfix'
IMAGES = ['bus.jpg', *(f'traffic_{i:02d}.jpg' for i in range(1, 6))]


def emit(event, **kwargs):
    print(json.dumps({'event': event, **kwargs}), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend', choices=['arm', 'dpu', 'gpu'], required=True)
    p.add_argument('--image', choices=IMAGES, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--count', type=int, choices=[1, 6, 30], default=1)
    args = p.parse_args()
    out = args.out.resolve()
    out.relative_to(ROOT / 'results')
    lock = open('/tmp/lab7-sd.lock', 'a+')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    manifest = json.loads((RUNTIME / 'manifest.json').read_text())
    for name, digest in manifest.items():
        if hashlib.sha256((RUNTIME / 'overlay' / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError('Runtime checksum mismatch: ' + name)
    features = json.loads((RUNTIME / 'features.json').read_text())['dpu_coexist']
    out.mkdir(parents=True, exist_ok=False)
    boot_file = Path('/proc/sys/kernel/random/boot_id')
    boot = boot_file.read_text().strip()
    env = dict(os.environ, BOARD='RFSoC4x2', XILINX_XRT='/usr')
    env.pop('LD_LIBRARY_PATH', None)
    env.pop('XLNX_VART_FIRMWARE', None)
    child = None
    reuse_verified = False
    report = {'backend': args.backend, 'image': args.image, 'boot_id': boot,
              'manifest': manifest, 'completed': False, 'dac_off': False, 'count': args.count}

    def interrupted(signum, frame):
        raise RuntimeError(f'Interrupted ({signum})')

    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, interrupted)

    # Keep MMIO and RF operations away from other potentially active overlays.
    inspect = f"""
import sys, json
from pathlib import Path
sys.path.insert(0, {str(ROOT/'src')!r})
from pynq import PL, Overlay, MMIO
from pynq_coexist_loader import resolve_rfdc, power_down_all_dacs
bit=Path({str(RUNTIME/'overlay/lab7.bit')!r})
if Path(PL.bitfile_name).resolve()!=bit.resolve():
    raise RuntimeError('Expected coexist overlay is not active; Live does not load FPGA')
if (bit.parent.parent/'LOAD_ATTEMPT_PENDING.json').exists():
    raise RuntimeError('Unconfirmed prior FPGA load')
import xrfdc
overlay=Overlay(str(bit), download=False)
rf, name=resolve_rfdc(overlay)
states=power_down_all_dacs(rf, 'live_ota_guard')
marker=MMIO(0xA0000000,0x2000).read(0x100)
if marker!=0x434f4558: raise RuntimeError('Active overlay marker mismatch')
dpu=MMIO({int(features['control_base'],0)},0x1000)
fp=dpu.read(0x1f0)+(dpu.read(0x1f4)<<32)
if fp!={int(features['expected_fingerprint'],0)}: raise RuntimeError('DPU fingerprint mismatch')
print(json.dumps({{'dac_states':states,'marker':marker,'fingerprint':hex(fp),'bitfile':str(bit)}}),flush=True)
"""

    def guard(name):
        result = subprocess.run([PYNQ, '-c', inspect], env=env, capture_output=True,
                                text=True, timeout=30)
        (out / name).write_text(result.stdout + result.stderr)
        result.check_returncode()
        return json.loads(result.stdout.splitlines()[-1])

    def run(command, name, child_env, timeout):
        nonlocal child
        start = time.monotonic()
        with (out / name).open('w') as log:
            seen = 0
            activity_seen = 0
            child = subprocess.Popen(command, env=child_env, stdout=log, stderr=subprocess.STDOUT,
                                     pass_fds=(lock.fileno(),))
            while child.poll() is None:
                if name == 'rf.log':
                    activity_file = out / 'rf/rf_activity.jsonl'
                    if activity_file.exists():
                        lines=activity_file.read_text().splitlines()
                        for line in lines[activity_seen:]:
                            try:
                                entry=json.loads(line)
                            except ValueError:
                                break
                            activity_seen+=1
                            if entry['event'] in ('rf_initialized','reference_retry'):
                                emit('rf_stage', stage=entry['event'], attempt=entry.get('attempt',1))
                    records_file = out / 'rf/records.json'
                    if records_file.exists():
                        try:
                            records = json.loads(records_file.read_text())
                        except (ValueError, OSError):
                            records = []
                        for record in records[seen:]:
                            emit('record', record=record, completed=seen+1)
                            seen += 1
                if (name != 'rf.log' and (out / 'cancel').exists()) or time.monotonic() - start > timeout:
                    raise RuntimeError('Live job cancelled or timed out')
                time.sleep(.1)
            if name == 'rf.log' and (out / 'rf/records.json').exists():
                records = json.loads((out / 'rf/records.json').read_text())
                for record in records[seen:]:
                    emit('record', record=record, completed=seen+1)
                    seen += 1
            if child.returncode:
                raise RuntimeError(f'{name} failed with exit code {child.returncode}')
            child = None

    try:
        emit('guard', message='Checking loaded overlay and DAC state')
        report['initial_state'] = guard('initial_guard.log')
        reuse_verified = True
        emit('inference', message=f'Running fresh YOLO26 {args.backend.upper()} inference')
        if args.backend == 'gpu':
            emit('host_inference', image=args.image, count=args.count)
            deadline=time.monotonic()+120
            while not (out/'inference/observations.json').exists():
                if (out/'cancel').exists() or time.monotonic()>deadline:
                    raise RuntimeError('Host GPU inference timed out or cancelled')
                time.sleep(.1)
        else:
            if args.backend == 'dpu':
                legacy = ROOT.parent / 'edge_ai_xrt213_build/runtime_src/core'
                ai_env = dict(env, LD_LIBRARY_PATH=f'{legacy}/edge/user:{legacy}/common',
                              XLNX_VART_FIRMWARE=str(RUNTIME / 'overlay/lab7.xclbin'),
                              XLNX_ENABLE_FINGERPRINT_CHECK='1', DEBUG_DPU_RUNNER_DRY_RUN='0')
                script = 'infer_dpu.py'
                model = 'course_compiled/yolo26_person.xmodel'
            else:
                ai_env = env
                script = 'infer_onnx.py'
                model = 'yolo26_course_person_640.onnx'
            start_index = IMAGES.index(args.image)
            images = IMAGES[start_index:] + IMAGES[:start_index] if args.count > 1 else [args.image]
            command = [AI, str(ROOT / 'src' / script), '--model', str(ROOT / 'models' / model),
                       '--manifest', str(ROOT / 'models/course_model_manifest.json'),
                       '--images', *[str(ROOT / 'images' / image) for image in images], '--out', str(out / 'inference'),
                       '--warmup', '1', '--repeats', str(args.count)]
            run(command, 'inference.log', ai_env, 70)
        report['after_inference'] = guard('after_inference.log')
        raw = json.loads((out / 'inference/observations.json').read_text())
        expected_images=[IMAGES[(IMAGES.index(args.image)+i)%len(IMAGES)] if args.count>1 else args.image for i in range(args.count)]
        if len(raw)!=args.count or any(r['sequence']!=i or Path(r['image']).name!=expected_images[i] for i,r in enumerate(raw)):
            raise RuntimeError('Fresh observations do not match requested sequence')
        emit('preflight', observation=raw[0], observations=raw)
        prepared = out / 'tx_records.json'
        deadline = time.monotonic() + 60
        while not prepared.exists():
            if (out / 'cancel').exists() or time.monotonic() > deadline:
                raise RuntimeError('Host preflight cancelled or timed out')
            time.sleep(.1)
        tx = json.loads(prepared.read_text())
        if len(tx) != args.count or len(raw) != len(tx) or any(t[key] != r[key] for t,r in zip(tx,raw) for key in ('sequence','payload_hex')):
            raise RuntimeError('RF record is not the fresh inference result')
        emit('rf', message='Calibrating and transmitting the detected metadata')
        window_args = []
        previous = ROOT/'results/coexist_csa_lpd_irqfix_20261220T223134/rf/summary.json'
        if previous.exists():
            prior = json.loads(previous.read_text())
            state = prior.get('calibration_state', {})
            if (prior.get('all_records_received') and prior.get('manifest') == manifest
                    and state.get('boot_id') == boot and isinstance(state.get('fft_window_advance'),int)):
                window_args = ['--fft-advance', str(state['fft_window_advance'])]
        run([PYNQ, str(ROOT / 'src/run_payload_rf.py'), '--runtime', str(RUNTIME),
             '--observations', str(prepared), '--out', str(out / 'rf'), '--limit', str(args.count),
             '--snapshots', '3', '--reuse-overlay', '--hardware-lock-fd', str(lock.fileno()),
             '--stop-file',str(out/'cancel'),'--reference-retries','2','--live-link-gate',*window_args],
            'rf.log', env, 120)
        rf = json.loads((out / 'rf/summary.json').read_text())
        report['stopped'] = rf.get('stopped', False)
        report['completed'] = rf['all_records_received'] or report['stopped']
        emit('processing', message='Decoding verified RF capture')
    except BaseException as exc:
        report['error'] = str(exc)
        raise
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)
        if reuse_verified:
            try:
                report['final_state'] = guard('final_guard.log')
                report['dac_off'] = report['final_state']['dac_states'] == [0, 0, 0, 0]
            except Exception as exc:
                report['cleanup_error'] = str(exc)
        report['boot_id_unchanged'] = boot_file.read_text().strip() == boot
        report['completed'] = report['completed'] and report['dac_off'] and report['boot_id_unchanged']
        (out / 'live_board_summary.json').write_text(json.dumps(report, indent=2))
        emit('finished', completed=report['completed'], dac_off=report['dac_off'])
        if not report['completed']:
            raise RuntimeError('Live RF run did not pass')


if __name__ == '__main__':
    main()
