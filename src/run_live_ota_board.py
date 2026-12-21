#!/usr/bin/env python3
"""Fresh observations and one continuous RF transfer; hold the existing overlay and hardware lock."""
import argparse
import contextlib
import sys
import fcntl
import hashlib
import json
import os
import signal
import subprocess
import time
from pathlib import Path
from payload import live_records

ROOT = Path(__file__).resolve().parents[1]
PYNQ = '/usr/local/share/pynq-venv/bin/python'
AI = str(ROOT.parent / 'edge_ai_traffic_venv/bin/python')
RUNTIME_NAME = os.environ.get('RFSOC_LIVE_RUNTIME', 'coexist_vitis2024_2_csa_lpd_irqfix')
if not RUNTIME_NAME or RUNTIME_NAME in ('.', '..') or Path(RUNTIME_NAME).name != RUNTIME_NAME:
    raise ValueError('Invalid Live deployment directory name')
RUNTIME = ROOT / 'deployment' / RUNTIME_NAME
IMAGES = ['bus.jpg', *(f'traffic_{i:02d}.jpg' for i in range(1, 6))]


def emit(event, **kwargs):
    print(json.dumps({'event': event, **kwargs}), flush=True)


def acquire_lock():
    lock = open('/tmp/lab7-sd.lock', 'a+')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        lock.close()
        raise
    return lock


