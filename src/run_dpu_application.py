"""Separate PYNQ/current XRT overlay loading from VART/legacy XRT child process."""
import os,sys,subprocess,fcntl,argparse
from pathlib import Path
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--repeats',type=int,default=6)
args=parser.parse_args()
lock=open('/tmp/lab7-sd.lock','w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
base=dict(os.environ);base['BOARD']='RFSoC4x2';base['XILINX_XRT']='/usr'
pynq='/usr/local/share/pynq-venv/bin/python'
stop='import xrfdc;from pynq import PL,Overlay;o=Overlay(PL.bitfile_name,download=False);rf=getattr(o,"usp_rf_data_converter_0",None);[rf.dac_tiles[i].ShutDown() for i in [0,2]] if rf is not None else None;print("RF_OFF_BEFORE_DPU",flush=True)'
load=f'import sys;sys.path.insert(0,"{root}/src");from vendor_dpu import DpuOverlay;DpuOverlay("{root}/hardware/dpu_reference/dpu.bit");print("DPU_LOADED",flush=True)'
restore='import sys;sys.path.insert(0,"/home/xilinx/fpga_class/lab7_air_narrow");import lab7;lab7.overlay(download=True);lab7.stop()'
try:
    subprocess.run([pynq,'-c',stop],env=base,check=True)
    subprocess.run([pynq,'-c',load],env=base,check=True)
    env=dict(base);build=Path('/home/xilinx/fpga_class/edge_ai_xrt213_build/runtime_src/core')
    env['LD_LIBRARY_PATH']=str(build/'edge/user')+':'+str(build/'common')
    command=[str(root.parent/'edge_ai_traffic_venv/bin/python'),str(root/'src/infer_dpu.py'),
      '--model',str(root/'models/course_compiled/yolo26_person.xmodel'),
      '--manifest',str(root/'models/course_model_manifest.json'),
      '--images',str(root/'images/bus.jpg')]+[str(root/'images'/('traffic_%02d.jpg'%i)) for i in range(1,6)]+[
      '--out',args.out, '--warmup','3','--repeats',str(args.repeats)]
    subprocess.run(command,env=env,check=True,timeout=300)
finally:
    subprocess.run([pynq,'-c',restore],env=base,check=True)
