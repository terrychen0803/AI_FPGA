# RFSoC4x2 Live Demo

在另一台 Linux 電腦連上已部署的 RFSoC，執行 ARM／DPU YOLO26 + OFDM。每批只初始化 RF 一次，結束或 Stop 後關閉 DAC。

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

在執行服務的電腦打開 [Live Demo](http://127.0.0.1:8765/)。選擇 ARM CPU 或 DPU、影像及單張／6 張／30 張，再按 Start Live。初始化與校準先前約 60–90 秒。Stop 會在安全停點結束 RF。Recorded OTA 可回放已儲存的六筆實測。

若需要更新板端 Demo 控制檔，先確認板端無 RF 工作，再執行 bash install-board-demo.sh。此指令只同步兩個控制腳本、Notebook 和展示檔案。

### 板端 Jupyter

在主機保留 start.sh，再開另一個終端執行：

~~~bash
ssh -NT -o ExitOnForwardFailure=yes -R 127.0.0.1:8765:127.0.0.1:8765 xilinx@"$RFSOC_HOST"
~~~

在 PYNQ Jupyter 執行 edge_ai_traffic_demo/ota_live_demo.ipynb 的第一個 cell。若 8765 已被舊主機使用，停止舊轉送或直接使用新主機網頁。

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
