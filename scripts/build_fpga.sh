#!/usr/bin/env bash
# Link the verified extensible platform with the archived DPU kernel.
set -eo pipefail
cd -- "$(dirname -- "$0")/.."
root=$PWD
: "${XILINX_ROOT:=/home/$USER/Xilinx}"
source "$XILINX_ROOT/Vivado/2024.2/settings64.sh"
source "$XILINX_ROOT/Vitis/2024.2/settings64.sh"
# Set XILINXD_LICENSE_FILE in the caller if needed.
bash scripts/restore_platform.sh
run="$root/build/fpga"
mkdir -p "$run"
v++ --link --target hw --platform "$root/hardware/ross_recovery/ofdm_extensible_csa_lpd_irqfix.xsa" \
 --config "$root/hardware/ross_recovery/dpu_link.cfg" --save-temps --temp_dir "$run/tmp" \
 --log_dir "$run/logs" --output "$run/ofdm_dpu.xclbin" "$root/hardware/dpu_kernel_pack/dpu_rfsoc4x2.xo"
project="$run/tmp/link/vivado/vpl/prj/prj.xpr"
bit="$run/tmp/link/vivado/vpl/prj/prj.runs/impl_1/design_1_wrapper.bit"
vivado -mode batch -source hardware/ross_recovery/signoff_linked_coexist.tcl -tclargs "$project" "$bit" "$run/signoff"
vivado -mode batch -source hardware/ross_recovery/export_linked_fixed.tcl -tclargs "$project" "$run/linked_fixed.xsa"
arch=$(find "$run/tmp" -path '*/design_1_DPUCZDX8G_1_0/arch.json' -print -quit)
test -s "$arch"
python3 src/audit_linked_coexist.py --xclbin "$run/ofdm_dpu.xclbin" --xsa "$run/linked_fixed.xsa" --out "$run/audit"
python3 src/package_linked_coexist.py --audit "$run/audit" --signoff "$run/signoff" --xclbin "$run/ofdm_dpu.xclbin" --arch "$arch" --out "$root/deployment/rebuilt_$(date +%Y%m%dT%H%M%S)"
