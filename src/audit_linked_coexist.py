"""Audit a Vitis-linked RFSoC4x2 image offline before board deployment."""

import argparse
import hashlib
import shutil
import json
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
XCLBINUTIL = shutil.which('xclbinutil') or 'xclbinutil'
BASE_XSA = ROOT / 'hardware/lab7_payload.xsa'
BOARD_BASE_HWH = ROOT / 'hardware/ross_recovery/board_base.hwh'
DPU_PORT_TAG = {'M_AXI_GP0': 'HP0', 'M_AXI_HP0': 'HP2', 'M_AXI_HP2': 'HP3'}
ARG_TAG = {**dict.fromkeys(range(3, 5), 'HP0'), **dict.fromkeys(range(5, 9), 'HP2'), **dict.fromkeys(range(9, 13), 'HP3')}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def module(root, kind):
    matches = [m for m in root.iter('MODULE') if m.get('MODTYPE') == kind]
    require(len(matches) == 1, f'Expected one {kind}, found {len(matches)}')
    return matches[0]


def parameters(node):
    return {p.get('NAME'): p.get('VALUE') for p in node.findall('./PARAMETERS/PARAMETER')}


def ps_ranges(hwh):
    ps = module(hwh, 'zynq_ultra_ps_e')
    return {(r.get('INSTANCE'), r.get('SLAVEBUSINTERFACE'), int(r.get('BASEVALUE'), 0), int(r.get('HIGHVALUE'), 0)) for r in ps.iter('MEMRANGE') if r.get('MASTERBUSINTERFACE') == 'M_AXI_HPM0_FPD'}


def port_signal(node, name):
    signals = [port.get('SIGNAME') for port in node.findall('./PORTS/PORT')
               if port.get('NAME') == name]
    require(len(signals) == 1 and signals[0],
            f"Missing signal for {node.get('FULLNAME')}/{name}")
    return signals[0]


def check_irq_path(hwh, dpu, intc, irq_id):
    dpu_irq = port_signal(dpu, 'interrupt')
    ps = module(hwh, 'zynq_ultra_ps_e')
    direct = [port for port in ps.findall('./PORTS/PORT')
              if port.get('NAME') == 'pl_ps_irq1' and port.get('SIGNAME') == dpu_irq]
    if direct:
        require(len(direct) == 1 and direct[0].get('LEFT') == '0', 'Expected PS IRQ1 bit 0')
        require(irq_id == 1, 'Direct IRQ must use ZOCL slot 1')
        require(port_signal(intc, 'irq') == port_signal(ps, 'pl_ps_irq0'),
                'Original fabric IRQ0 path changed')
        return {'topology': 'direct_ps_irq1', 'gic_id': 136, 'dt_spi': 104}
    matches = [node for node in hwh.iter('MODULE')
               if node.get('MODTYPE') == 'xlconcat'
               and any(port.get('NAME') == f'In{irq_id}' and port.get('SIGNAME') == dpu_irq
                       for port in node.findall('./PORTS/PORT'))]
    require(len(matches) == 1, 'XCLBIN IRQ ID does not match HWH interrupt concat')
    require(port_signal(matches[0], 'dout') == port_signal(intc, 'intr'),
            'DPU interrupt concat does not feed AXI INTC')
    ps = module(hwh, 'zynq_ultra_ps_e')
    require(port_signal(intc, 'irq') == port_signal(ps, 'pl_ps_irq0'),
            'AXI INTC interrupt does not reach PS IRQ0')
    return {'topology': 'axi_intc_ps_irq0'}


