#!/usr/bin/env python3
"""Lab7 OFDM on the SD-card PYNQ image; control and capture over SSH."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parent
BIT = BASE / 'overlay/lab7.bit'
HWH = BIT.with_suffix('.hwh')
STATE = BASE / 'runtime.json'
ADDR = {'tx': 0xA0020000, 'trigger': 0xA0010000,
        'raw': 0xA0002000, 'eq': 0xA0004000, 'rfdc': 0xA0040000}
os.environ.setdefault('BOARD', 'RFSoC4x2')
os.environ.setdefault('XILINX_XRT', '/usr')

def metadata():
    expected = json.loads((BASE / 'manifest.json').read_text())
    for name, digest in expected.items():
        if hashlib.sha256((BASE / 'overlay' / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f'Artifact checksum mismatch: {name}')
    r = ET.parse(HWH).getroot()
    addresses = {}
    for m in r.iter('MODULE'):
        for p in m.iter('PARAMETER'):
            if 'BASEADDR' in p.get('NAME', ''):
                addresses[m.get('FULLNAME')] = int(p.get('VALUE'), 0)
    if not set(ADDR.values()).issubset(set(addresses.values())):
        raise RuntimeError('Overlay address map does not match lab7')
    return addresses

def doctor():
    addresses = metadata()
    from pynq import Device
    if not Device.devices: raise RuntimeError('No PYNQ FPGA device available')
    import importlib.util
    result = {'board': os.environ['BOARD'], 'artifacts_verified': True,
              'addresses': {k: hex(v) for k, v in addresses.items()},
              'modules': {n: bool(importlib.util.find_spec(n)) for n in ['pynq','xrfdc','xrfclk']},
              'fpga_state': Path('/sys/class/fpga_manager/fpga0/state').read_text().strip(),
              'hardware_programmed_by_doctor': False}
    print(json.dumps(result, indent=2))

def overlay(download=False):
    import xrfdc  # register the RFDC driver before parsing the overlay
    from pynq import Overlay
    return Overlay(str(BIT), download=download)

def clocks():
    # Preserve the exact clock register tables used by lab7's write_clk().
    import xrfclk.xrfclk as clk
    from pynq import GPIO
    profile = json.loads((BASE / 'clocks.json').read_text())
    if len(profile['lmk']) != 136 or len(profile['lmx']) != 113:
        raise RuntimeError('Invalid clock profile')
    if not clk.lmk_devices and not clk.lmx_devices:
        clk._find_devices()
    if len(clk.lmk_devices) != 1 or len(clk.lmx_devices) != 2:
        raise RuntimeError('Expected one LMK and two LMX devices')
    if clk.lmk_devices[0]['compatible'] != 'lmk04828':
        raise RuntimeError('This profile requires RFSoC4x2 LMK04828')
    pins = {i: GPIO(GPIO.get_gpio_pin(i), 'out') for i in [7,8,12]}
    pins[7].write(1)
    pins[7].write(0)
    pins[8].write(0)
    pins[12].write(0)
    clk._write_LMK_regs(profile['lmk'], clk.lmk_devices[0])
    for dev in clk.lmx_devices:
        clk._write_LMX_regs(profile['lmx'], dev)
    time.sleep(0.5)

def rfdc(ol):
    return ol.usp_rf_data_converter_0

def loaded(require_state=True):
    metadata()
    if require_state and not STATE.exists():
        raise RuntimeError('Run init first')
    from pynq import PL
    active=Path(PL.bitfile_name)
    if active.resolve()!=BIT.resolve():
        # PYNQ's identical-bit cache may retain the original deployment path.
        expected=json.loads((BASE/'manifest.json').read_text())
        if (not active.is_file() or not active.with_suffix('.hwh').is_file()
            or hashlib.sha256(active.read_bytes()).hexdigest()!=expected['lab7.bit']
            or hashlib.sha256(active.with_suffix('.hwh').read_bytes()).hexdigest()!=expected['lab7.hwh']):
            raise RuntimeError('Another overlay is loaded; run init again')
    if not require_state: return overlay()
    state = json.loads(STATE.read_text())
    if state['boot_id'] != Path('/proc/sys/kernel/random/boot_id').read_text().strip():
        raise RuntimeError('Board rebooted; run init again')
    return overlay()

def init(args):
    metadata()
    STATE.unlink(missing_ok=True)
    clocks()
    ol = loaded(require_state=False) if getattr(args, 'reuse_loaded_overlay', False) else overlay(download=True)
    rf = rfdc(ol)
    import xrfdc
    for kind, tiles, blocks, freq in [('ADC', rf.adc_tiles, [0,1], args.rx_mhz),
                                       ('DAC', rf.dac_tiles, [0], args.tx_mhz)]:
        for i in [0,2]:
            tile = tiles[i]
            tile.StartUp()
            for j in blocks:
                block = tile.blocks[j]
                settings = block.MixerSettings
                settings['Freq'] = freq
                settings['EventSource'] = xrfdc.EVNT_SRC_TILE
                block.MixerSettings = settings
                block.UpdateEvent(xrfdc.EVENT_MIXER)
    from pynq import MMIO
    gpio = MMIO(ADDR['tx'], 0x10000)
    gpio.write(4, 0)  # channel direction: output
    gpio.write(0, 0)  # original OFDM selection
    status = rf.IPStatus
    for kind in ['ADC', 'DAC']:
        for i in [0,2]:
            if status[kind+'TileStatus'][i]['TileState'] != 15:
                raise RuntimeError(f'{kind} tile {i} did not reach startup state 15: {status}')
    selected=0
    known=bool(getattr(args,'known_payload',False))
    if (BASE/'features.json').exists():
        from timing_calibration import SnapshotReader,calibrate
        reader=SnapshotReader()
        if getattr(args,'autotune',True):
            directory=BASE/'data'/('calibration_'+str(time.time_ns()))
            result=calibrate(reader,directory,known=known)
            selected=result['selected_advance']
        else: reader.set_advance(0,known=known)
    STATE.write_text(json.dumps({'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                                'tx_mhz':args.tx_mhz,'rx_mhz':args.rx_mhz,'time':time.time(),
                                'known_payload':known,'fft_window_advance':selected}))
    print(json.dumps({'initialized':True,'tx_mhz':args.tx_mhz,'rx_mhz':args.rx_mhz,
                      'ports':'DAC B -> ADC C','known_payload':known,'fft_window_advance':selected}),flush=True)
    return ol


def capture(args):
    loaded()
    from pynq import MMIO
    if args.source == 'raw':
        trig = MMIO(ADDR['trigger'], 0x10000)
        trig.write(4, 0)
    mem = MMIO(ADDR[args.source], 0x2000)
    snapshot=None
    if (BASE/'features.json').exists() and (args.source=='eq' or json.loads((BASE/'features.json').read_text()).get('raw_snapshot_words')):
        from timing_calibration import SnapshotReader
        snapshot=SnapshotReader()
        snapshot.mem=mem
    target = None
    try:
        if args.output:
            path = Path(args.output).expanduser()
            path.parent.mkdir(parents=True, exist_ok=True)
            target = path.open('x', newline='')
            if os.geteuid() == 0 and 'SUDO_UID' in os.environ:
                os.fchown(target.fileno(), int(os.environ['SUDO_UID']), int(os.environ['SUDO_GID']))
        out = csv.writer(sys.stdout if target is None else target)
        out.writerow(['frame','sample','i','q'])
        for frame in range(args.frames):
            if args.source == 'raw' and snapshot is None:
                for val in [0,1,0]:
                    trig.write(0, val)
                    time.sleep(0.001)
                time.sleep(0.02)
            if snapshot is not None:
                pairs=[(int(v.real),int(v.imag)) for v in snapshot.capture()[:args.samples]]
            else:
                pairs=[]
                for word in mem.array[:args.samples].copy():
                    word=int(word);i,q=word&65535,word>>16
                    pairs.append((i-65536 if i>=32768 else i,q-65536 if q>=32768 else q))
            for n,(i,q) in enumerate(pairs): out.writerow([frame,n,i,q])
            if target: target.flush()
            else: sys.stdout.flush()
            if frame + 1 < args.frames: time.sleep(args.interval)
    finally:
        if target: target.close()

def stop():
    ol = loaded(require_state=False)
    for i in [0,2]: rfdc(ol).dac_tiles[i].ShutDown()
    STATE.unlink(missing_ok=True)
    print('{"dac_stopped":true}')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command',required=True)
    sub.add_parser('doctor',help='Verify artifacts and dependencies without programming hardware')
    q=sub.add_parser('init',help='Program PL, RF clocks and enable OFDM RF output')
    q.add_argument('--tx-mhz',type=float,default=500.0)
    q.add_argument('--rx-mhz',type=float,default=-500.0)
    q.add_argument('--known-payload',action='store_true',help='Use deterministic test payload instead of original PRBS')
    q=sub.add_parser('capture',help='Capture signed I/Q samples as CSV')
    q.add_argument('--source',choices=['eq','raw'],default='eq')
    q.add_argument('--frames',type=int,default=5)
    q.add_argument('--samples',type=int,default=1024)
    q.add_argument('--interval',type=float,default=0.1)
    q.add_argument('--output',help='New board-side CSV file; existing files are not overwritten')
    sub.add_parser('status',help='Read RFDC tile status for the loaded lab7 overlay')
    sub.add_parser('stop',help='Shut down both DAC tiles')
    a=p.parse_args()
    if a.command=='capture' and (not 1<=a.samples<=2048 or a.frames<1 or a.interval<0):
        p.error('samples must be 1..2048, frames >=1, interval >=0')
    if a.command=='capture' and (BASE/'features.json').exists() and a.samples>1024 and (a.source=='eq' or json.loads((BASE/'features.json').read_text()).get('raw_snapshot_words')):
        p.error('Frozen snapshots contain at most 1024 samples')
    with open('/tmp/lab7-sd.lock','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a.command=='doctor': doctor()
        elif a.command=='init':
            try:
                init(a)
            except BaseException:
                try:
                    stop()
                except Exception as cleanup_error:
                    print(f'DAC cleanup failed: {cleanup_error}',file=sys.stderr)
                raise
        elif a.command=='capture': capture(a)
        elif a.command=='status': print(json.dumps(rfdc(loaded(require_state=False)).IPStatus,indent=2))
        else: stop()

if __name__=='__main__':
    try: main()
    except Exception as e:
        print(f'lab7: {type(e).__name__}: {e}',file=sys.stderr)
        sys.exit(1)
