"""Build metadata from validated coexist BD. Metadata-only output is NOT deployable."""
import argparse,json,re,subprocess,hashlib,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
TOOL=Path('/home/icclz1/Xilinx/Vitis/2024.2/bin/xclbinutil')

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args()
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    bd=json.loads((ROOT/'hardware/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd').read_text())['design']
    assert int(bd['components']['axi_smc']['parameters']['NUM_MI']['value'])==6
    segments=bd['addressing']['/zynq_ultra_ps_e_0']['address_spaces']['Data']['segments']
    control=segments['SEG_DPUCZDX8G_1_reg0'];irq=segments['SEG_dpu_irq_controller_Reg']
    base=int(control['offset'],16);irq_base=int(irq['offset'],16)
    assert base==0x80010000 and irq_base==0x80000000
    assert 'M_AXI_HPM0_LPD' in bd['components']['zynq_ultra_ps_e_0']['interface_ports']
    irq_ids=[]
    for net in bd['nets'].values():
        pins=net.get('ports',[])
        if 'DPUCZDX8G_1/interrupt' in pins:
            irq_ids += [int(m.group(1)) for pin in pins if (m:=re.fullmatch(r'dpu_irq_concat/In(\d+)',pin))]
    assert len(irq_ids)==1
    dpu_spaces=bd['addressing']['/DPUCZDX8G_1']['address_spaces']
    for master in ['M_AXI_GP0','M_AXI_HP0','M_AXI_HP2']:
        maps=list(dpu_spaces[master]['segments'].values())
        assert len(maps)==1 and int(maps[0]['offset'],16)==0 and maps[0]['range']=='2G'
        assert maps[0]['address_block'].endswith('HP0_DDR_LOW')
    ip={'ip_layout':{'m_count':'1','m_ip_data':[{'m_type':'IP_KERNEL','m_int_enable':'1','m_interrupt_id':str(irq_ids[0]),'m_ip_control':'AP_CTRL_HS','m_base_address':hex(base),'m_name':'DPUCZDX8G:DPUCZDX8G_1'}]}}
    mem={'mem_topology':{'m_count':'1','m_mem_data':[{'m_type':'MEM_DRAM','m_used':'1','m_sizeKB':'0x200000','m_tag':'HP0','m_base_address':'0x0'}]}}
    connectivity={'connectivity':{'m_count':'10','m_connection':[{'arg_index':str(i),'m_ip_layout_index':'0','mem_data_index':'0'} for i in range(3,13)]}}
    for name,data in [('ip_layout',ip),('mem_topology',mem),('connectivity',connectivity),('group_topology',{'group_topology':mem['mem_topology']}),('group_connectivity',{'group_connectivity':connectivity['connectivity']})]:
        (out/(name+'.json')).write_text(json.dumps(data,indent=2)+'\n')
    template=ROOT/'hardware/coexist_xclbin_template/embedded_metadata.xml'
    tree=ET.parse(template);root=tree.getroot();root.set('name','rfsoc4x2_ofdm_dpu')
    clocks=bd['components']['dpu_clocks']['parameters']
    main_mhz=float(clocks['CLKOUT1_REQUESTED_OUT_FREQ']['value'])
    dsp_mhz=float(clocks['CLKOUT2_REQUESTED_OUT_FREQ']['value'])
    assert main_mhz>0 and abs(dsp_mhz-2*main_mhz)<1e-6
    core=root.find('./platform/device/core');core.set('numComputeUnits','1');core.set('clockFreq',f'{main_mhz:g}MHz')
    for c in core.findall('./kernelClocks/clock'):c.set('frequency',f'{main_mhz:.6f}MHz')
    kernel=core.find('kernel');assert kernel.get('name')=='DPUCZDX8G'
    source=ET.parse(ROOT/'hardware/dpu_kernel_pack/kernel_xml/dpu/kernel.xml').getroot().find('kernel')
    for old,new in zip(kernel.findall('arg'),source.findall('args/arg')):
        for key in ['name','id','offset','size','addressQualifier']:assert old.get(key)==new.get(key)
    assert len(kernel.findall('arg'))==len(source.findall('args/arg'))==13
    for instance in list(kernel.findall('instance')):kernel.remove(instance)
    instance=ET.SubElement(kernel,'instance',name='DPUCZDX8G_1')
    ET.SubElement(instance,'addrRemap',base=hex(base),range='0x1000',port='S_AXI_CONTROL')
    for connection in list(core.findall('connection')):core.remove(connection)
    for port,endpoint in [('S_AXI_CONTROL','dpu_control_cc_M_AXI'),('M_AXI_GP0','dpu_memory_smc_S00_AXI'),('M_AXI_HP0','dpu_memory_smc_S01_AXI'),('M_AXI_HP2','dpu_memory_smc_S02_AXI')]:
        ET.SubElement(core,'connection',srcType='core',srcInst='OCL_REGION_0',srcPort=endpoint,dstType='kernel',dstInst='DPUCZDX8G_1',dstPort=port)
    tree.write(out/'embedded_metadata.xml',encoding='utf-8',xml_declaration=True)
    binary=out/'coexist.metadata-only.xclbin'
    args=[str(TOOL),'--target','hw','--output',str(binary)]
    for section,file,fmt in [('IP_LAYOUT','ip_layout.json','JSON'),('MEM_TOPOLOGY','mem_topology.json','JSON'),('CONNECTIVITY','connectivity.json','JSON'),('GROUP_TOPOLOGY','group_topology.json','JSON'),('GROUP_CONNECTIVITY','group_connectivity.json','JSON'),('EMBEDDED_METADATA','embedded_metadata.xml','RAW')]:
        args += ['--add-section',f'{section}:{fmt}:{out/file}']
    with (out/'build.log').open('x') as f:subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,check=True)
    with (out/'info.txt').open('x') as f:subprocess.run([str(TOOL),'--input',str(binary),'--info'],stdout=f,stderr=subprocess.STDOUT,check=True)
    manifest={'deployable':False,'reason':'No BITSTREAM section; firmware and hardware runtime not validated',
      'source_bd':str((ROOT/'hardware/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd').resolve()),
      'source_bd_sha256':hashlib.sha256((ROOT/'hardware/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd').read_bytes()).hexdigest(),
      'metadata_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob('*.json')},
      'dpu_control_base':hex(base),'interrupt_controller_base':hex(irq_base),'kernel_interrupt_id':irq_ids[0],
      'dpu_requested_main_mhz':main_mhz,'dpu_requested_dsp_mhz':dsp_mhz,
      'compute_units':1,'memory_banks':1,'memory_range_bytes':2**31,'kernel_argument_abi_matches_reference':True,
      'sections':'Created from essential sections; no stale second-CU system diagram or old reference bitstream copied'}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
