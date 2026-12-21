#!/usr/bin/env python3
"""Bring the board up after a reboot. Runs as root, RF stays off.

Order matters: the ZOCL interrupt map must be corrected before the FPGA image is loaded,
because the default map collides with the ARM PMU interrupt and has hung the board.
A load that never confirmed its readback leaves a receipt and is not retried here.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = Path('/sys/firmware/devicetree/base/axi/zyxclmm_drm')
IRQ_MAP = (0, 105, 4, 0, 104, 4)        # slot 1 = SPI 104 = GIC 136, the DPU interrupt


def emit(message):
    print(json.dumps({'event': 'cold_start', 'message': message}), flush=True)


def irq_ready():
    data = (NODE / 'interrupts').read_bytes()
    return len(data) == 24 and struct.unpack('>6I', data) == IRQ_MAP


def finished(unit):
    shown = subprocess.run(['systemctl', 'show', '-p', 'ActiveState', '-p', 'ExecMainExitTimestampMonotonic', unit + '.service'],
                           capture_output=True, text=True).stdout
    state = dict(line.split('=', 1) for line in shown.splitlines())
    return state.get('ActiveState') not in ('activating', 'reloading') and state.get('ExecMainExitTimestampMonotonic', '0') != '0'


def active_bitfile():
    code = 'from pynq import PL; print("ACTIVE", PL.bitfile_name)'
    result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=60)
    for line in result.stdout.splitlines():
        if line.startswith('ACTIVE ') and line != 'ACTIVE None' and line[7:]:
            return Path(line[7:]).resolve()
    return None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime', required=True)
    name = p.parse_args().runtime
    if Path(name).name != name or name in ('', '.', '..'):
        p.error('Invalid deployment name')
    runtime = ROOT / 'deployment' / name
    if (runtime / 'LOAD_ATTEMPT_PENDING.json').exists():
        raise RuntimeError('An earlier FPGA load did not finish; inspect LOAD_ATTEMPT_PENDING.json first')
    # At power-on PYNQ still names the image of the previous boot. Its record is right only
    # after clear_pl_statefile has erased it and boot.py has loaded the base image.
    emit('Waiting for board startup')
    deadline = time.monotonic() + 180
    while True:
        active = active_bitfile() if all(map(finished, ('clear_pl_statefile', 'bootpy'))) else None
        if active:
            break
        if time.monotonic() > deadline:
            raise RuntimeError('PYNQ did not report an active FPGA image')
        time.sleep(2)
    if not irq_ready():
        emit('Setting DPU interrupt')
        subprocess.run(['bash', str(ROOT / 'irq/apply_irq_overlay.sh')], check=True, timeout=40)
        if not irq_ready():
            raise RuntimeError('DPU interrupt map was not applied; FPGA not loaded')
    # Reuses the image if it is already active; either way it is read back before the worker may start.
    emit('Loading FPGA image')
    out = ROOT / 'results' / time.strftime('cold_start_%Y%m%dT%H%M%S')
    subprocess.run([sys.executable, str(ROOT / 'src/run_coexist_dpu_check.py'), '--runtime', str(runtime),
                    '--out', str(out), '--phase', 'load-only', '--load-timeout', '120'], check=True, timeout=200)
    print(json.dumps({'event': 'cold_start_done'}), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'event': 'cold_start_failed', 'message': str(exc)}), flush=True)
        sys.exit(1)