def load_main_hwh(archive):
    matches = []
    for name in archive.namelist():
        if not name.endswith('.hwh'):
            continue
        data = archive.read(name)
        root = ET.fromstring(data)
        if any(m.get('MODTYPE') == 'zynq_ultra_ps_e' for m in root.iter('MODULE')):
            matches.append((name, data, root))
    require(len(matches) == 1, f'Expected one PS-containing HWH, found {[m[0] for m in matches]}')
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xclbin', type=Path, required=True)
    parser.add_argument('--xsa', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    xclbin = args.xclbin.resolve()
    info = subprocess.run([str(XCLBINUTIL), '--input', str(xclbin), '--info'], check=True, capture_output=True, text=True).stdout
    (args.out / 'xclbin_info.txt').write_text(info)
    require('BUILD_METADATA' in info and 'SYSTEM_METADATA' in info and 'v++' in info, 'XCLBIN lacks expected Vitis linker metadata')
    sections = {'BITSTREAM': ('RAW', 'lab7.bit'), 'IP_LAYOUT': ('JSON', 'ip_layout.json'), 'CONNECTIVITY': ('JSON', 'connectivity.json'), 'MEM_TOPOLOGY': ('JSON', 'mem_topology.json')}
    command = [str(XCLBINUTIL), '--input', str(xclbin)]
    for name, (fmt, filename) in sections.items():
        command += ['--dump-section', f'{name}:{fmt}:{(args.out / filename).resolve()}']
    with (args.out / 'extract.log').open('x') as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    bit = (args.out / 'lab7.bit').read_bytes()
    with zipfile.ZipFile(args.xsa) as archive:
        name, hwh_bytes, hwh = load_main_hwh(archive)
        bits = [n for n in archive.namelist() if n.endswith('.bit')]
        require(len(bits) == 1 and archive.read(bits[0]) == bit, 'Linked XSA and XCLBIN bitstream do not match')
    with zipfile.ZipFile(BASE_XSA) as archive:
        _, _, base_hwh = load_main_hwh(archive)
    original_ranges = ps_ranges(base_hwh)
    require(len(original_ranges) == 6 and original_ranges <= ps_ranges(hwh), 'Original six OFDM addresses not preserved')
    (args.out / 'lab7.hwh').write_bytes(hwh_bytes)
    board_ps = parameters(module(ET.parse(BOARD_BASE_HWH).getroot(), 'zynq_ultra_ps_e'))
    linked_ps = parameters(module(hwh, 'zynq_ultra_ps_e'))
    ps_keys = [k for k in board_ps if k.startswith(('C_SAXIGP', 'C_MAXIGP')) and k.endswith('DATA_WIDTH')]
    ps_keys += ['PSU__DDRC__DEVICE_CAPACITY', 'PSU__DDRC__ROW_ADDR_COUNT', 'PSU_DDR_RAM_HIGHADDR']
    mismatches = {k: (board_ps[k], linked_ps.get(k)) for k in ps_keys if board_ps[k] != linked_ps.get(k)}
    require(not mismatches, f'Linked PS DDR/AXI width configuration differs from the board base HWH: {mismatches}')
    dpu = module(hwh, 'DPUCZDX8G')
    require(dpu.get('FULLNAME') == '/DPUCZDX8G_1', 'Unexpected DPU CU instance')
    control_base = int(parameters(dpu)['C_BASEADDR'], 0)
    intc = module(hwh, 'axi_intc')
    intc_base = int(parameters(intc)['C_BASEADDR'], 0)
    ip_data = json.loads((args.out / 'ip_layout.json').read_text())['ip_layout']['m_ip_data']
    kernels = [(i, ip) for i, ip in enumerate(ip_data) if ip['m_type'] == 'IP_KERNEL']
    require(len(kernels) == 1, 'Expected exactly one XRT kernel')
    ip_index, kernel = kernels[0]
    require(kernel['m_name'] == 'DPUCZDX8G:DPUCZDX8G_1' and int(kernel['m_base_address'], 0) == control_base, 'XRT and HWH kernel control base differ')
    require(int(kernel['m_int_enable'], 0) == 1, 'DPU interrupt is disabled in XCLBIN')
    irq_id = int(kernel['m_interrupt_id'], 0)
    require(0 <= irq_id < 8, 'DPU IRQ exceeds the board ZOCL IRQ table')
    irq_path = check_irq_path(hwh, dpu, intc, irq_id)
    low_ranges = {}
    for port, tag in DPU_PORT_TAG.items():
        matches = [n for n in dpu.iter('MEMRANGE') if n.get('MASTERBUSINTERFACE') == port and n.get('ADDRESSBLOCK') == f'{tag}_DDR_LOW']
        require(len(matches) == 1, f'Missing HWH {port} -> {tag} low DDR mapping')
        low = matches[0]
        require(int(low.attrib['BASEVALUE'], 0) == 0 and int(low.attrib['HIGHVALUE'], 0) == 0x7fffffff, f'Unexpected DDR range on {port}')
        low_ranges[port] = [low.attrib['BASEVALUE'], low.attrib['HIGHVALUE']]
    memories = json.loads((args.out / 'mem_topology.json').read_text())['mem_topology']['m_mem_data']
    connections = json.loads((args.out / 'connectivity.json').read_text())['connectivity']['m_connection']
    arg_tags = {}
    for c in connections:
        if int(c['m_ip_layout_index']) != ip_index:
            continue
        arg = int(c['arg_index'])
        mem = memories[int(c['mem_data_index'])]
        require(int(mem['m_used']) == 1 and mem['m_type'] == 'MEM_DRAM', f'Argument {arg} uses invalid memory topology')
        require(int(mem['m_base_address'], 0) == 0 and int(mem['m_sizeKB'], 0) == 0x200000, f'Argument {arg} does not reference low DDR')
        require(arg not in arg_tags, f'Duplicate memory mapping for argument {arg}')
        arg_tags[arg] = mem['m_tag']
    require(arg_tags == ARG_TAG, f'DPU argument DDR tags differ from link config: {arg_tags}')
    report = {'passed': True, 'scope': 'Static artifact consistency only; timing, CDC, and physical runtime remain separate gates', 'xsa_sha256': sha(args.xsa.read_bytes()), 'xclbin_sha256': sha(xclbin.read_bytes()), 'bit_sha256': sha(bit), 'hwh_sha256': sha(hwh_bytes), 'hwh_member': name, 'compute_units': 1, 'control_base': hex(control_base), 'interrupt_controller_base': hex(intc_base), 'interrupt_id': irq_id, 'irq_path': irq_path, 'ofdm_address_segments_retained': len(original_ranges), 'ps_ddr_axi_widths_match_board_base': True, 'board_base_hwh_sha256': sha(BOARD_BASE_HWH.read_bytes()), 'low_ddr_ranges': low_ranges, 'argument_memory_tags': arg_tags}
    (args.out / 'audit.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
