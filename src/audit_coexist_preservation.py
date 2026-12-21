"""Audit baseline OFDM addressing and top-level net endpoints in the coexist BD."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
old=json.loads((ROOT/'hardware/ofdm_payload_project/project_3.srcs/sources_1/bd/design_1/design_1.bd').read_text())['design']
new=json.loads((ROOT/'hardware/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd').read_text())['design']
oldsegs=old['addressing']['/zynq_ultra_ps_e_0']['address_spaces']['Data']['segments']
newsegs=new['addressing']['/zynq_ultra_ps_e_0']['address_spaces']['Data']['segments']
checks={name:newsegs.get(name)==seg for name,seg in oldsegs.items()}
for key in ['nets','interface_nets']:
    missing=[]
    for name,net in old[key].items():
        endpoints=set(net.get('ports',[]))
        if endpoints and not any(endpoints<=set(v.get('ports',[])) for v in new[key].values()):missing.append(name)
    checks[key+'_missing_original_connections']=missing
checks['original_axi_smc_num_mi_unchanged']=old['components']['axi_smc']['parameters']['NUM_MI']['value']==new['components']['axi_smc']['parameters']['NUM_MI']['value']=='6'
passed=all(checks[k] for k in oldsegs) and not checks['nets_missing_original_connections'] and not checks['interface_nets_missing_original_connections'] and checks['original_axi_smc_num_mi_unchanged']
report={'passed':passed,'original_cpu_address_segments':len(oldsegs),'checks':checks,'added_addresses':{k:v for k,v in newsegs.items() if k not in oldsegs},'scope':'Original OFDM CPU segments, top-level net endpoints and six-way AXI fabric preserved; not synthesis/timing/runtime proof'}
(ROOT/'hardware/coexist_preservation_audit.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
if not passed:raise SystemExit(1)
