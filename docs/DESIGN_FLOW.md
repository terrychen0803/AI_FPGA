# RFSoC Edge AI 交通物件辨識與 OFDM 無線傳輸 — Design Flow

## 1. 課程講義與本專案的對照

依據老師六份教材，採用「輸入 → 開發工具與設計操作 → 輸出產物 → 驗證 → 目標平台部署」的呈現方式。將 Vitis AI 模型、FPGA 硬體及 Linux 應用軟體分成三條設計流程，再於 RFSoC 實板整合。

| 教材 | 教學重點 | 專案對應 |
|---|---|---|
| 06 Building the Hardware and Software Design Components | Vivado IP Integrator、Extensible XSA、Vitis Platform、XO、Vitis Link、軟體應用 | OFDM 基礎平台與 DPU kernel 整合 |
| 07 Customizing the AI Models | Build Model、Build Hardware、Build Software，量化、編譯及 Runtime | YOLO26 模型部署與三種推論後端 |
| Class 4/5 EV 訓練編譯部署 | 資料準備、YOLO 模型、Quantization、Compile、Deployment | 沿用課程 YOLO26 checkpoint，200 張校準影像、INT8 XModel |
| Class 10 SoC-FPGA 整合開發 2 | PS/PL、AXI、硬體實作、Linux 環境與控制 | RFSoC PS/PL 介面、DDR、IRQ、XRT/ZOCL |
| Class 12 HLS Introduction | C Simulation、C Synthesis、C/RTL Co-Simulation、IP Export、最佳化迭代 | 自訂 HLS accelerator 的選型與未來擴充 |
| Class 14 HLS to Vivado XSA | HLS IP、Vivado Block Design、AXI Address、Bitstream、XSA、Python 控制 | Vivado/XSA/板端控制的共通階段；本案 OFDM 採 RTL，AI 加速採 DPU IP |

## 2. Overall Design Flow

```mermaid
flowchart TD
    R["System specification<br/>交通影像 → YOLO26 → 16-byte → OFDM"]
    R --> A["AI Model Flow"]
    R --> H["Hardware Design Flow"]
    R --> S["Software Design Flow"]
    A --> M["FP32 ONNX / INT8 XModel"]
    H --> B["Vivado + Vitis<br/>BIT / HWH / XCLBIN"]
    S --> P["Python / VART / XRT<br/>Live Demo API"]
    M --> I["RFSoC4x2 System Integration"]
    B --> I
    P --> I
    I --> V["DAC-off load / DPU smoke test"]
    V --> T["500 MHz OTA / CRC / EVM / BER"]
    T --> C["ARM vs DPU vs Host GPU<br/>Latency / power / UI"]
```

三條流程可並行開發，但 DPU XModel 的 compiler target fingerprint 必須與硬體 CU 相符；軟體的 AXI 地址、IRQ 及 buffer 格式必須與最終硬體一致。

## 3. AI Model Design Flow

```mermaid
flowchart LR
    A["課程 YOLO26 checkpoint"] --> B["Model export / raw head wrapper"]
    B --> C["FP32 ONNX"]
    C --> D["ARM ONNX Runtime CPU"]
    C --> G["Host ONNX Runtime CUDA"]
    B --> Q["Vitis AI 3.5<br/>INT8 quantization"]
    Q --> X["Quantized XModel"]
    X --> Y["Vitis AI Compiler<br/>DPU target architecture"]
    Y --> Z["Compiled XModel"]
    Z --> V["VART Runner on RFSoC"]
    D --> O["Postprocessing / detections"]
    G --> O
    V --> O
    O --> P["16-byte payload + CRC"]
```

| Step | Design operation | Output / verification |
|---|---|---|
| 1 Model preparation | 採用課程既有 YOLO26 person checkpoint、640×640；準備六張測試影像與 200 張量化校準圖 | 固定模型來源、輸入尺寸與類別 |
| 2 FP32 export | 轉出 ONNX，ARM CPU 和 Host GPU 共用模型 | `models/yolo26_course_person_640.onnx` |
| 3 Quantization | 以 Vitis AI 3.5 將適用 DPU 的 raw head 量化為 INT8 | `models/course_quantized/YoloRawHeadWrapper_int.xmodel` |
| 4 Compilation | 依 DPU architecture fingerprint 編譯 | `models/course_compiled/yolo26_person.xmodel` |
| 5 Runtime | ARM/GPU 使用 ONNX Runtime；DPU 使用 VART、ARM 執行前後處理與 raw head decode | `src/infer_onnx.py`、`src/infer_dpu.py`、`src/yolo_raw_decode.py` |
| 6 Functional check | 驗證 image preprocessing、模型輸出、class、confidence、bbox、payload | 相同影像比較與 100 次推論量測 |

本次使用既有訓練模型，未重新進行完整訓練或 mAP benchmark。DPU INT8 與 ARM/GPU FP32 的差異包含量化、runtime 及部署方式。