class Resident:
    def __init__(self):
        if (RUNTIME / 'INCOMPLETE_DO_NOT_DEPLOY').exists():
            raise RuntimeError('Incomplete Live deployment')
        self.manifest = json.loads((RUNTIME / 'manifest.json').read_text())
        for name, digest in self.manifest.items():
            if hashlib.sha256((RUNTIME / 'overlay' / name).read_bytes()).hexdigest() != digest:
                raise RuntimeError('Runtime checksum mismatch: ' + name)
        self.features = json.loads((RUNTIME / 'features.json').read_text())['dpu_coexist']
        self.bit = RUNTIME / 'overlay/lab7.bit'
        self.check_active()
        sys.path.insert(0, str(RUNTIME))
        import lab7
        from pynq import MMIO
        from pynq_coexist_loader import resolve_rfdc, power_down_all_dacs
        self.overlay = lab7.overlay()
        self.rf, _ = resolve_rfdc(self.overlay)
        self.dac_off = power_down_all_dacs
        self.marker = MMIO(0xA0000000, 0x2000)
        self.dpu = MMIO(int(self.features['control_base'], 0), 0x1000)
        self.guard()
        lab7.clocks()
        self.guard()
        # Bind only this worker to the verified overlay; no new FPGA programming.
        self.fft_window = self.last_qualified_window()
        self.runner = None
        lab7.overlay = self.reuse_overlay
        lab7.clocks = lambda: None

    def last_qualified_window(self):
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        history = sorted((ROOT/'results').glob('*/rf/summary.json'),
                         key=lambda file: file.stat().st_mtime, reverse=True)
        for path in history:
            try:
                proof = json.loads(path.read_text())
                state = proof['calibration_state']
                advance = state['fft_window_advance']
                if (proof['all_records_received'] and proof['manifest'] == self.manifest
                        and state['boot_id'] == boot and type(advance) is int and -60 <= advance <= 60):
                    return advance
            except (OSError, ValueError, KeyError):
                continue
        return None

    def prepare_dpu(self):
        if self.runner and self.runner.poll() is None:
            return
        legacy = ROOT.parent / 'edge_ai_xrt213_build/runtime_src/core'
        env = dict(os.environ, LD_LIBRARY_PATH=f'{legacy}/edge/user:{legacy}/common',
                   XLNX_VART_FIRMWARE=str(RUNTIME / 'overlay/lab7.xclbin'),
                   XLNX_ENABLE_FINGERPRINT_CHECK='1', DEBUG_DPU_RUNNER_DRY_RUN='0')
        model = ROOT / 'models/course_compiled/yolo26_person.xmodel'
        self.runner = subprocess.Popen([AI, '-u', str(ROOT/'src/infer_dpu.py'), '--serve', str(model)],
                                       env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT)
        import threading
        ready = threading.Event()

        def drain():
            for line in self.runner.stdout:
                if line.strip() == b'DPU_READY':
                    ready.set()
                else:
                    print(line.decode(errors='replace').rstrip(), file=sys.stderr, flush=True)

        threading.Thread(target=drain, daemon=True).start()
        if not ready.wait(15):
            self.runner.terminate()
            raise RuntimeError('DPU runner initialization timed out')

    def infer_dpu(self, args, out):
        self.prepare_dpu()
        completion = out / 'dpu_completion.json'
        self.runner.stdin.write((json.dumps([args, str(completion)]) + '\n').encode())
        self.runner.stdin.flush()
        deadline = time.monotonic() + 45
        while not completion.exists():
            if self.runner.poll() is not None or (out/'cancel').exists() or time.monotonic() > deadline:
                if self.runner.poll() is None:
                    self.runner.terminate()
                    self.runner.wait(timeout=5)
                raise RuntimeError('DPU inference worker stopped or timed out')
            time.sleep(.03)
        result = json.loads(completion.read_text())
        if not result.get('complete'):
            raise RuntimeError(result.get('error', 'DPU inference failed'))

    def check_active(self):
        # PYNQ's record can still name this image early after a reboot, when the FPGA is empty.
        # Reading registers then could hang the board, so require proof from the current boot.
        receipt = Path('/run/lab7-verified-overlay')
        if not receipt.exists() or receipt.read_text() != str(self.bit.resolve()):
            raise RuntimeError('Expected coexist overlay is not active')
        from pynq import PL
        if not PL.bitfile_name or Path(PL.bitfile_name).resolve() != self.bit.resolve():
            raise RuntimeError('Expected coexist overlay is not active')
        if (RUNTIME / 'LOAD_ATTEMPT_PENDING.json').exists():
            raise RuntimeError('Unconfirmed prior FPGA load')

    def reuse_overlay(self, download=False):
        if download:
            raise RuntimeError('Live worker cannot program the FPGA')
        return self.overlay

    def guard(self):
        self.check_active()
        fp = self.dpu.read(0x1f0) + (self.dpu.read(0x1f4) << 32)
        marker = self.marker.read(0x100)
        if marker != 0x434f4558 or fp != int(self.features['expected_fingerprint'], 0):
            raise RuntimeError('Active overlay identity or DPU fingerprint mismatch')
        states = self.dac_off(self.rf, 'live_ota_guard')
        if states != [0, 0, 0, 0]:
            raise RuntimeError('DAC shutdown readback failed')
        return dict(dac_states=states, marker=marker, fingerprint=hex(fp), bitfile=str(self.bit))


