"""Separate PYNQ/current XRT overlay loading from VART/legacy XRT child process."""
import os,sys,subprocess,fcntl
from pathlib import Path
root=Path(__file__).resolve().parents[1]
lock=open('/tmp/lab7-sd.lock','w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
base=dict(os.environ);base['BOARD']='RFSoC4x2';base['XILINX_XRT']='/usr'
pynq='/usr/local/share/pynq-venv/bin/python'
stop='import sys;sys.path.insert(0,"/home/xilinx/fpga_class/lab7_air_narrow");import lab7;lab7.stop()'
load=f'import sys;sys.path.insert(0,"{root}/src");from vendor_dpu import DpuOverlay;DpuOverlay("{root}/hardware/dpu_reference/dpu.bit");print("DPU_LOADED",flush=True)'
restore='import sys;sys.path.insert(0,"/home/xilinx/fpga_class/lab7_air_narrow");import lab7;lab7.overlay(download=True);lab7.stop()'
try:
    subprocess.run([pynq,'-c',stop],env=base,check=True)
    subprocess.run([pynq,'-c',load],env=base,check=True)
    env=dict(base);build=Path('/home/xilinx/fpga_class/edge_ai_xrt213_build/runtime_src/core')
    env['LD_LIBRARY_PATH']=str(build/'edge/user')+':'+str(build/'common')
    subprocess.run(['/usr/bin/python3',str(root/'src/dpu_runtime_smoke.py')],env=env,check=True,timeout=120)
finally:
    subprocess.run([pynq,'-c',restore],env=base,check=True)
