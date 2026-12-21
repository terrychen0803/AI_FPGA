#!/usr/bin/env bash
# Stage the verified runtime files; no FPGA load, module replacement, or reboot.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
board=xilinx@${RFSOC_HOST:-192.168.3.1}
remote=/home/xilinx/fpga_class/edge_ai_traffic
python3 scripts/verify_artifacts.py
ssh -o BatchMode=yes "$board" "mkdir -p '$remote/deployment' '$remote/models' '$remote/src' '$remote/inputs' /home/xilinx/fpga_class/edge_ai_xrt213_build/runtime_src/core"
rsync -a deployment/coexist_vitis2024_2_csa_lpd_irqfix "$board:$remote/deployment/"
rsync -a models/course_compiled models/course_model_manifest.json models/yolo26_course_person_640.onnx "$board:$remote/models/"
rsync -a src/*.py "$board:$remote/src/"
rsync -a runtime/xrt213/common runtime/xrt213/edge "$board:/home/xilinx/fpga_class/edge_ai_xrt213_build/runtime_src/core/"
rsync -a runtime/irq "$board:$remote/"
rsync -a runtime/vart25 "$board:$remote/"

if test -f images/bus.jpg; then
    ssh -o BatchMode=yes "$board" "mkdir -p '$remote/images'"
    rsync -a images/*.jpg "$board:$remote/images/"
fi
