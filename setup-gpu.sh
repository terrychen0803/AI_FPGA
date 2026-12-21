#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
board=xilinx@${RFSOC_HOST:-192.168.3.1}
remote=/home/xilinx/fpga_class/edge_ai_traffic
mkdir -p models
rsync -a -e 'ssh -o BatchMode=yes -o ConnectTimeout=8' "$board:$remote/models/yolo26_course_person_640.onnx" "$board:$remote/models/course_model_manifest.json" models/
python3 -m venv .gpu-venv
.gpu-venv/bin/python -m pip install 'numpy<2' opencv-python-headless==4.10.0.84 onnxruntime-gpu==1.20.2
echo 'Configure CUDA/cuDNN libraries through RFSOC_GPU_LIBS if required by your NVIDIA runtime.'
