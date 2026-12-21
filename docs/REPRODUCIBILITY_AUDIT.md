# Repository source and build coverage (expanded)

The repository now includes the engineering source, the exact measured release, model artifacts and hardware/runtime build entry points. The confirmed executable build path used the original engineering workstation and board. The portable scripts and source export have been added subsequently, and full clean-checkout implementation has not been rerun.

| Component | Included | External prerequisite |
|---|---|---|
| Live API, dashboard, notebook, payload, decode and plotting | Source, setup/start scripts, report and measured data | Python, SSH; AMD FFT C model binary from licensed tool distribution |
| OFDM platform | Verilog RTL, BD, XCI, XDC, XPR, Tcl, copied external RTL, archived extensible XSA parts | Vivado 2024.2 and board/IP catalog |
| DPU hardware | Tested DPU XO, configuration header, kernel XML and packaging Tcl; link config and build/signoff wrapper | AMD upstream encrypted DPU RTL distribution only if regenerating XO |
| Final hardware output | Actual BIT, HWH, Vitis XCLBIN, linked fixed XSA, timing/DRC/CDC reports, checksums | Matching RFSoC4x2/PYNQ board to run |
| YOLO26 | Course checkpoint, FP32 ONNX, INT8 quantized XModel, compiled XModel, quantization metadata, tensor spec, target architecture, quantizer and compiler scripts | Matching Vitis AI container; original 200 calibration images for re-quantization |
| XRT/VART/IRQ | ARM64 legacy user libraries, license, official VART packages, DTS, IRQ-application helper, loader | Base PYNQ OS with compatible XRT/ZOCL 2.17 kernel; kernel source/SD image not vendored |
| Evidence and specifications | PHY and model specification, final model/overlay checksums, measured EVM/BER/latency, raw normalized I/Q plots | Physical board for fresh RF testing |

See [BUILD_AND_DEPLOY.md](BUILD_AND_DEPLOY.md) for exact commands and limitations, [PHY_SPECIFICATION.md](PHY_SPECIFICATION.md) and [AI_MODEL_SPECIFICATION.md](AI_MODEL_SPECIFICATION.md) for parameters. The local 12 GB hardware build caches and generated intermediate runs are unnecessary for the archived XSA + XO link flow.

Validation completed in the expanded repository: artifact hashes, split-platform reconstruction, source file references, script syntax, static packaging audit (on exact original XCLBIN/XSA). The original course images were restored by hash and Vivado opened the copied project/BD successfully. See [BUILD_VALIDATION.md](BUILD_VALIDATION.md). Full new hardware build, cold SD provisioning, and independent remote RF receiver validation remain unverified.