## 4. Hardware Design Flow — RTL + IP Integrator + Vitis

```mermaid
flowchart TD
    L["Lab7 OFDM RTL / RFDC"] --> R["RTL modification<br/>payload / channel estimation / CDC"]
    R --> V["Vivado 2024.2<br/>Block Design + XDC"]
    V --> X["Extensible XSA / Vitis Platform"]
    D["DPU IP / RTL kernel packaging"] --> O["DPU XO"]
    X --> K["Vitis v++ link"]
    O --> K
    K --> I["Synthesis / Implementation<br/>place and route"]
    I --> J{"Timing / DRC / connectivity"}
    J -- Fail --> F["Reset / AXI / IRQ / clock correction"]
    F --> V
    J -- Pass --> P["BIT + HWH + XCLBIN<br/>manifest / provenance"]
    P --> T["PYNQ / XRT / ZOCL<br/>DAC-off load"]
    T --> U{"DPU fingerprint / VART / SSH"}
    U -- Fail --> F
    U -- Pass --> S["Coexistence runtime"]
```

| Step | Design operation | Evidence |
|---|---|---|
| 1 RTL design | 延用 Lab7 OFDM；新增可變應用 payload、ACK CDC、TX scaling 與 pilot EMA channel estimation | `hardware/lab7_control_narrow.v`、`tx_gen_tunable.v`、`channelEst_ema_csa.v` |
| 2 Vivado block design | ZU48DR PS、RFDC、OFDM、AXI control，整合單 DPU CU | `hardware/assemble_coexist.tcl`、最終 BD 工程 |
| 3 Platform export | 建立 extensible hardware platform，定義可供 DPU 使用的介面、clock、interrupt | `hardware/ross_recovery/ofdm_extensible_csa_lpd_irqfix.xsa` |
| 4 DPU kernel/link | 封裝 DPU kernel 與 Vitis 平台連結 | `hardware/dpu_kernel_pack`、`hardware/ross_recovery/dpu_link.cfg`、`vpp_link_csa_lpd_irqfix` |
| 5 Implementation | Vivado synthesis、place、route、時序與 DRC 檢查 | Setup WNS +0.085 ns；Hold WHS +0.010 ns；TNS/THS 0 |
| 6 Packaging | 保留最終 bitstream、HWH、XCLBIN 與對應的 manifest | `deployment/coexist_vitis2024_2_csa_lpd_irqfix/` |
| 7 Hardware verification | DAC-off 載入、fingerprint、VART、PL marker、讀寫控制及 RF | READ_AXLF 返回 0；fingerprint 0x101000016010407 |

最終 DPU 主時脈 250 MHz、DSP 500 MHz，PS HPM0_LPD 100 MHz 控制 DPU（0x80010000），DPU memory master 使用 HP0/HP2/HP3，DPU IRQ 連 PL IRQ1 bit0，對應 GIC 136。OFDM 原有六個位址區間保留。

### 硬體開發最佳化迭代

依課程設計迭代風格，先從錯誤證據返回對應設計步驟，重新產生硬體並驗證。

| 問題 | 修改 | 最終驗證 |
|---|---|---|
| 原 300/600 MHz 設計 setup violation | DPU clock 調整至 250/500 MHz，重跑 Implementation | 正 WNS/WHS |
| AXI 控制路徑/reset 問題 | HPM0_LPD、SmartConnect 與 reset 修復 | DAC-off load、READ_AXLF、SSH 通過 |
| Device Tree IRQ 與 ARM PMU 衝突 | DPU PL IRQ1 bit0，SPI 104/GIC 136 | ZOCL IRQ 綁定與 VART 推論通過 |

詳細根因與證據見 [ROSS_XRT_RECOVERY.md](ROSS_XRT_RECOVERY.md) 和 期末工程報告（原工程工作目錄）。Reset 與 IRQ 修正版共同通過驗證，沒有逐項單因素消融。

## 5. Software Design Flow

```mermaid
flowchart LR
    A["PYNQ Linux / SSH"] --> B["Load verified overlay<br/>XRT + ZOCL"]
    B --> C["Backends selection"]
    C --> D["YOLO26 preprocessing<br/>inference / postprocessing"]
    D --> E["Payload encode / CRC"]
    E --> F["Host AMD FFT<br/>headroom preflight"]
    F --> G["AXI payload update"]
    G --> H["RF DAC → OTA → RF ADC"]
    H --> I["EQ snapshot / CRC decode"]
    I --> J["Live API / Browser / Jupyter"]
```

- Board Linux：PYNQ、板端 XRT/ZOCL 2.17，DPU 使用隔離的 legacy XRT userspace 以相容 VART 2.5。
- Application：固定影像輸入、backend 選擇、辨識資料封包化、CRC、RF session、接收端顯示。
- Host GPU 路徑：由板上經 USB Ethernet 拉取影像，CUDA 推論後回傳辨識紀錄，再由同一 OFDM 路徑送出。
- 運行控制：每一批次只初始化 RF 一次，六張或三十張連續傳輸；工作結束關閉 DAC。主要檔案 `run_live_ota_board.py`、`run_payload_rf.py`、`prepare_tx_records.py`、`live_ota_service.py`、`ota_dashboard.html`。

