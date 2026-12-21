"""Package an audited, routed Vitis DPU+OFDM image without re-creating XCLBIN metadata."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit', type=Path, required=True, help='Directory produced by audit_linked_coexist.py')
    parser.add_argument('--signoff', type=Path, required=True, help='Directory produced by signoff_linked_coexist.tcl')
    parser.add_argument('--xclbin', type=Path, required=True)
    parser.add_argument('--arch', type=Path, required=True, help='arch.json generated for the DPU in this linked project')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    audit = json.loads((args.audit / 'audit.json').read_text())
    signoff = (args.signoff / 'signoff.pass').read_text()
    require(audit.get('passed') and audit.get('compute_units') == 1 and audit.get('ofdm_address_segments_retained') == 6 and audit.get('ps_ddr_axi_widths_match_board_base'), 'Single-DPU Vitis link audit not passed')
    bit = args.audit / 'lab7.bit'
    hwh = args.audit / 'lab7.hwh'
    manifest = {'lab7.bit': sha(bit), 'lab7.hwh': sha(hwh), 'lab7.xclbin': sha(args.xclbin)}
    require(manifest == {'lab7.bit': audit['bit_sha256'], 'lab7.hwh': audit['hwh_sha256'], 'lab7.xclbin': audit['xclbin_sha256']}, 'Files changed since offline artifact audit')
    require(f'BIT_SHA256={manifest["lab7.bit"]}' in signoff.splitlines() and signoff.startswith('PASS:'), 'Signoff is missing or refers to a different bitstream')
    timing = args.signoff / 'timing_summary.txt'
    require('All user specified timing constraints are met.' in timing.read_text(), 'Linked routed timing report does not pass')
    architecture = json.loads((ROOT / 'hardware/coexist_dpu_arch.json').read_text())
    require(architecture.get('matches_compiled_model_target'), 'DPU model architecture was not verified')
    linked_arch = json.loads(args.arch.read_text())
    require(int(linked_arch['fingerprint'], 0) == int(architecture['fingerprint'], 0), 'Linked DPU fingerprint differs from the compiled XModel target')
    out = args.out.resolve()
    require(out.is_relative_to((ROOT / 'deployment').resolve()) and out != (ROOT / 'deployment').resolve(), 'Output must be a new runtime under deployment/')
    require(not out.exists(), 'Use a new runtime directory')
    shutil.copytree(ROOT / 'deployment/ofdm_payload', out, ignore=shutil.ignore_patterns('runtime.json', 'data', 'results', '__pycache__'))
    marker = out / 'INCOMPLETE_DO_NOT_DEPLOY'
    marker.write_text('Packaging not complete.\n')
    try:
        overlay = out / 'overlay'
        shutil.copy2(bit, overlay / 'lab7.bit')
        shutil.copy2(hwh, overlay / 'lab7.hwh')
        shutil.copy2(args.xclbin, overlay / 'lab7.xclbin')
        require(all(sha(overlay / name) == digest for name, digest in manifest.items()), 'Copied artifact checksum mismatch')
        (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        driver = out / 'lab7.py'
        code = driver.read_text()
        anchor = '    ol = overlay(download=True)'
        require(code.count(anchor) == 1, 'Unexpected OFDM driver init; cannot apply overlay reuse')
        driver.write_text(code.replace(anchor, "    ol = loaded(require_state=False) if getattr(args, 'reuse_loaded_overlay', False) else overlay(download=True)"))
        features_file = out / 'features.json'
        features = json.loads(features_file.read_text())
        features['dpu_coexist'] = {
            'compute_units': audit['compute_units'], 'control_base': audit['control_base'],
            'interrupt_controller_base': audit['interrupt_controller_base'], 'interrupt_id': audit['interrupt_id'],
            'irq_path': audit.get('irq_path', {'topology': 'axi_intc_ps_irq0'}),
            'memory_argument_tags': audit['argument_memory_tags'], 'firmware': 'overlay/lab7.xclbin',
            'runtime_execution_verified': False, 'reuse_loaded_overlay_supported': True,
            'expected_fingerprint': linked_arch['fingerprint'], 'build_workflow': 'Vitis 2024.2 v++ hardware link',
        }
        features_file.write_text(json.dumps(features, indent=2) + '\n')
        evidence = out / 'linked_evidence'
        evidence.mkdir()
        for source in (args.audit / 'audit.json', args.audit / 'xclbin_info.txt', args.signoff / 'signoff.pass', timing, args.signoff / 'drc.txt', args.signoff / 'cdc.txt', args.signoff / 'bus_skew.txt', args.signoff / 'ack_structure.txt', args.arch):
            shutil.copy2(source, evidence / source.name)
        provenance = {
            'hardware_runtime_verified': False, 'build_workflow': 'Native Vitis 2024.2 full hardware link',
            'overlay_sha256': manifest, 'linked_xsa_sha256': audit['xsa_sha256'],
            'timing_report_sha256': sha(timing), 'signoff_sha256': sha(args.signoff / 'signoff.pass'),
            'audit_sha256': sha(args.audit / 'audit.json'), 'linked_dpu_arch_sha256': sha(args.arch),
            'firmware_binding': 'XLNX_VART_FIRMWARE points to the original linked lab7.xclbin; global reference firmware unchanged',
            'remaining': 'CDC findings review, DAC-off load/physical fingerprint, VART and concurrent RF/AI hardware validation',
        }
        (out / 'coexist_provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
        marker.unlink()
        print(json.dumps({'runtime': str(out), 'overlay_sha256': manifest, 'hardware_runtime_verified': False}, indent=2))
    except BaseException:
        marker.write_text('Packaging failed; review outputs before deploying.\n')
        raise


if __name__ == '__main__':
    main()
