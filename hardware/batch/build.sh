#!/usr/bin/env bash
set -e
root=$(cd "$(dirname "$0")/../.." && pwd)
build=${BATCH_BUILD_DIR:-$root/hardware/batch_work/native}
mkdir -p "$build"
: "${VIVADO_SETTINGS:=/home/$USER/Xilinx/Vivado/2024.2/settings64.sh}"
: "${VITIS_SETTINGS:=/home/$USER/Xilinx/Vitis/2024.2/settings64.sh}"
source "$VIVADO_SETTINGS"
source "$VITIS_SETTINGS"
portable=${BATCH_PLATFORM_SOURCE:?Set BATCH_PLATFORM_SOURCE to the portable repository hardware directory}
mkdir -p "$build/hardware"
cp -a "$portable"/ofdm_ross_platform_csa_lpd_irqfix "$portable"/rtl_dependencies "$portable"/*.v "$build/hardware/"
cd "$build"
vivado -mode batch -source "$root/hardware/batch/integrate.tcl" -tclargs hardware/ofdm_ross_platform_csa_lpd_irqfix/project_3.xpr "$build/ofdm_batch.xsa"
v++ --link --target hw --platform "$build/ofdm_batch.xsa" \
 --config "$root/hardware/ross_recovery/dpu_link.cfg" --save-temps --temp_dir "$build/tmp" \
 --log_dir "$build/logs" --output "$build/ofdm_batch.xclbin" "$root/hardware/dpu_kernel_pack/dpu_rfsoc4x2.xo"
