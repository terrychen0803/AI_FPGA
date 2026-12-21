#!/usr/bin/env python3
"""Loopback-only Live OTA API. Board owns hardware lock and DAC cleanup."""
import argparse
import base64
import json
import os
import queue
import shlex
import subprocess
import threading
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from analyze_application_rf import analyze
from export_received_records import export
from payload import decode, live_records, LIVE_OBJECT_SLOTS

ROOT = Path(__file__).resolve().parents[1]
REMOTE = '/home/xilinx/fpga_class/edge_ai_traffic'
HOST = 'xilinx@' + os.environ.get('RFSOC_HOST','192.168.3.1')
PYNQ = '/usr/local/share/pynq-venv/bin/python'
IMAGES = ['bus.jpg', *(f'traffic_{i:02d}.jpg' for i in range(1, 6))]
SSH = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', HOST]
# Reuse one connection for the short per-job commands and file copies.
MUX = ['-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=3', '-o', 'ControlMaster=auto', '-o', 'ControlPersist=600',
       '-o', f'ControlPath=/run/user/{os.getuid()}/rfsoc-live-%C']
LOCK = threading.Lock()
STATE = {'status': 'idle', 'message': 'Ready for live inference'}
ACTIVE = None


def update(**kwargs):
    with LOCK:
        STATE.update(kwargs)


def get_state():
    with LOCK:
        return dict(STATE, hardware_ready=bool(WORKER and WORKER.process.poll() is None))


def ssh(args, **kw):
    return subprocess.run(SSH[:-1] + MUX + [HOST, shlex.join(args)], check=True, **kw)


def sync(source, destination):
    subprocess.run(['rsync', '-a', '-e', 'ssh -o BatchMode=yes -o ConnectTimeout=8 ' + ' '.join(MUX),
                    source, destination], check=True, timeout=90)


def json_file(path):
    return json.loads(path.read_text())