def main(argv, resident):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend', choices=['arm', 'dpu', 'gpu'], required=True)
    p.add_argument('--image', choices=IMAGES, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--count', type=int, choices=[1, 6, 30], default=1)
    p.add_argument('--reference-snapshots', type=int, choices=(24, 100), default=24)
    args = p.parse_args(argv)
    with acquire_lock() as lock:
        run_job(args, resident, lock)


def run_job(args, resident, lock):
    out = args.out.resolve()
    out.relative_to(ROOT / 'results')
    manifest = resident.manifest
    out.mkdir(parents=True, exist_ok=False)
    boot_file = Path('/proc/sys/kernel/random/boot_id')
    boot = boot_file.read_text().strip()
    env = dict(os.environ, BOARD='RFSoC4x2', XILINX_XRT='/usr')
    env.pop('LD_LIBRARY_PATH', None)
    env.pop('XLNX_VART_FIRMWARE', None)
    child = None
    reuse_verified = False
    report = dict(backend=args.backend, image=args.image, boot_id=boot, manifest=manifest,
                  completed=False, dac_off=False, count=args.count)

    def guard(name):
        result = resident.guard()
        (out / name).write_text(json.dumps(result) + '\n')
        return result

    def run(command, name, child_env, timeout):
        nonlocal child
        start = time.monotonic()
        with (out / name).open('w') as log:
            child = subprocess.Popen(command, env=child_env, stdout=log, stderr=subprocess.STDOUT)
            while child.poll() is None:
                if (out / 'cancel').exists() or time.monotonic() - start > timeout:
                    raise RuntimeError('Live inference cancelled or timed out')
                time.sleep(.1)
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
            if args.backend == 'dpu':
                resident.infer_dpu(command[2:], out)
            else:
                run(command, 'inference.log', ai_env, 70)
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
        expected = live_records(raw)
        if len(tx) != len(expected) or any(t[key] != r[key] for t,r in zip(tx,expected) for key in ('sequence','payload_hex')):
            raise RuntimeError('RF record is not the fresh inference result')
        emit('rf', message='Calibrating and transmitting the detected metadata')
        window_args = []
        if resident.fft_window is not None:
            window_args = ['--fft-advance', str(resident.fft_window)]
        from run_payload_rf import main as transmit
        batch_args = ['--batch-dma'] if json.loads((RUNTIME/'features.json').read_text()).get('batch_dma') else []
        protocol = sys.stdout

        def progress(event, **data):
            print(json.dumps(dict(event=event, **data)), file=protocol, flush=True)

        def rf_session(retries):
            transmit(['--runtime', str(RUNTIME), '--observations', str(prepared),
                      '--out', str(out / 'rf'), '--limit', str(len(expected)), '--snapshots', '3',
                      '--reuse-overlay', '--hardware-lock-fd', str(lock.fileno()),
                      '--stop-file', str(out / 'cancel'), '--reference-retries', str(retries),
                      '--reference-snapshots', str(args.reference_snapshots),
                      '--live-link-gate', '--capture-until-match', *window_args, *batch_args], emit=progress)

        # Link quality is fixed when the converters start. If the reference signal fails, a new
        # RF start is quicker than a full FFT-window calibration, which is kept for the last try.
        with (out / 'rf.log').open('w') as log, contextlib.redirect_stdout(log):
            for restart, retries in enumerate((1, 1, 2)):
                report['rf_restarts'] = restart
                try:
                    rf_session(retries)
                    break
                except RuntimeError as exc:
                    reference_failed = str(exc).startswith(('No qualified FFT window', 'Reference PHY gate failed'))
                    if not reference_failed or restart == 2 or (out / 'cancel').exists():
                        raise
                    if guard(f'restart_guard_{restart + 1}.log')['dac_states'] != [0, 0, 0, 0]:
                        raise RuntimeError('DAC still on after a failed RF start') from exc
                    (out / 'rf').rename(out / f'rf_failed_{restart + 1:02d}')
        rf = json.loads((out / 'rf/summary.json').read_text())
        if rf.get('all_records_received'):
            resident.fft_window = rf['calibration_state']['fft_window_advance']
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
        if not report['completed']:
            raise RuntimeError(report.get('error') or 'Live RF run did not pass')


def serve():
    def interrupted(signum, frame):
        raise SystemExit(128 + signum)

    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, interrupted)
    with acquire_lock():
        resident = Resident()
        resident.prepare_dpu()
    mode = 'FIFO + RX DMA' if json.loads((RUNTIME/'features.json').read_text()).get('batch_dma') else 'Snapshot capture'
    emit('ready', transport=mode)
    for line in sys.stdin:
        try:
            main(json.loads(line), resident)
        except Exception as exc:
            emit('finished', error=str(exc))
        else:
            emit('finished', completed=True)


if __name__ == '__main__':
    serve()
