"""Package ONLY implemented, timing-passing application OFDM hardware."""
from pathlib import Path
import zipfile,hashlib,json,shutil,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1];hw=ROOT/'hardware'
timing=(hw/'payload_timing_summary.txt').read_text()
if 'All user specified timing constraints are met.' not in timing:
    raise RuntimeError('Timing has not passed; refuse deployment')
with zipfile.ZipFile(hw/'lab7_payload.xsa') as z:
    bits=[n for n in z.namelist() if n.endswith('.bit')]
    if len(bits)!=1:raise RuntimeError('Ambiguous bitstream')
    bit=z.read(bits[0]);hwh=z.read('design_1.hwh')
if bit!=(hw/'ofdm_payload_project/project_3.runs/impl_1/design_1_wrapper.bit').read_bytes():raise RuntimeError('Bit mismatch')
r=ET.fromstring(hwh);mods={m.get('FULLNAME'):m for m in r.iter('MODULE')}
ctrl=mods['/data_capture/test_memory_write_0'];tx=mods['/OFDM_TRX/tx_gen_0']
for m in [ctrl,tx]:
    ports={p.get('NAME'):p for p in m.iter('PORT')}
    if not {'app_payload','app_enable','app_toggle','app_ack','app_shift'}<=ports.keys():raise RuntimeError('Missing application interface')
source_paths=[hw/'lab7_control_narrow.v',hw/'tx_gen_tunable.v',
 hw/'ofdm_payload_project/project_3.srcs/sources_1/new/channelEst.v',
 hw/'ofdm_payload_project/project_3.srcs/constrs_1/new/timeing_constr.xdc']
implemented=hw/'ofdm_payload_project/project_3.runs/impl_1/design_1_wrapper.bit'
if any(p.stat().st_mtime>implemented.stat().st_mtime for p in source_paths):
    raise RuntimeError('Source newer than implemented bitstream; rebuild before deployment')
base=Path('/home/icclz1/FPGA_class/lab7_air_narrow');out=ROOT/'deployment/ofdm_payload'
shutil.copytree(base,out,ignore=shutil.ignore_patterns('runtime.json','data','results','__pycache__'),dirs_exist_ok=True)
(out/'overlay/lab7.bit').write_bytes(bit);(out/'overlay/lab7.hwh').write_bytes(hwh)
manifest={'lab7.bit':hashlib.sha256(bit).hexdigest(),'lab7.hwh':hashlib.sha256(hwh).hexdigest()}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
f=json.loads((out/'features.json').read_text());f.update(version=6,application_payload={'enabled_bit':12,'pre_ifft_shift_bits':[14,13],'bytes':16,'words_base':4,'generation_offset':20,'ack_offset':24,'padding_nibble':0,'word_order':'big-endian uint32 numeric values'})
(out/'features.json').write_text(json.dumps(f,indent=2)+'\n')
print(json.dumps(manifest,indent=2))


# Freeze provenance separately: strict runtime manifest stays bit/hwh only.
provenance={'tool':'Vivado 2024.2','bit_sha256':manifest['lab7.bit'],
 'xsa_sha256':hashlib.sha256((hw/'lab7_payload.xsa').read_bytes()).hexdigest(),
 'modified_source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths},
 'timing_report_sha256':hashlib.sha256((hw/'payload_timing_summary.txt').read_bytes()).hexdigest(),
 'channel_estimator':'Raw pilot EMA alpha=1/4' if 'channel_initialized' in source_paths[2].read_text() else 'Per-pilot direct estimate',
 'scope':'Modified sources listed; not an exhaustive dependency lock for vendor IP'}
(out/'build_provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
