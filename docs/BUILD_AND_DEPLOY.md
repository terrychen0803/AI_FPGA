# Hardware, AI and runtime reproduction

## 1. Exact verified release

`deployment/coexist_vitis2024_2_csa_lpd_irqfix/overlay/` contains the actual BIT/HWH/Vitis XCLBIN used in the final nine Live sessions. It also includes the signed implementation evidence, manifest and board runtime. `hardware/ross_recovery/linked_fixed.xsa` is the exported final XSA; the 110 MiB extensible input XSA is stored as three Git-size-safe parts under `hardware/ross_recovery/platform_parts/`.

```bash
python3 scripts/verify_artifacts.py
bash scripts/restore_platform.sh
```

The verification checks hashes against the original artifact/model manifests. The restored XSA is byte-identical to the original (not a new generated artifact). Exact board overlay and compiled model are included; calibration images and the AMD-provided encrypted upstream DPU RTL/C model are external source prerequisites. The generated DPU kernel XO is included.

## 2. FPGA build

Tools: licensed Vivado 2024.2, Vitis 2024.2, RFSoC4x2 board definition, target part xczu48dr-ffvg1517-2-e. Set `XILINX_ROOT` to the installation containing Vivado/2024.2 and Vitis/2024.2; set `XILINXD_LICENSE_FILE` appropriately on your workstation (license content is not stored).

```bash
export XILINX_ROOT=/path/to/Xilinx
export XILINXD_LICENSE_FILE=/path/to/license.lic
bash scripts/build_fpga.sh
```

The portable wrapper links the archived extensible XSA and DPU XO with the real Vitis configuration, invokes routed signoff, exports linked XSA, audits AXI/IRQ/memory metadata and packages a new runtime. It does not load the board. The wrapper is newly made portable; full place-and-route from this checkout has not yet been rerun.

For modifying the base platform, open `hardware/ofdm_ross_platform_csa_lpd_irqfix/project_3.xpr` in Vivado 2024.2. The project includes the final OFDM source RTL, XDC, BD, XCI, wrapper, external RTL dependencies copied locally and original platform Tcl. The supported portable platform export script is:

```bash
vivado -mode batch -source hardware/ross_recovery/export_csa_lpd_irqfix.tcl
```

This regenerates the platform XSA from the source project. Vivado 2024.2 successfully opened the portable project and BD in a fresh temporary location; see [BUILD_VALIDATION.md](BUILD_VALIDATION.md) for the exact checks and warnings. Historical Tcl files are included for engineering provenance; many retain original workstation paths. The portable entry points above have static validation but no fresh full Vivado run. The archived XSA is the reliable input for the current link recipe.

DPU kernel directory includes original packaging Tcl, XML, configuration header and the tested XO. The upstream encrypted DPUCZDX8G TRD 2022.1 distribution is supplied by AMD; obtain through licensed AMD distribution when rebuilding the XO. The existing generated XO avoids that download for the normal hardware-link path. DPU configuration source is [DPU-PYNQ](https://github.com/Xilinx/DPU-PYNQ) commit `b2e018e8a6e4b93a1d793e02aa4c58ebd9d0f143`. Use matching packaging scripts and configuration in `hardware/dpu_kernel_pack`.

## 3. AI model

See [AI_MODEL_SPECIFICATION.md](AI_MODEL_SPECIFICATION.md). Checkpoint, exported ONNX, calibrated INT8 graph, quantization metadata, DPU architecture descriptor and compiled XModel are included. To regenerate, use the identified Vitis AI 3.5 CPU container and original course calibration images matching the hash manifest.

```bash
bash scripts/quantize_model.sh /path/to/calibration
bash scripts/compile_model.sh build/model_compiled
```

The second command compiles the archived quantized model; for newly quantized outputs pass the new XModel as the second argument. No course calibration image collection is published with the repository. Reconstruct exact files from the course archive using `python3 scripts/restore_course_images.py /path/to/val_images.zip` (optional `--bus-image` for the recorded bus.jpg).

## 4. Board runtime and IRQ

`runtime/xrt213` includes the original aarch64 XRT 2.13 isolated user libraries and license, from Xilinx/XRT commit `f5505e402c2ca1ffe45eb6d3a9399b23a0dc8776` (https://github.com/Xilinx/XRT). `runtime/vart25` contains the original official ARM64 VART/XIR/unilog/target-factory packages. Keep the PYNQ system XRT/ZOCL 2.17 environment and its matching kernel. Do not replace kernel modules with the userspace libraries. Board kernel during measured run: 6.6.10-xilinx-v2024.1-gf467d9c9097e.

`runtime/irq/zocl-direct-irq.dts` describes the exact slot mapping, with slot 1 SPI 104 (GIC 136). The archived helper verifies the IRQ map before rebinding ZOCL. It requires configfs, dtc and a quiescent board. This operation changes a live hardware runtime and is not needed if the correct overlay is already active.

```bash
# Stage source/assets on an already provisioned PYNQ board; does not program the FPGA.
bash scripts/stage_board_assets.sh
# On RFSoC, when setting up a new boot with no active RF job:
cd ~/fpga_class/edge_ai_traffic/irq
dtc -@ -I dts -O dtb -o zocl-direct-irq.dtbo zocl-direct-irq.dts
sudo bash apply_irq_overlay.sh
```

The current demo deployment was verified after the IRQ correction, with the same image for DPU and OFDM. A fresh SD image still requires the PYNQ 3.1.1 Python environment, board SSH, appropriate kernel and XRT, Python ARM dependencies and installation of official VART packages, plus the original AMD FFT model on the Host. Use the existing live setup and Jupyter steps in README. No password, license file, private SSH key, kernel source tree or original course image archive is required in Git.

For the RF standard and packet definitions see [PHY_SPECIFICATION.md](PHY_SPECIFICATION.md).
