# Expanded repository verification (2026-12-21)

| Check | Outcome |
|---|---|
| Hash of final BIT/HWH/XCLBIN | PASS, matches original release manifest |
| Live board deployment manifest over USB Ethernet SSH | PASS, byte-identical to bundled release manifest |
| Original extensible XSA reconstructed from three parts | PASS, SHA-256 equals original XSA |
| Original checkpoint, exported ONNX, compiled XModel | PASS, SHA-256 equals original manifests |
| Original course validation archive restoration | PASS, all 200 exact calibration images and all six benchmark images restored from original supplied inputs |
| Portable Vivado project source reference check | PASS, every active XPR File path exists |
| Vivado 2024.2 open project and open BD in separate writable temporary directory | PASS, design_1 opened; validate_bd_design returned existing validated status (BD 5-320, no fresh forced validation) |
| Linked artifact audit with Vitis xclbinutil | PASS, one CU, 6 original OFDM segments, HPM control 0x80010000, HP0/HP2/HP3, PS DDR widths, GIC 136, DT SPI 104 |
| Shell / Python script parse | PASS |
| Fresh clean checkout complete synthesis/place-and-route | Not rerun |
| Fresh model quantize/compile with portable wrapper | Not rerun |
| Fresh SD-card installation and independent remote RF receiver | Not rerun |

The final overlay provenance records the state at packaging, when runtime verification was pending. Subsequent same-image physical execution and nine Live runs are documented in [LIVE_GPU_BENCHMARK.md](LIVE_GPU_BENCHMARK.md). These files retain original hashes and are not edited to retroactively change the packaging status.

Vivado emitted BD 41-1287 warnings for an associated interface named SLOT_0_AXI not found for a clock port. These warnings are retained as observations in the portable open check; the archived release had passed routed implementation and later real execution. A new hardware rebuild must obtain its own implementation signoff.
