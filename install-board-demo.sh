#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
board=xilinx@${RFSOC_HOST:-192.168.3.1}
remote=/home/xilinx/fpga_class/edge_ai_traffic
notebooks=/home/xilinx/jupyter_notebooks/edge_ai_traffic_demo
ssh -o BatchMode=yes "$board" "mkdir -p '$remote/inputs' '$notebooks'; test -x /usr/local/share/pynq-venv/bin/python"
rsync -a board/run_live_ota_board.py board/run_payload_rf.py "$board:$remote/src/"
rsync -a board/ota_live_demo.ipynb src/live_ota_notebook.py results/final_demo/jupyter/ota_demo.html "$board:$notebooks/"
