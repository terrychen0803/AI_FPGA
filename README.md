# RFSoC4x2 Live Demo

在另一台 Linux 電腦連上已部署的 RFSoC，執行 ARM／DPU／Host GPU YOLO26 + OFDM。每批只初始化 RF 一次，結束或 Stop 後關閉 DAC。

## 主機準備

需要 x86-64 Linux、Python 3.10 或 3.11、venv、OpenSSH、rsync。USB Ethernet 接上板子後執行：

~~~bash
git clone https://github.com/terrychen0803/AI_FPGA.git
cd AI_FPGA
export RFSOC_HOST=192.168.3.1
ssh -o BatchMode=yes -o ConnectTimeout=5 xilinx@"$RFSOC_HOST" 'hostname; sudo -n whoami'
~~~

應顯示 pynq 和 root。新主機需要自己的 SSH 金鑰，可用 ssh-copy-id 安裝公鑰。

## AMD FFT 前置檢查

從原主機複製 FFT probe 與 AMD C model。請替換「原主機」為可登入的主機名稱。

~~~bash
rsync -a icclz1@原主機:/home/icclz1/FPGA_class/lab7_verify/iteration3/model_probe fft/
rsync -a icclz1@原主機:/home/icclz1/FPGA_class/lab7_verify/iteration3/cmodel/ fft/cmodel/
~~~

也可把有授權的 Vivado FFT v9.1 bit-accurate C model 套件完整解壓到 fft/cmodel，再編譯：

~~~bash
g++ -O2 fft/model_probe.cpp -L"$PWD/fft/cmodel" -Wl,-rpath-link,"$PWD/fft/cmodel" -lIp_xfft_v9_1_bitacc_cmodel -o fft/model_probe
printf '0 0\n%.0s' {1..128} | LD_LIBRARY_PATH="$PWD/fft/cmodel" fft/model_probe
~~~

應輸出兩區 64 點資料，各為 overflow 0。可用 RFSOC_FFT_DIR 設定其他 probe 目錄。

## 啟動

~~~bash
bash setup.sh
bash start.sh
~~~

