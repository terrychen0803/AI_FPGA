#!/usr/bin/env bash
# Run inside matching Vitis AI 3.5 container, with Ultralytics 8.4.78 installed.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
calibration=${1:?Pass the original calibration image directory}
python vendor/course_yolo26/quantize_yolo26n.py --model vendor/course_yolo26/best.pt --data "$calibration" --imgsz 640 --batch-size 1 --subset-len 200 --device cpu --output-dir build/model_quantized
