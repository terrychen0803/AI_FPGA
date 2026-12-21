#!/usr/bin/env bash
# Run inside matching Vitis AI 3.5 PyTorch CPU container.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
out=${1:-build/model_compiled}
model=${2:-models/course_quantized/YoloRawHeadWrapper_int.xmodel}
mkdir -p "$out"
vai_c_xir -x "$model" -a models/arch.json -o "$out" -n yolo26_person
