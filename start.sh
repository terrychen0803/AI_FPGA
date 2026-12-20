#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
test -s results/final_demo/jupyter/ota_demo.html
exec .venv/bin/python src/live_ota_service.py
