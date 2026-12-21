#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
host=${RFSOC_HOST:-192.168.3.1}
board=xilinx@$host
ssh_args=(-o BatchMode=yes -o ConnectTimeout=8)
fft=${RFSOC_FFT_DIR:-"$PWD/fft"}
remote=/home/xilinx/fpga_class/edge_ai_traffic
runtime_name=${RFSOC_LIVE_RUNTIME:-coexist_vitis2024_2_csa_lpd_irqfix}
runtime=$remote/deployment/$runtime_name
notebooks=/home/xilinx/jupyter_notebooks/edge_ai_traffic_demo
ssh "${ssh_args[@]}" "$board" "sudo -n true && test -x /usr/local/share/pynq-venv/bin/python && test -x /home/xilinx/fpga_class/edge_ai_traffic_venv/bin/python && test -f '$remote/models/yolo26_course_person_640.onnx' && test -f '$remote/models/course_compiled/yolo26_person.xmodel' && test -f '$remote/models/course_model_manifest.json' && test -f '$runtime/overlay/lab7.xclbin' && test -d '$notebooks/assets'"
cmp "deployment/$runtime_name/manifest.json" <(ssh "${ssh_args[@]}" "$board" "cat '$runtime/manifest.json'")
test -x "$fft/model_probe" || { echo 'Missing AMD FFT model_probe. See README.md.' >&2; exit 1; }
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
assets=results/final_demo/jupyter/assets
mkdir -p "$assets"
rsync -a -e 'ssh -o BatchMode=yes -o ConnectTimeout=8' "$board:$notebooks/assets/" "$assets/"
.venv/bin/python src/render_ota_dashboard.py --assets "$assets" --out results/final_demo/jupyter/ota_demo.html
echo 'Setup ready. Run bash start.sh.'
