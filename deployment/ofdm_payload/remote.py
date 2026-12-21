#!/usr/bin/env python3
"""Deploy/control Lab7 via any reachable SSH address (Ethernet, USB or Tailscale)."""
import argparse
from pathlib import Path
import shlex
import subprocess
import sys
BASE=Path(__file__).resolve().parent
REMOTE='/home/xilinx/fpga_class/lab7_air_narrow'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--host',default='100.109.2.34',help='RFSoC SSH address; Tailscale: 100.109.2.34')
p.add_argument('--user',default='xilinx')
p.add_argument('command',choices=['deploy','doctor','init','capture','status','stop','fetch'])
p.add_argument('args',nargs=argparse.REMAINDER)
a=p.parse_args()
if a.host.startswith('-') or a.user.startswith('-') or any(c.isspace() for c in a.host+a.user):
 p.error('Invalid SSH destination')
ssh=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=8','-o','ServerAliveInterval=10','-o','ServerAliveCountMax=3',a.user+'@'+a.host]
def run(cmd):
 subprocess.run(ssh+[shlex.join(cmd)],check=True)
try:
 if a.command=='deploy':
  run(['mkdir','-p',REMOTE+'/data'])
  subprocess.run(['rsync','-av','--exclude=runtime.json','--exclude=data/','--exclude=__pycache__/',
                  '-e','ssh -o BatchMode=yes -o ConnectTimeout=8',str(BASE)+'/',a.user+'@'+a.host+':'+REMOTE+'/'],check=True)
  run(['sudo','-n','env','BOARD=RFSoC4x2','/usr/local/share/pynq-venv/bin/python',REMOTE+'/lab7.py','doctor'])
 elif a.command=='fetch':
  dest=Path(a.args[0] if a.args else BASE/'captures')
  dest.mkdir(parents=True,exist_ok=True)
  subprocess.run(['rsync','-av','-e','ssh -o BatchMode=yes -o ConnectTimeout=8',a.user+'@'+a.host+':'+REMOTE+'/data/',str(dest)+'/'],check=True)
 else:
  run(['sudo','-n','env','BOARD=RFSoC4x2','/usr/local/share/pynq-venv/bin/python',REMOTE+'/lab7.py',a.command]+a.args)
except subprocess.CalledProcessError as e:
 sys.exit(e.returncode)
