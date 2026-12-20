#!/usr/bin/env python3
"""Loopback-only Live OTA API. Board owns hardware lock and DAC cleanup."""
import argparse
import base64
import json
import os
import shlex
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from analyze_application_rf import analyze
from export_received_records import export
from payload import decode

ROOT = Path(__file__).resolve().parents[1]
REMOTE = '/home/xilinx/fpga_class/edge_ai_traffic'
HOST = 'xilinx@' + os.environ.get('RFSOC_HOST', '192.168.3.1')
PYNQ = '/usr/local/share/pynq-venv/bin/python'
IMAGES = ['bus.jpg', *(f'traffic_{i:02d}.jpg' for i in range(1, 6))]
SSH = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', HOST]
LOCK = threading.Lock()
STATE = {'status': 'idle', 'message': 'Ready for live inference'}
ACTIVE = None


def update(**kwargs):
    with LOCK:
        STATE.update(kwargs)


def get_state():
    with LOCK:
        return dict(STATE)


def ssh(args, **kw):
    return subprocess.run(SSH + [shlex.join(args)], check=True, **kw)


def sync(source, destination):
    subprocess.run(['rsync', '-a', '-e', 'ssh -o BatchMode=yes -o ConnectTimeout=8',
                    source, destination], check=True, timeout=90)


def json_file(path):
    return json.loads(path.read_text())


def run_job(job, backend, image, count):
    global ACTIVE
    out = ROOT / 'results' / job
    out.mkdir()
    remote = REMOTE + '/results/' + job
    start = time.monotonic()
    board = None
    try:
        cmd = ['sudo', '-n', 'timeout', '--signal=TERM', '--kill-after=20', '240s',
               'env', 'BOARD=RFSoC4x2', 'XILINX_XRT=/usr', PYNQ,
               REMOTE + '/src/run_live_ota_board.py', '--backend', backend,
               '--image', image, '--count', str(count), '--out', remote]
        board = subprocess.Popen(SSH + [shlex.join(cmd)], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
        frames = []
        with (out / 'board.log').open('w') as log:
            for line in board.stdout:
                log.write(line)
                log.flush()
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                phase = event.get('event')
                if phase == 'guard':
                    update(status='checking', message='確認已載入 FPGA 與 DAC 狀態')
                elif phase == 'inference':
                    update(status='inference', message='YOLO26 實板推論中')
                elif phase == 'preflight':
                    observation = event['observation']
                    update(status='preflight', message='辨識完成 · OFDM 封包檢查',
                           observation=observation)
                    (out / 'observation.json').write_text(json.dumps(event['observations']))
                    subprocess.run([sys.executable, str(ROOT / 'src/prepare_tx_records.py'),
                                    str(out / 'observation.json'), '--out', str(out / 'tx_records.json'),
                                    '--whitening'], check=True, timeout=30)
                    temporary = REMOTE + '/inputs/' + job + '.json'
                    sync(str(out / 'tx_records.json'), HOST + ':' + temporary)
                    ssh(['sudo', '-n', 'mv', temporary, remote + '/tx_records.json'], timeout=10)
                elif phase == 'rf':
                    update(status='rf', message='OFDM 校準與實際 RF 傳輸中')
                elif phase == 'rf_stage':
                    if event['stage']=='rf_initialized':
                        update(status='rf', message='RF 已啟動 · Reference 品質檢查', rf_initializations=1)
                    elif event['stage']=='reference_retry':
                        update(status='rf', message=f"Reference 重新校準／檢查 {event['attempt']} · RF 保持運作", rf_initializations=1)
                elif phase == 'record':
                    record = event['record']
                    expected = record['expected_payload_hex']
                    matches = [rec for snap in record['snapshots'] for rec in snap['records']
                               if rec['payload_hex'] == expected]
                    rx = decode(bytes.fromhex(matches[0]['payload_hex'])) if matches else None
                    frames.append({'observation':record['model_observation'],'received':rx,
                                   'payload':expected if rx else None,'success':bool(rx)})
                    update(status='rf', message=f"RF 連續傳輸 · {event['completed']}/{count} 筆",
                           frames=list(frames),
                           observation=record['model_observation'],
                           latest_received=rx, latest_payload=expected if rx else None,
                           completed_records=event['completed'])
                elif phase == 'processing':
                    update(status='processing', message='RF 已接收 · 檢查 CRC、EVM、BER')
        board.wait(timeout=25)
        sync(HOST + ':' + remote + '/', str(out) + '/')
        proof = json_file(out / 'live_board_summary.json')
        if board.returncode or not proof['completed'] or not proof['dac_off'] or not proof['boot_id_unchanged']:
            raise RuntimeError(proof.get('error') or 'Board session failed; inspect board.log')
        rf = out / 'rf'
        if not (rf/'records.json').exists() and proof.get('stopped'):
            update(status='stopped', message='已停止 · DAC OFF', result={'dac_off':True})
            return
        stats = export(rf)
        metrics = analyze(rf)
        observations = json_file(out / 'inference/observations.json')
        received = json_file(rf / 'received_records.json')
        expected_payloads = {observation['payload_hex'] for observation in observations}
        matches = {record['payload_hex']: record for record in received if record['payload_hex'] in expected_payloads}
        sent = json_file(rf/'records.json')
        if not matches or stats['unexpected_crc_valid_records'] or (not proof.get('stopped') and len(matches)!=count):
            raise RuntimeError('Not all RF payloads were received exactly')
        last = next(observation for observation in reversed(observations) if observation['payload_hex'] in matches)
        actual = matches[last['payload_hex']]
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
            'rf_initializations':initialized,'rf_stops':stopped,
            'reference_retries':sum(x['event']=='reference_retry' for x in activity),
            'elapsed_s': time.monotonic() - start,
            'dac_off': proof['dac_off'],
            'boot_id': proof['boot_id'],
            'constellation': 'data:image/png;base64,' + base64.b64encode((rf / 'application_constellation.png').read_bytes()).decode(),
        }
        (out / 'live_result.json').write_text(json.dumps(result, indent=2))
        update(status='stopped' if proof.get('stopped') else 'complete', message=f'實板傳輸完成 · {len(matches)}/{len(sent)} CRC PASS · DAC OFF', result=result, frames=frames)
    except Exception as exc:
        if board is not None and board.poll() is None:
            try:
                ssh(['sudo', '-n', 'touch', remote + '/cancel'], timeout=10)
                board.wait(timeout=30)
            except Exception:
                board.terminate()
        # Preserve any captured error diagnostics if available.
        try:
            sync(HOST + ':' + remote + '/', str(out) + '/')
        except Exception:
            pass
        (out / 'host_error.txt').write_text(repr(exc))
        update(status='error', message=f'實板工作失敗：{exc}')
    finally:
        with LOCK:
            ACTIVE = None


