# Repository source and build coverage

Scope of this repository: reproduce the Live Demo from another Linux host connected to the **already deployed RFSoC4x2**. The project has successfully demonstrated ARM/DPU/GPU + OFDM using the existing board overlay. A clean-board or clean-workstation hardware rebuild is a separate deliverable and has not been verified from this repository.

| Component | Present in repository | Additional dependencies / missing sources |
|---|---|---|
| Host Live API, dashboard, payload and CRC | `src/live_ota_service.py`, `src/ota_dashboard.html`, `src/payload.py`, `src/whitening.py`, `src/prepare_tx_records.py` | AMD FFT C model and compiled model_probe obtained separately (source probe in `fft/model_probe.cpp`) |
| Board Live controller | `board/run_live_ota_board.py`, `board/run_payload_rf.py`, notebook, install-board-demo.sh | Existing board Python runtime, RFSoC overlay and additional board-side modules |
| Host GPU | `src/infer_onnx.py`, setup-gpu.sh | NVIDIA driver/CUDA/cuDNN and course ONNX/manifest copied from already deployed board |
| DPU inference | Board control script | `src/infer_dpu.py`, `src/yolo_raw_decode.py`, DPU VART runtime and compiled XModel currently on board/local project, not in repository |
| FPGA hardware | Overlay manifest with checksums | Lab7 RTL/base BD/XDC and IP, modified OFDM RTL, Vivado Tcl, DPU RTL/kernel XO, extensible XSA, Vitis link configuration, implementation reports and final overlay not included |
| Device Tree and XRT | Existing board dependency | IRQ overlay DTS/DTBO, activation script, legacy VART-compatible XRT user space and board configuration not included |
| AI model development | Host GPU runtime | Course checkpoint, 200 calibration images, quantizer and compiler workflow, DPU arch fingerprint configuration and compiled model not included |
| Reporting | `ppt/material`, `docs/live_benchmark`, scripts for plot regeneration and original normalized evaluation I/Q | Full raw RF capture logs and full implementation build directories remain local |

## Local engineering source inventory

These files exist on the original engineering workstation, under `/home/icclz1/FPGA_class/edge_ai_traffic` unless specified. Paths are an inventory, not a portable rebuild procedure.

- Base Lab7 project: `/home/icclz1/FPGA_class/lab7/project_3`.
- Modified RTL: `hardware/lab7_control_narrow.v`, `hardware/tx_gen_tunable.v`, `hardware/channelEst_ema_csa.v`.
- Vivado Tcl: `hardware/assemble_coexist.tcl`, `hardware/build_payload.tcl`, `hardware/prepare_payload_project.tcl`, `hardware/ross_recovery/export_csa_lpd_irqfix.tcl`, `hardware/ross_recovery/signoff_linked_coexist.tcl`.
- Vitis integration: `hardware/ross_recovery/ofdm_extensible_csa_lpd_irqfix.xsa`, `hardware/dpu_kernel_pack/dpu_rfsoc4x2.xo`, `hardware/ross_recovery/dpu_link.cfg`, `hardware/ross_recovery/vpp_link_csa_lpd_irqfix/`.
- Board deployment: `src/package_linked_coexist.py`, `src/pynq_coexist_loader.py`, `deployment/coexist_vitis2024_2_csa_lpd_irqfix/`.
- IRQ mapping: `hardware/ross_recovery/vpp_link_csa_lpd_irqfix/zocl-direct-irq.dts`, `apply_irq_overlay.sh`.
- Model preparation and inference: `src/prepare_models.py`, `src/infer_dpu.py`, `src/yolo_raw_decode.py`, `models/course_quantized/`, `models/course_compiled/`.
- Tools: Vivado/Vitis 2024.2, Vitis AI 3.5 for model preparation, VART 2.5 with isolated legacy XRT userspace; board XRT/ZOCL 2.17.

The complete local hardware project is approximately 12 GB including generated runs. A full rebuild package would need a source-only export with relative paths, board/tool prerequisites, legally distributable IP and course-model inputs, a reproducible build order, and verification on a clean checkout. The current public repository contains the existing-board demo path and measured report material; full hardware regeneration is not represented as supported.
