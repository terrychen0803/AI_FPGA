"""Package signoff-passing native DPU+OFDM hardware. Never programs a device."""
import argparse,json,hashlib,shutil,subprocess,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];HW=ROOT/'hardware'
TOOL=Path('/home/icclz1/Xilinx/Vitis/2024.2/bin/xclbinutil')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    signoff=HW/'coexist_signoff.pass';timing=HW/'coexist_timing_summary.txt';audit=HW/'coexist_preservation_audit.json'
    if not signoff.is_file() or not timing.is_file():raise RuntimeError('Run routed signoff after successful build first')
    if 'All user specified timing constraints are met.' not in timing.read_text():raise RuntimeError('Timing not passed')
    if not json.loads(audit.read_text())['passed']:raise RuntimeError('Original OFDM preservation audit not passed')
    bit_path=HW/'ofdm_dpu_project/project_3.runs/impl_1/design_1_wrapper.bit'
    if signoff.stat().st_mtime<bit_path.stat().st_mtime:raise RuntimeError('Signoff predates bitstream')
    meta=json.loads((a.metadata/'manifest.json').read_text());bd=Path(meta['source_bd'])
    if sha(bd)!=meta['source_bd_sha256']:raise RuntimeError('Metadata source BD changed; regenerate metadata')
    if bd.stat().st_mtime>bit_path.stat().st_mtime:raise RuntimeError('BD newer than bitstream')
    with zipfile.ZipFile(HW/'lab7_dpu_coexist.xsa') as z:
        names=[n for n in z.namelist() if n.endswith('.bit')]
        if len(names)!=1:raise RuntimeError('Ambiguous XSA bitstream')
        bit=z.read(names[0]);hwh=z.read('design_1.hwh')
    if bit!=bit_path.read_bytes():raise RuntimeError('XSA bit differs from implemented bit')
    r=ET.fromstring(hwh);modules={m.get('FULLNAME'):m for m in r.iter('MODULE')}
    dpus=[m for m in modules.values() if m.get('MODTYPE')=='DPUCZDX8G']
    if len(dpus)!=1 or dpus[0].get('FULLNAME')!='/DPUCZDX8G_1':raise RuntimeError('Expected exactly the new single DPU')
    def base(module):
        values=[int(p.get('VALUE'),0) for p in module.findall('./PARAMETERS/PARAMETER') if p.get('NAME')=='C_BASEADDR']
        if len(values)!=1:raise RuntimeError('Control base is not unique for '+module.get('FULLNAME'))
        return values[0]
    if base(dpus[0])!=int(meta['dpu_control_base'],0) or base(modules['/dpu_irq_controller'])!=int(meta['interrupt_controller_base'],0):raise RuntimeError('HWH and metadata control addresses disagree')
    ranges=[n for n in dpus[0].iter('MEMRANGE') if n.get('MASTERBUSINTERFACE') in ['M_AXI_GP0','M_AXI_HP0','M_AXI_HP2']]
    if len(ranges)!=3 or any(int(n.get('BASEVALUE'),0)!=0 or int(n.get('HIGHVALUE'),0)!=0x7fffffff or n.get('SLAVEBUSINTERFACE')!='S_AXI_HP0_FPD' for n in ranges):raise RuntimeError('DPU memory mapping does not match one low-DDR HP0 bank')
    architecture=json.loads((HW/'coexist_dpu_arch.json').read_text())
    if not architecture['matches_compiled_model_target']:raise RuntimeError('DPU architecture target not verified')
    out=a.out
    if out.exists():raise RuntimeError('Use a new output directory; never overwrite an installed runtime')
    shutil.copytree(ROOT/'deployment/ofdm_payload',out,ignore=shutil.ignore_patterns('runtime.json','data','results','__pycache__'))
    overlay=out/'overlay';(overlay/'lab7.bit').write_bytes(bit);(overlay/'lab7.hwh').write_bytes(hwh)
    try:
        with (out/'xclbin_build.log').open('x') as log:
            subprocess.run([str(TOOL),'--input',str(a.metadata/'coexist.metadata-only.xclbin'),'--add-section','BITSTREAM:RAW:'+str(overlay/'lab7.bit'),'--output',str(overlay/'lab7.xclbin')],stdout=log,stderr=subprocess.STDOUT,check=True)
        manifest={name:sha(overlay/name) for name in ['lab7.bit','lab7.hwh','lab7.xclbin']}
        # Existing lab7 driver validates every listed overlay file, including xclbin.
        (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        driver=out/'lab7.py';text=driver.read_text()
        anchor='    ol = overlay(download=True)'
        if text.count(anchor)!=1:raise RuntimeError('Unexpected RF init source; review reuse patch')
        driver.write_text(text.replace(anchor,'    ol = loaded(require_state=False) if getattr(args, \'reuse_loaded_overlay\', False) else overlay(download=True)'))
        features=json.loads((out/'features.json').read_text());features['dpu_coexist']={'compute_units':1,'control_base':meta['dpu_control_base'],'interrupt_controller_base':meta['interrupt_controller_base'],'interrupt_id':meta['kernel_interrupt_id'],'firmware':'overlay/lab7.xclbin','runtime_execution_verified':False,'reuse_loaded_overlay_supported':True,'expected_fingerprint':architecture['fingerprint']}
        (out/'features.json').write_text(json.dumps(features,indent=2)+'\n')
        provenance={'hardware_runtime_verified':False,'build_workflow':'Native Vivado2024.2 plus essential XRT metadata sections; not a v++ link result',
          'overlay_sha256':manifest,'xsa_sha256':sha(HW/'lab7_dpu_coexist.xsa'),'bd_sha256':sha(bd),'timing_report_sha256':sha(timing),'signoff_sha256':sha(signoff),
          'firmware_binding':'Set XLNX_VART_FIRMWARE to the packaged overlay/lab7.xclbin for the legacy VART child only; do not overwrite global reference firmware',
          'remaining':'DAC-off DPU execution, hardware fingerprint, MMIO, then concurrent RF/AI validation'}
        (out/'coexist_provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
        print(json.dumps({'packaged':str(out.resolve()),'runtime_execution_verified':False,'hashes':manifest},indent=2))
    except Exception:
        (out/'INCOMPLETE_DO_NOT_DEPLOY').write_text('Packaging did not finish successfully.\n');raise
if __name__=='__main__':main()
