# Final report figures

All plots use the actual measured YOLO26 and OFDM experiments. PNG (300 dpi for performance plots), SVG, and PDF versions are provided. Design diagrams are editable in [Design_Flow.drawio](Design_Flow.drawio); see [DESIGN_FLOW.md](DESIGN_FLOW.md) for the lecture-to-project correspondence and engineering explanation.

| Figure | Caption / measurement scope |
|---|---|
| 06 | YOLO26 inference pipeline P50/P95 and loop-wall FPS, 100 runs per backend, six input images, batch 1. FP32 ARM/GPU vs INT8 DPU. |
| 07 | End-to-end elapsed time from browser Start (all six board-side images ready) to CRC PASS display. Cold first record n=3; remaining records n=15, including batch startup and queue time. |
| 08 | Mean sampled RFSoC nine monitored INA220 rails and host GPU board telemetry, approximately 2-second sampling. GPU idle power is included for ARM and DPU. No wall-power measurement. |
| 09 | Sampled interval energy divided by successful application records. ARM first run omitted from energy because sampling began late; remaining two ARM, three DPU and three GPU sessions. Partial component energy only; no total system energy ranking. |
| 10 | 16-QAM constellation, all locked application evaluation data symbols across three sessions per backend. Pilot-only gain fit and phase lock; transmitted payload used for reference evaluation after synchronization. EVM pooled from symbol error/reference energy. BER counts repeated snapshot bits. Each backend delivered 18/18 unique CRC records. |
| 11 | Empirical normalized error density of the same evaluation symbols. |

The primary RF test is DAC B → antenna → ADC C, 500 MHz, on one RFSoC4x2. These plots do not establish independent remote receiver performance or an independent-trials link BER. Cold/continuous latency differences are affected by RF reference recalibration. Separate inference precision and detection-accuracy differences have not been evaluated with mAP.

Recreate the plots from the bundled sanitized benchmark summary and actual post-equalization I/Q symbols:

```bash
python3 -m pip install numpy matplotlib
python3 ppt/material/plot_ieee_results.py
```

See [Live benchmark](../../docs/LIVE_GPU_BENCHMARK.md) and [repository coverage](../../docs/REPRODUCIBILITY_AUDIT.md).

## PHY and model specifications

| Asset | Contents |
|---|---|
| [12 PHY specification](12_phy_specification.pdf) | Implemented RF, sampling, FFT, pilot/data bins, modulation, nominal bit rates and OFDM frame layout |
| [13 YOLO26 architecture](13_yolo26_architecture.pdf) | Backbone L0–L10, neck L11–L22, Detect L23 and deployment outputs |
| [14 Layer parameters](14_yolo26_layer_parameters.pdf) | 24 logical layers, incoming connections, output sizes, checkpoint and fused parameter counts |
| [15 DPU tensor shapes](15_yolo26_dpu_tensors.pdf) | Six actual VART output tensors and their dequantization scales |

PNG, SVG and PDF versions are available. The PHY table was checked against the deployed HWH, runtime features and transmit RTL. Rates are nominal values for the repeated pilot/data pair. The model table comes from CPU forward hooks at batch 1 and 640 × 640 on the bundled checkpoint before and after Ultralytics fusion (8.4.78, Torch 2.5.1+cpu). [CSV](data/yolo26_logical_layers.csv) covers top-level blocks. [JSON](data/yolo26_actual_layers.json) also records nested leaf-module parameters and input/output sizes for each invocation during the forward pass. Modules that are present but unused have no recorded invocations. The DPU output table uses actual VART tensor metadata. Regenerate using `extract_model_layers.py` in the model environment, then `plot_specifications.py` with Matplotlib.

See the full [PHY specification](../../docs/PHY_SPECIFICATION.md) and [AI model specification](../../docs/AI_MODEL_SPECIFICATION.md).
