#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/../hardware/ross_recovery"
target=ofdm_extensible_csa_lpd_irqfix.xsa
if test -f "$target"; then sha256sum -c platform_parts/SHA256SUM; exit; fi
cat platform_parts/"$target".part[0-9][0-9] > "$target.tmp"
read -r expected _ < platform_parts/SHA256SUM
echo "$expected  $target.tmp" | sha256sum -c -
mv "$target.tmp" "$target"