class BoardWorker:
    def __init__(self):
        args = ['sudo', '-n', 'env', 'BOARD=RFSoC4x2', 'XILINX_XRT=/usr',
                'RFSOC_LIVE_RUNTIME=' + runtime_name(),
                PYNQ, REMOTE + '/src/run_live_ota_board.py']
        self.process = subprocess.Popen(
            SSH[:-1] + ['-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=3',
                        HOST, shlex.join(args)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.lines = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.process.stdout:
            self.lines.put(line)
        self.lines.put(None)

    def next_line(self, deadline):
        try:
            line = self.lines.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty as exc:
            raise RuntimeError('Board worker response timed out') from exc
        if line is None:
            raise RuntimeError('Board worker exited')
        return line

    def send(self, args):
        self.process.stdin.write(json.dumps(args) + '\n')
        self.process.stdin.flush()

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.terminate()


WORKER = None


def runtime_name():
    return os.environ.get('RFSOC_LIVE_RUNTIME', 'coexist_vitis2024_2_csa_lpd_irqfix')


class ColdBoard(RuntimeError):
    """The live FPGA image is not loaded, as after a reboot."""


def wait_for_board():
    """The board needs about a minute after power-on before SSH answers."""
    deadline = time.monotonic() + 90
    while subprocess.run(SSH + ['true'], capture_output=True).returncode:
        if time.monotonic() > deadline:
            raise RuntimeError('Board not reachable; check its power and USB cable')
        update(message='Waiting for the board')
        time.sleep(3)


def start_worker():
    worker = BoardWorker()
    deadline = time.monotonic() + 45
    try:
        with (ROOT/'results/live_worker_init.log').open('w') as log:
            cold = False
            while True:
                try:
                    line = worker.next_line(deadline)
                except RuntimeError as exc:
                    if cold:
                        raise ColdBoard('FPGA image not loaded') from exc
                    raise
                log.write(line)
                # The worker checks the image identity before it touches any register.
                cold = cold or 'Expected coexist overlay is not active' in line
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get('event') == 'ready':
                    return worker, event
    except BaseException:
        worker.close()
        raise


def cold_start():
    """Interrupt map, then FPGA image, RF off. See src/cold_start.py."""
    update(message='Board restarted · preparing FPGA')
    args = ['sudo', '-n', 'env', 'BOARD=RFSoC4x2', 'XILINX_XRT=/usr', PYNQ, '-u',
            REMOTE + '/src/cold_start.py', '--runtime', runtime_name()]
    process = subprocess.Popen(SSH[:-1] + ['-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=6', HOST, shlex.join(args)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    failure, done = None, False
    with (ROOT/'results/live_cold_start.log').open('w') as log:
        for line in process.stdout:
            log.write(line)
            log.flush()
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get('event') if isinstance(event, dict) else None
            if kind == 'cold_start':
                update(message=event['message'])
            elif kind == 'cold_start_failed':
                failure = event['message']
            elif kind == 'cold_start_done':
                done = True
    if process.wait() or not done:
        raise RuntimeError(failure or 'Lost the board while loading the FPGA; see results/live_cold_start.log')


def initialize():
    global WORKER, ACTIVE
    with LOCK:
        if ACTIVE is not None:
            raise RuntimeError('Board busy')
        if WORKER and WORKER.process.poll() is None:
            return dict(STATE)
        ACTIVE = 'init'
        STATE.update(status='initializing', message='Initializing hardware', hardware_ready=False)
    worker = None
    try:
        wait_for_board()
        try:
            worker, event = start_worker()
        except ColdBoard:
            cold_start()
            update(message='Starting DPU')
            worker, event = start_worker()
        WORKER = worker
        update(status='idle', message='Hardware ready', hardware_ready=True, transport=event.get('transport'))
    except Exception as exc:
        if worker:
            worker.close()
        update(status='error', message=f'Initialization failed: {exc}', hardware_ready=False)
    finally:
        with LOCK:
            ACTIVE = None
    return get_state()


def run_job(job, backend, image, count, reference_snapshots):
    global ACTIVE, WORKER
    out = ROOT / 'results' / job
    out.mkdir()
    remote = REMOTE + '/results/' + job
    start = time.monotonic()
    board = None
    try:
        board = WORKER
        board.send(['--backend', backend, '--image', image, '--count', str(count),
                    '--out', remote, '--reference-snapshots', str(reference_snapshots)])
        deadline = time.monotonic() + 225
        frames = []
        groups = {}
        planned = []
        with (out / 'board.log').open('w') as log:
            while True:
                line = board.next_line(deadline)
                log.write(line)
                log.flush()
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                phase = event.get('event')
                if phase == 'finished':
                    if not event.get('completed'):
                        raise RuntimeError(event.get('error', 'Board job failed'))
                    break
                if phase == 'guard':
                    update(status='checking', message='Checking FPGA and DAC')
                elif phase == 'inference':
                    update(status='inference', message='YOLO26 inference')
                elif phase == 'host_inference':
                    update(status='inference',message='RFSoC → Host · GPU inference')
                    # Fetch the selected source images from the board, not from a prior observation.
                    gpu_inputs=out/'gpu_inputs'
                    gpu_inputs.mkdir()
                    names=IMAGES[IMAGES.index(image):]+IMAGES[:IMAGES.index(image)] if count>1 else [image]
                    transport_start=time.monotonic_ns()
                    for name in names:
                        sync(HOST+':'+REMOTE+'/images/'+name,str(gpu_inputs/name))
                    pull_ms=(time.monotonic_ns()-transport_start)/1e6
                    gpu_python=os.environ.get('RFSOC_GPU_PYTHON',str(ROOT / '.gpu-venv/bin/python'))
                    gpu_env=dict(os.environ)
                    libraries=os.environ.get('RFSOC_GPU_LIBS')
                    if libraries:
                        gpu_env['LD_LIBRARY_PATH']=libraries
                    gpu_dir=out/'gpu_inference'
                    command=[gpu_python,str(ROOT/'src/infer_onnx.py'),'--provider','cuda',
                        '--model',str(ROOT/'models/yolo26_course_person_640.onnx'),
                        '--manifest',str(ROOT/'models/course_model_manifest.json'),
                        '--images',*[str(gpu_inputs/name) for name in names],
                        '--out',str(gpu_dir),'--warmup','1','--repeats',str(count)]
                    subprocess.run(command,env=gpu_env,check=True,timeout=90)
                    (out/'gpu_transport.json').write_text(json.dumps({'pull_ms':pull_ms,'bytes':sum((gpu_inputs/n).stat().st_size for n in names)}))
                    temporary=REMOTE+'/inputs/'+job+'_gpu'
                    ssh(['mkdir','-p',temporary],timeout=15)
                    sync(str(gpu_dir)+'/',HOST+':'+temporary+'/')
                    ssh(['sudo','-n','mv',temporary,remote+'/inference'],timeout=15)
                elif phase == 'preflight':
                    observation = event['observation']
                    update(status='preflight', message='Preparing OFDM records',
                           observation=observation)
                    observations = event['observations']
                    planned = live_records(observations)
                    for item in planned:
                        index = item['sequence'] // LIVE_OBJECT_SLOTS
                        group = groups.setdefault(index, dict(observation=observations[index], received_objects=[],
                                                             payloads=[], attempts=0, expected=0, iq=[]))
                        group['expected'] += 1
                    deadline = max(deadline, time.monotonic() + 80 + len(planned) * 4)
                    (out / 'observation.json').write_text(json.dumps(planned))
                    subprocess.run([sys.executable, str(ROOT / 'src/prepare_tx_records.py'),
                                    str(out / 'observation.json'), '--out', str(out / 'tx_records.json'),
                                    '--whitening'], check=True, timeout=max(30, len(planned)))
                    temporary = REMOTE + '/inputs/' + job + '.json'
                    sync(str(out / 'tx_records.json'), HOST + ':' + temporary)
                    ssh(['sudo', '-n', 'mv', temporary, remote + '/tx_records.json'], timeout=10)
                elif phase == 'rf':
                    update(status='rf', message='RF acquisition and transmission')
                elif phase == 'rf_stage':
                    if event['stage']=='rf_initialized':
                        update(status='rf', message='Checking reference signal', rf_initializations=1)
                    elif event['stage']=='reference_retry':
                        update(status='rf', message=f"Reference check {event['attempt']} · RF active", rf_initializations=1)
                elif phase == 'record':
                    record = event['record']
                    expected = record['expected_payload_hex']
                    matches = [rec for snap in record['snapshots'] for rec in snap['records']
                               if rec['payload_hex'] == expected]
                    rx = decode(bytes.fromhex(matches[0]['payload_hex'])) if matches else None
                    index = (rx['sequence'] if rx else record['sequence']) // LIVE_OBJECT_SLOTS
                    group = groups[index]
                    group['attempts'] += 1
                    if rx:
                        rx['object_index'] = rx['sequence'] % LIVE_OBJECT_SLOTS
                        group['received_objects'].append(rx)
                        group['payloads'].append(expected)
                        if get_state().get('first_crc_s') is None:
                            update(first_crc_s=time.monotonic()-start)
                    group['iq'].extend(event.get('iq', [])[:360])
                    if group['attempts'] == group['expected']:
                        frames.append(dict(group, received=next(iter(group['received_objects']), None),
                                           payload=next(iter(group['payloads']), None),
                                           success=len(group['received_objects']) == group['expected'],
                                           iq=group['iq'][:1600]))
                    update(status='rf', message=f"Transmitting · {event['completed']}/{len(planned)} records",
                           frames=list(frames), observation=group['observation'],
                           latest_received=rx, latest_payload=expected if rx else None,
                           completed_records=len(frames))
                elif phase == 'processing':
                    update(status='processing', message='Verifying CRC、EVM、BER')
        sync(HOST + ':' + remote + '/', str(out) + '/')
        proof = json_file(out / 'live_board_summary.json')
        if not proof['completed'] or not proof['dac_off'] or not proof['boot_id_unchanged']:
            raise RuntimeError(proof.get('error') or 'Board session failed; inspect board.log')
        rf = out / 'rf'
        if not (rf/'records.json').exists() and proof.get('stopped'):
            update(status='stopped', message='Stopped · DAC OFF', result={'dac_off':True})
            return
        stats = export(rf)
        metrics = analyze(rf)
        observations = json_file(out / 'inference/observations.json')
        received = json_file(rf / 'received_records.json')
        expected_payloads = {record['payload_hex'] for record in planned}
        matches = {record['payload_hex']: record for record in received if record['payload_hex'] in expected_payloads}
        sent = json_file(rf/'records.json')
        if not matches or stats['unexpected_crc_valid_records'] or (not proof.get('stopped') and len(matches)!=len(planned)):
            raise RuntimeError('Not all RF payloads were received exactly')
        actual = next(matches[r['payload_hex']] for r in reversed(planned) if r['payload_hex'] in matches)
        last = observations[actual['sequence'] // LIVE_OBJECT_SLOTS]
        activity = [json.loads(line) for line in (rf/'rf_activity.jsonl').read_text().splitlines()]
        initialized = sum(x['event']=='rf_initialized' for x in activity)
        stopped = sum(x['event']=='rf_stopped' for x in activity)
        if initialized != 1 or stopped != 1:
            raise RuntimeError('RF session initialization/stop evidence mismatch')

        result = {
            'observation': last,
            'received': decode(bytes.fromhex(actual['payload_hex'])),
            'payload': actual['payload_hex'],
            'stats': stats,
            'metrics': metrics,
            'reference': json_file(rf / 'reference_gate.json'),
            'timing': json_file(out / 'inference/timings.json')[last['sequence']],
            'records':len(matches),'requested':count,'transmitted':len(sent),
            'images_delivered':sum(f['success'] for f in frames),
            'rf_initializations':initialized+proof.get('rf_restarts',0),'rf_stops':stopped+proof.get('rf_restarts',0),
            'reference_retries':sum(x['event']=='reference_retry' for x in activity),
            'elapsed_s': time.monotonic() - start,
            'first_crc_s': get_state().get('first_crc_s'),
            'transport': get_state().get('transport'),
            'dac_off': proof['dac_off'],
            'boot_id': proof['boot_id'],
            'constellation': 'data:image/png;base64,' + base64.b64encode((rf / 'application_constellation.png').read_bytes()).decode(),
        }
        (out / 'live_frames.json').write_text(json.dumps(frames))
        (out / 'live_result.json').write_text(json.dumps(result, indent=2))
        update(status='stopped' if proof.get('stopped') else 'complete', message=f'Transmission complete · {len(matches)}/{len(sent)} CRC PASS · DAC OFF', result=result, frames=frames)
    except Exception as exc:
        if board is not None:
            try:
                ssh(['sudo', '-n', 'touch', remote + '/cancel'], timeout=8)
            except Exception:
                pass
            board.close()
            WORKER = None
            update(hardware_ready=False)
        # Preserve any captured error diagnostics if available.
        try:
            sync(HOST + ':' + remote + '/', str(out) + '/')
        except Exception:
            pass
        (out / 'host_error.txt').write_text(repr(exc))
        update(status='error', message=f'Job failed: {exc}')
    finally:
        with LOCK:
            ACTIVE = None


def start_job(backend, image, count, reference_snapshots=24):
    global ACTIVE
    if backend not in ('arm', 'dpu', 'gpu') or image not in IMAGES or type(count) is not int or count not in (1,6,30):
        raise ValueError('Invalid backend or image')
    if type(reference_snapshots) is not int or reference_snapshots not in (24,100):
        raise ValueError('Invalid reference snapshot count')
    with LOCK:
        if ACTIVE is not None:
            raise RuntimeError('Another live RF job is running')
        if WORKER is None or WORKER.process.poll() is not None:
            STATE.update(hardware_ready=False)
            raise RuntimeError('Initialize hardware first')
        job = 'live_ota_' + time.strftime('%Y%m%dT%H%M%S') + '_' + uuid.uuid4().hex[:6]
        ACTIVE = job
        transport = STATE.get("transport")
        STATE.clear()
        STATE.update(hardware_ready=True, transport=transport, status='checking', message='Checking RFSoC', job=job,
                     backend=backend, image=image, count=count, completed_records=0, started_at=time.time(), frames=[])
    threading.Thread(target=run_job, args=(job, backend, image, count, reference_snapshots), daemon=False).start()
    return get_state()


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data, content_type='application/json'):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/api/status':
            self.reply(200, get_state())
        elif self.path in ('/', '/ota_demo.html'):
            self.reply(200, (ROOT / 'results/final_demo/jupyter/ota_demo.html').read_bytes(),
                       'text/html; charset=utf-8')
        else:
            self.reply(404, {'error': 'Not found'})

    def do_POST(self):
        # Browser requests from other origins cannot start RF jobs.
        origin = self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'):
            self.reply(403, {'error': 'Cross-origin request blocked'})
            return
        if self.path not in ('/api/init','/api/start','/api/stop'):
            self.reply(404, {'error': 'Not found'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 1024 or self.headers.get_content_type() != 'application/json':
                raise ValueError('JSON request required')
            body = json.loads(self.rfile.read(length))
            if self.path == '/api/init':
                self.reply(200, initialize())
            elif self.path == '/api/stop':
                with LOCK:
                    job = ACTIVE
                if job is None or job == 'init':
                    raise RuntimeError('No live RF job is running')
                ssh(['sudo','-n','touch',REMOTE+'/results/'+job+'/cancel'],timeout=10)
                self.reply(202, {'message':'Stop requested'})
            else:
                self.reply(202, start_job(body['backend'], body['image'], body.get('count',1), body.get('reference_snapshots',24)))
        except (ValueError, KeyError) as exc:
            self.reply(400, {'error': str(exc)})
        except (RuntimeError,subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
            self.reply(409, {'error': str(exc)})


def restore_last_result():
    candidates = sorted((ROOT/'results').glob('live_ota_*/live_result.json'),
                        key=lambda path: path.stat().st_mtime, reverse=True)
    if not candidates:
        return
    path = candidates[0]
    try:
        result = json_file(path)
        proof = json_file(path.parent/'live_board_summary.json')
        if not proof['completed'] or not proof['dac_off']:
            return
        frames=[]
        for record in json_file(path.parent/'rf/records.json'):
            expected=record['expected_payload_hex']
            matches=[r for snap in record['snapshots'] for r in snap['records']
                     if r['payload_hex']==expected]
            frames.append({'observation':record['model_observation'],
                           'received':decode(bytes.fromhex(expected)) if matches else None,
                           'payload':expected if matches else None,'success':bool(matches)})
        if (path.parent/'live_frames.json').exists():
            frames = json_file(path.parent/'live_frames.json')
        update(status='stopped' if proof.get('stopped') else 'complete',
               message=f'Last live result · {result["records"]}/{result["transmitted"]} CRC PASS · DAC OFF',
               job=path.parent.name, backend=proof['backend'], image=proof['image'],
               count=result['requested'], completed_records=result.get('images_delivered', result['transmitted']),
               result=result, frames=frames, observation=result['observation'])
    except (OSError,ValueError,KeyError):
        return


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    restore_last_result()
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