在執行服務的電腦打開 [Live Demo](http://127.0.0.1:8765/)。先按 Initialize，再選擇 ARM CPU、DPU 或 Host GPU、影像及單張／6 張／30 張，按 Start Live。Stop 會在安全停點結束 RF。Recorded OTA 可回放已儲存的六筆實測。

板子重開後同樣按 Initialize Hardware：服務會等開機完成、套用 DPU 中斷設定、載入 FPGA 映像並讀回確認，再啟動 DPU，過程中 RF 關閉。若先前的 FPGA 載入中斷，服務不會自動重試，需先檢查 `LOAD_ATTEMPT_PENDING.json`。主機服務與 SSH 通道仍須先在執行。

若需要更新板端 Demo 控制檔，先確認板端無 RF 工作，再執行 bash install-board-demo.sh。此指令同步控制腳本、解碼程式、Notebook、展示檔案及所選 FPGA 部署檔；不會載入 FPGA。

### 板端 Jupyter

在主機保留 start.sh，再開另一個終端執行：

~~~bash
ssh -NT -o ExitOnForwardFailure=yes -R 127.0.0.1:8765:127.0.0.1:8765 xilinx@"$RFSOC_HOST"
~~~

在 PYNQ Jupyter 開啟 edge_ai_traffic_demo/edge_ai_ota_dashboard.ipynb，選 Cell ▸ Run All，再按 Start Live；硬體尚未初始化時會自動先初始化。舊版 ota_live_demo.ipynb 仍可使用。若 8765 已被舊主機使用，停止舊轉送或直接使用新主機網頁。

### FIFO + RX DMA 版本（DPU 225 MHz）

`deployment/coexist_batch_candidate` 加入 128 筆 TX FIFO 與連續 RX DMA，RTL 及整合腳本在 `hardware/batch/`。板端已載入此映像時，執行 setup、install 和 start 前先設定：

~~~bash
export RFSOC_LIVE_RUNTIME=coexist_batch_candidate
~~~

未設定時使用原本的 250 MHz 映像。每個辨識物件各送一筆 16-byte 紀錄。2026-12-21 單板實測：

| 測試 | 結果 | 時間 |
|---|---|---|
| DPU，6 張，連續 7 次 | 每次 80/80 筆 CRC 與內容相符 | 9.4–10.7 秒 |
| Host GPU，6 張 | 6/6 張 | 12.9 秒 |
| ARM，6 張 | 6/6 張 | 17.8 秒 |

- 佈線後 WNS +0.039 ns、WHS +0.009 ns。
- 每次 RF 啟動的訊號品質不同，EVM 約 3–12%，偶有少量原始位元錯誤。參考訊號不合格時會關閉 DAC 並重啟 RF，最多兩次。
- RX DMA 的筆數與請求位元同時跨時脈時可能不同步，目前由軟體先寫筆數再觸發來避開，RTL 尚未修正。
- Comparison 分頁的 DPU 延遲量自 250 MHz 映像。

## 板端既有依賴

板端專案目錄為 /home/xilinx/fpga_class/edge_ai_traffic。setup.sh 核對映像 manifest 並從板端 Jupyter 的 edge_ai_traffic_demo/assets 取回實測資料。板端依賴如下。

- deployment/coexist_vitis2024_2_csa_lpd_irqfix 已載入且通過 fingerprint 檢查。預期 SHA-256 見 board/overlay-manifest.json。
- models 內的 YOLO26 ONNX、course_compiled/yolo26_person.xmodel 與 course_model_manifest.json。
- 既有 src 下的 infer_onnx.py、infer_dpu.py、yolo_raw_decode.py、payload.py、whitening.py、decode_ofdm.py、pynq_coexist_loader.py。
- PYNQ、edge_ai_traffic_venv，以及 edge_ai_xrt213_build/runtime_src/core 中的 legacy XRT userspace。
- 本次開機的 Device Tree IRQ overlay，ZOCL slot 1 → GIC 136。

此套件針對換電腦、沿用原 RFSoC。公開 repo 存放控制程式、FFT probe 原始碼、校驗與說明；課程模型、影像、FPGA 映像和 AMD 函式庫沿用原環境。重開或更換 SD 後，需要先恢復已驗證的 FPGA 映像及 IRQ overlay。

SSH 逾時先查 USB 網路。若顯示 Live API 未連線，先確認 start.sh 及 Jupyter 反向轉送。硬體鎖被占用時，先讓原工作完成。每輪證據保存在主機 results/live_ota_*/，可查 rf/reference_gate.json、live_board_summary.json 與 live_result.json。

[實板驗證紀錄](docs/verification.md)


## Host GPU（NVIDIA CUDA）

原始影像由 RFSoC 經 SSH/rsync 傳到 Host，使用與 ARM 相同的 FP32 ONNX 模型。Host 產生辨識紀錄後回傳板端，由原有 OFDM 路徑送出。DPU 使用 INT8 模型。每個 6/30 筆批次共用一次 RF 初始化。

在具 NVIDIA GPU 的 Linux Host 執行：

```bash
bash setup-gpu.sh
# 若 CUDA/cuDNN 函式庫沒有在系統路徑上，設定 RFSOC_GPU_LIBS
bash setup.sh
bash install-board-demo.sh
bash start.sh
```

CUDA 需要與 ONNX Runtime GPU 1.20.2 相容的 NVIDIA driver、CUDA 12 和 cuDNN 9。可設定 RFSOC_GPU_PYTHON 指向既有的 GPU Python 環境。模型從已部署的板端取回。

瀏覽器完整延遲量測需 Node.js 22 及 Google Chrome；保持 Live API 在執行中，依序啟動九輪實板工作：

```bash
mkdir -p results/live_ui_benchmark
node src/benchmark_live_ui.mjs results/live_ui_benchmark/measurements.json
```

冷啟動定義為每次 Start 到首筆 CRC PASS 顯示，包含模型載入、資料移動、RF 校準及瀏覽器輪詢。持續傳送的其餘五張影像與首張同時就緒，完整延遲包含等候與批次啟動成本。兩筆顯示間隔另列，反映此批次中的輸出節奏。

在另一個終端執行以下命令可同步記錄 RFSoC 感測電源軌和 NVIDIA GPU 的功率。測試結束後 Ctrl-C 停止。

```bash
python3 src/sample_live_power.py results/live_ui_benchmark/power.jsonl --host "${RFSOC_HOST:-192.168.3.1}"
.venv/bin/python src/summarize_live_ui.py results/live_ui_benchmark/measurements.json \
  --power results/live_ui_benchmark/power.jsonl --out results/live_ui_benchmark/summary.json
```

感測電源軌與 GPU 功率是分項遙測。整機插座功率、電源轉換損失與其餘 Host 元件尚未納入。

實測延遲、RF 品質與分項能耗見 [三架構 Live 實測](docs/LIVE_GPU_BENCHMARK.md)。

## 期末報告素材與重現範圍

- [IEEE 圖表與流程圖說明](ppt/material/README.md)
- [Design Flow 教學流程對照](ppt/material/DESIGN_FLOW.md)
- [原始碼與建置檔案完整性盤點](docs/REPRODUCIBILITY_AUDIT.md)

## 完整 FPGA 與 AI 工程包

- [硬體重建、模型量化與板端部署](docs/BUILD_AND_DEPLOY.md)
- [PHY 通訊與封包規格](docs/PHY_SPECIFICATION.md)
- [YOLO26 AI 模型架構、參數及部署規格](docs/AI_MODEL_SPECIFICATION.md)
- [原始碼與建置完整性盤點](docs/REPRODUCIBILITY_AUDIT.md)

已測試的 BIT/HWH/XCLBIN、DPU XO、YOLO26 ONNX/XModel 及 XSA 分段檔可透過 `python3 scripts/verify_artifacts.py` 驗證。完整重建需要對應 Vivado/Vitis、AMD FFT C model、PYNQ 基礎環境與原課程校準資料。
