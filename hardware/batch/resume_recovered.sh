#!/usr/bin/env bash
set -eo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
build=$root/hardware/batch_work/native
run=$build/tmp/link/vivado/vpl/prj/prj.runs/impl_1
: "${VIVADO_SETTINGS:=/home/$USER/Xilinx/Vivado/2024.2/settings64.sh}"
: "${VITIS_SETTINGS:=/home/$USER/Xilinx/Vitis/2024.2/settings64.sh}"
source "$VIVADO_SETTINGS"
source "$VITIS_SETTINGS"
recovery=${BATCH_RECOVERY_DIR:-"$build/recovery"}
test -s "$recovery/recovered.dcp"
python3 - "$recovery" <<'PYVERIFY'
from pathlib import Path
import re,sys
text='\n'.join(p.read_text() for p in Path(sys.argv[1]).glob('*.log'))
matches=re.findall(r'RECOVERY_TIMING setup=(-?[0-9.]+) hold=(-?[0-9.]+)',text)
assert matches and all(float(v)>=0 for v in matches[-1]), matches
PYVERIFY
cp -n "$run/design_1_wrapper_routed.dcp" "$build/recovery/original_routed.dcp"
cp "$recovery/recovered.dcp" "$run/design_1_wrapper_routed.dcp"
# Reset only the failed bitstream step. Preserve the routed checkpoint.
vivado -mode batch -nolog -nojournal -source "$root/hardware/batch/reset_bitstream.tcl" -tclargs "$build/tmp/link/vivado/vpl/prj/prj.xpr"
cd "$build"
v++ --link --target hw --from_step vpl.impl --platform "$build/ofdm_batch.xsa" \
 --config "$root/hardware/ross_recovery/dpu_link.cfg" --save-temps --temp_dir "$build/tmp" \
 --log_dir "$build/logs" --output "$build/ofdm_batch.xclbin" "$root/hardware/dpu_kernel_pack/dpu_rfsoc4x2.xo"
bash "$root/hardware/batch/package.sh"
bash "$root/hardware/batch_work/check-and-benchmark.sh"
