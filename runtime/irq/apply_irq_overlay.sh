#!/usr/bin/env bash
set -euo pipefail
d=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
device=axi:zyxclmm_drm
driver=/sys/bus/platform/drivers/zocl-drm
overlay=/sys/kernel/config/device-tree/overlays/lab7-direct-irq
test "$(id -u)" = 0
test "$(cat /sys/module/zocl/refcnt)" = 0
if fuser /dev/dri/renderD128 >/dev/null 2>&1; then exit 1; fi
test ! -e "$overlay"
if grep -E 'GICv2 +13[67] ' /proc/interrupts; then exit 1; fi
rebind() {
    if test -d "$overlay"; then rmdir "$overlay" || true; fi
    if test ! -L "$driver/$device"; then printf '%s' "$device" > "$driver/bind"; fi
}
trap rebind ERR
printf '%s' "$device" > "$driver/unbind"
mkdir "$overlay"
cat "$d/zocl-direct-irq.dtbo" > "$overlay/dtbo"
test "$(cat "$overlay/status")" = applied
python3 - <<'PY'
from pathlib import Path
import struct
node = Path('/sys/firmware/devicetree/base/axi/zyxclmm_drm')
assert struct.unpack('>6I',(node/'interrupts').read_bytes()) == (0,105,4,0,104,4)
assert struct.unpack('>I',(node/'interrupt-parent').read_bytes())[0] == 5
print('DT confirmed ZOCL slot 1 -> GIC 136, slot 0 unused')
PY
printf '%s' "$device" > "$driver/bind"
udevadm settle
test -c /dev/dri/renderD128
trap - ERR
