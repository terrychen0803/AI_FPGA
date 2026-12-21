#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
board=xilinx@${RFSOC_HOST:-192.168.3.1}
remote=/home/xilinx/fpga_class/edge_ai_traffic
notebooks=/home/xilinx/jupyter_notebooks/edge_ai_traffic_demo
ssh -o BatchMode=yes "$board" "mkdir -p '$remote/inputs' '$notebooks'; test -x /usr/local/share/pynq-venv/bin/python"
runtime=${RFSOC_LIVE_RUNTIME:-coexist_vitis2024_2_csa_lpd_irqfix}
rsync -a board/run_live_ota_board.py board/run_payload_rf.py src/ofdm_batch_dma.py src/decode_ofdm.py src/payload.py src/infer_dpu.py src/cold_start.py src/run_coexist_dpu_check.py src/pynq_coexist_loader.py "$board:$remote/src/"
rsync -a runtime/irq/ "$board:$remote/irq/"
# Copies the files only; loading the FPGA image is a separate, deliberate step.
rsync -a "deployment/$runtime" "$board:$remote/deployment/"
rsync -a board/ota_live_demo.ipynb board/edge_ai_ota_dashboard.ipynb src/live_ota_notebook.py src/edge_ai_dashboard.py results/final_demo/jupyter/ota_demo.html "$board:$notebooks/"
rsync -a board/jupyter_assets/ "$board:$notebooks/assets/"
