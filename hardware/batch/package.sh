#!/usr/bin/env bash
set -eo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root"
build="${BATCH_BUILD_DIR:-$root/hardware/batch_work/native}"
vpl="$build/tmp/link/vivado/vpl/prj"
: "${VIVADO_SETTINGS:=/home/$USER/Xilinx/Vivado/2024.2/settings64.sh}"
: "${VITIS_SETTINGS:=/home/$USER/Xilinx/Vitis/2024.2/settings64.sh}"
source "$VIVADO_SETTINGS"
source "$VITIS_SETTINGS"
test -s "$build/ofdm_batch.xclbin"
vivado -mode batch -source hardware/ross_recovery/signoff_linked_coexist.tcl -tclargs \
 "$vpl/prj.xpr" "$vpl/prj.runs/impl_1/design_1_wrapper.bit" "$build/signoff"
vivado -mode batch -source hardware/ross_recovery/export_linked_fixed.tcl -tclargs \
 "$vpl/prj.xpr" "$build/linked_fixed.xsa"
arch=$(find "$build/tmp" -path '*/design_1_DPUCZDX8G_1_0/arch.json' -print -quit)
test -s "$arch"
python3 src/audit_linked_coexist.py --xclbin "$build/ofdm_batch.xclbin" --xsa "$build/linked_fixed.xsa" --out "$build/audit"
dest="$root/deployment/coexist_batch_candidate"
python3 src/package_linked_coexist.py --audit "$build/audit" --signoff "$build/signoff" \
 --xclbin "$build/ofdm_batch.xclbin" --arch "$arch" --out "$dest"
python3 - "$dest" <<'PY'
import json,sys
from pathlib import Path
import xml.etree.ElementTree as ET
root=Path(sys.argv[1])
hwh=ET.parse(root/'overlay/lab7.hwh')
dma=[m for m in hwh.iter('MODULE') if m.get('INSTANCE')=='rx_dma' and m.get('MODTYPE')=='axi_dma']
assert len(dma)==1, 'RX DMA missing from HWH'
assert any(r.get('ADDRESSBLOCK')=='HP1_DDR_LOW' for r in dma[0].iter('MEMRANGE')), 'RX DMA does not map to HP1 DDR'
features=root/'features.json'
obj=json.loads(features.read_text())
obj['batch_dma']={'queue_slots':128,'slot_words':8,'dma_instance':'rx_dma'}
features.write_text(json.dumps(obj,indent=2)+'\n')
PY