## 6. HLS Design Flow 的定位

依 Class 12、Class 14 課程，若要進一步設計自訂加速器，可用下列流程：

```mermaid
flowchart LR
    A["C/C++ algorithm + testbench"] --> B["C Simulation"]
    B --> C["C Synthesis"]
    C --> D{"Latency / II / resource"}
    D -- Optimize --> C
    D -- Pass --> E["C/RTL Co-Simulation"]
    E --> F["Export RTL IP"]
    F --> G["Vivado IP Integrator<br/>AXI / clock / reset"]
    G --> H["Synthesis / Implementation"]
    H --> I["Bitstream / XSA"]
    I --> J["Python / Linux test"]
```

這是課程 HLS 擴充方案，目前已完成的 OFDM 採 Verilog RTL、AI 採現有 DPU IP；本專案沒有自訂 HLS IP 或 HLS C/RTL co-simulation 成果。期末報告應將 HLS 放在異質運算選型與未來工作。若時間允許可選 YOLO 前處理或後處理作為小型 HLS kernel，報告需提供 C Simulation、Synthesis achieved II / latency / resource、Co-Simulation、整合後時序與實板對照。

## 7. System Integration & Verification Flow

| Verification gate | Result |
|---|---|
| Hardware implementation | WNS +0.085 ns；WHS +0.010 ns；DRC 無 Error/Critical Warning |
| DAC-off load | XRT READ_AXLF 正常，SSH 維持正常 |
| Model inference | ARM、DPU、GPU 各 100 次推論比較 |
| Shared overlay | 同一最終映像執行 DPU 與 OFDM |
| Live OTA | 三架構各三輪六張影像，共 54/54 CRC PASS |
| RF session | 每輪一次初始化、結束 DAC off |
| BER | ARM 0/93184；DPU 0/93056；GPU 0/93184 |
| EVM | 九輪 2.48–9.55% |
| Performance | 冷啟動、連續批次完整延遲 P50/P95；分項功率遙測 |

完整結果見 [LIVE_GPU_BENCHMARK.md](LIVE_GPU_BENCHMARK.md)。現有接收端為同板 OTA loopback，整機功耗及獨立遠端 RF 接收器仍待驗證。

## 8. 建議期末簡報頁序

1. Overall Design Flow（三條路徑匯合）
2. AI Model Design Flow（checkpoint → FP32 / INT8 → deployment）
3. FPGA Hardware Design Flow（RTL/IP → XSA → XO → Vitis link → Implementation）
4. Hardware architecture（PS/PL、AXI、IRQ、DPU、RFDC）
5. Software Design Flow（Python/VART/XRT → payload → OFDM → UI）
6. Timing sign-off 與根因修復（迭代開發的證據）
7. System Integration & Verification（CRC、EVM、BER）
8. ARM、DPU、Host GPU comparison（完整延遲與功耗）
9. HLS extension（課程方法與未來自訂加速器）

## 9. 學術風格正式圖件（可直接放入報告）

採用英文標註、白底細線、統一框線及淺灰藍色產物框，SVG/PDF 為向量格式。每張圖有 Graphviz DOT 原始檔及 PNG，供後續編修與簡報使用。

| Figure | 圖件 | 課程對照 |
|---|---|---|
| Fig. 1 | [Overall design flow](../ppt/material/01_overall.svg) | 07 PDF pp. 19, 22–25 |
| Fig. 2 | [AI model development flow](../ppt/material/02_model.svg) | Class 4/5 slides 26, 36–38；07 PDF pp. 19–22 |
| Fig. 3 | [FPGA hardware development flow](../ppt/material/03_hardware.svg) | 06 PDF pp. 6–14, 19–24；Class 10 slides 13, 21–23；Class 14 PDF pp. 12–14 |
| Fig. 4 | [Software and OTA runtime flow](../ppt/material/04_runtime.svg) | 07 PDF pp. 24–25；Class 4/5 slide 44 |
| Fig. 5 | [RFSoC hardware architecture](../ppt/material/05_architecture.svg) | Class 10 PS/PL 與 Class 14 AXI 實板控制 |
 
[五張圖完整向量 PDF](../ppt/material/Design_Flow_Figures.pdf)。Class 12 HLS PDF pp. 51–53 為 HLS 完整流程與最佳化循環之參考，已在第 6 節說明其擴充定位。

2026-12-21 圖件排線修訂：以正交線、分離控制路徑與資料路徑重新排版。最新可編輯來源為 [五頁 Draw.io](../ppt/material/Design_Flow.drawio)，每頁也有獨立 Draw.io、PNG 與 SVG。舊版 DOT 為初稿。
