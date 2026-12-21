# YOLO26 AI model specification

The deployed model is the course-provided pedestrian detector checkpoint, YOLO26-fullcnn. The course quantization script targets YOLO26n; the checkpoint YAML scale field is empty. The model recognizes person only and was reused with its trained weights. It is not a generic COCO multiclass vehicle detector.

## Model architecture and parameters

| Item | Actual configuration |
|---|---|
| Model family | YOLO26-fullcnn (course YOLO26n flow; checkpoint scale field empty) |
| Trained parameters | 2,516,350 (checkpoint) |
| Fused export | 122 layers, 2,388,151 parameters, 5.2 GFLOPs (Ultralytics export log, 640 input) |
| Class count | 1, person |
| Input | 640×640 RGB, batch 1 |
| Backbone | Conv, C3k2, SPPF / exact checkpoint YAML in model manifest |
| Neck | Upsample, Concat, C3k2 and downsample Conv |
| Detection head | Detect at P3/P4/P5, spatial maps 80×80, 40×40, 20×20; strides 8/16/32 |
| End-to-end model | true; reg_max=1; one-to-one raw head used for DPU |
| FP32 export | ONNX opset 13, static NCHW 1×3×640×640; output [1,300,6] (xyxy, confidence, class) |
| Preprocessing | Letterbox to 640, BGR→RGB, normalize /255, FP32 for CPU/GPU; quantized contiguous NHWC INT8 for DPU |
| Score threshold | 0.25 |
| DPU | DPUCZDX8G ISA1 B4096, one CU, main 250 MHz, DSP 500 MHz |
| Compiler target | 0x101000016010407 |
| Quantization | Vitis AI 3.5 PyTorch NNDCT, INT8, 200 representative calibration images; CPU mode |
| DPU input fixed point | 6 (scale 1/64), NHWC int8 contiguous |
| DPU outputs | 6 tensors, per-scale bbox 4 channels and classification 1 channel; one DPU subgraph |
| Runtime | VART 2.5 isolated XRT 2.13 userspace, board kernel XRT/ZOCL 2.17 |
| CPU / GPU runtime | ONNX Runtime CPU on Cortex-A53; CUDA on GTX 1080 Ti, same FP32 ONNX |
| Accuracy | No mAP or full labeled validation benchmark; six-image functional demonstration and latency measurement |

## Exact architecture

[course_model_manifest.json](../models/course_model_manifest.json) includes the entire checkpoint YAML (backbone, head, layer indices, repeat count, arguments, scale multipliers). [DPU tensor spec](../models/dpu_tensor_spec.json) records actual runtime tensor names, shape and scaling.

| Scale | Box tensor | Box dequant scale | Class tensor | Class dequant scale |
|---|---|---:|---|---:|
| P3 | 1×80×80×4 | 0.125 | 1×80×80×1 | 0.25 |
| P4 | 1×40×40×4 | 0.125 | 1×40×40×1 | 1.0 |
| P5 | 1×20×20×4 | 0.125 | 1×20×20×1 | 1.0 |

DPU raw outputs are decoded on ARM with [yolo_raw_decode.py](../src/yolo_raw_decode.py); [infer_dpu.py](../src/infer_dpu.py) manages VART buffers and actual runner invocation. ARM/GPU use [infer_onnx.py](../src/infer_onnx.py). Model output is mapped to original image dimensions and encoded as the 16-byte application record.

## Reproduction and files

- Trained checkpoint: `vendor/course_yolo26/best.pt`.
- FP32 ONNX: `models/yolo26_course_person_640.onnx`.
- Quantized XModel: `models/course_quantized/YoloRawHeadWrapper_int.xmodel`, quant_info.json and bias correction.
- Compiled XModel: `models/course_compiled/yolo26_person.xmodel`, target descriptor `models/arch.json`.
- Environment: Ultralytics 8.4.78, Torch 2.5.1+cpu for export; Vitis AI CPU container `xilinx/vitis-ai-pytorch-cpu:ubuntu2004-3.5.0.306` for quantization/compile.
- Calibration manifest: [calibration_manifest.json](../vendor/course_yolo26/calibration_manifest.json) lists exact 200 image hashes. Original course images are a separate input obtained from the course materials. Restore the exact calibration set and six demo images with `python3 scripts/restore_course_images.py /path/to/val_images.zip`.
- Re-export: `python src/prepare_models.py` in the model-export environment.
- Re-quantize: `bash scripts/quantize_model.sh /path/to/calibration` within the compatible Vitis AI environment.
- Recompile the archived quantized model: `bash scripts/compile_model.sh`.

The provided output artifacts are the previously tested bit-exact model files; the new portable model build scripts have not been executed inside a fresh Vitis AI container.
