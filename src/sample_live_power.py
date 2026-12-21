import argparse, subprocess, time, json, urllib.request
from pathlib import Path
parser=argparse.ArgumentParser(description='Sample RFSoC INA220 rails and NVIDIA GPU power during Live benchmark')
parser.add_argument('out',type=Path)
parser.add_argument('--host',default='192.168.3.1')
args=parser.parse_args()
out=args.out
while True:
    t=time.time()
    try:
        state=json.load(urllib.request.urlopen('http://127.0.0.1:8765/api/status',timeout=3))
        board=subprocess.check_output(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=3','xilinx@'+args.host,'for i in /sys/class/hwmon/hwmon*; do cat "$i/power1_input" 2>/dev/null; done'],text=True,timeout=5)
        gpu=subprocess.check_output(['nvidia-smi','--query-gpu=power.draw','--format=csv,noheader,nounits'],text=True,timeout=5)
        row=dict(t=t,job=state.get('job'),backend=state.get('backend'),status=state['status'],board_rails_w=[int(x)/1e6 for x in board.split()],gpu_w=float(gpu.strip()))
        with out.open('a') as f: f.write(json.dumps(row)+'\n')
    except Exception as e: print(str(e),flush=True)
    time.sleep(max(0,2-(time.time()-t)))