def start_job(backend, image, count):
    global ACTIVE
    if backend not in ('arm', 'dpu') or image not in IMAGES or type(count) is not int or count not in (1,6,30):
        raise ValueError('Invalid backend or image')
    with LOCK:
        if ACTIVE is not None:
            raise RuntimeError('Another live RF job is running')
        job = 'live_ota_' + time.strftime('%Y%m%dT%H%M%S') + '_' + uuid.uuid4().hex[:6]
        ACTIVE = job
        STATE.clear()
        STATE.update(status='checking', message='確認 RFSoC 運行狀態', job=job,
                     backend=backend, image=image, count=count, completed_records=0, started_at=time.time(), frames=[])
    threading.Thread(target=run_job, args=(job, backend, image, count), daemon=False).start()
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
        if self.path not in ('/api/start','/api/stop'):
            self.reply(404, {'error': 'Not found'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 1024 or self.headers.get_content_type() != 'application/json':
                raise ValueError('JSON request required')
            body = json.loads(self.rfile.read(length))
            if self.path == '/api/stop':
                with LOCK:
                    job = ACTIVE
                if job is None:
                    raise RuntimeError('No live RF job is running')
                ssh(['sudo','-n','touch',REMOTE+'/results/'+job+'/cancel'],timeout=10)
                self.reply(202, {'message':'Stop requested'})
            else:
                self.reply(202, start_job(body['backend'], body['image'], body.get('count',1)))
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
        update(status='stopped' if proof.get('stopped') else 'complete',
               message=f'上次實板結果 · {result["records"]}/{result["transmitted"]} CRC PASS · DAC OFF',
               job=path.parent.name, backend=proof['backend'], image=proof['image'],
               count=result['requested'], completed_records=result['transmitted'],
               result=result, frames=frames, observation=result['observation'])
    except (OSError,ValueError,KeyError):
        return


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    (ROOT / 'results').mkdir(exist_ok=True)
    restore_last_result()
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
