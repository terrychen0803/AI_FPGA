# RFSoC4x2 DPU + OFDM 載入失聯調查

## 實測界線

- Vivado/Vitis 2024.2 正式 link 的 bitstream、XSA、HWH、XCLBIN 一致，最終 setup WNS +0.064 ns、hold WHS +0.010 ns，DRC 通過。
- 正式映像在 DAC 關閉、原 AXI shutdown 返回後失聯。主機最後記到 PYNQ `_xrt_download_begin`，舊 boot 的 journal 最後是 ZOCL KDS context 建立與釋放，沒有 panic 或 stack。這無法證明 ioctl 已進入，也無法定位 kernel 內的執行位置。
- 恢復後板端 XRT 2.17 的 xclbinutil 能辨識 2024.2 產物、DPU kernel 與 sections。這只驗證檔案可解析。
- 參考 DPU 的 CPU 控制走 HPM0_LPD、CU1 在 0x80010000；正式共存版走 HPM1_FPD、CU1 在 0xB0000000，並由 DPU 250 MHz clock 驅動該 AXI 埠。兩份 HWH 與對應 XCLBIN 地址各自一致。先前失敗的手工封裝版也走 LPD，因此改回 LPD 是一個有對照依據的選項，無法單獨視為根因或修復。
- 目前板端 ZOCL 使用 GIC device tree parent，共八組 IRQ 描述。共存 BD 使用 DPU → concat In1 → AXI INTC → PS IRQ0。核對 IRQ ID 必須重現參考映像與板端驅動的實際對應，不能只比槽位數。
- ARM 搭既有 OFDM 已在板上完成新鮮辨識資料傳輸，應用 EVM 4.07%、0/5248 bits、41/41 接收匹配。共存 DPU 尚未通過。

## 優先修復路徑

1. 同一映像，一次受控的 DAC-off 診斷，分開 FPGA Manager、XRT userspace 與 ZOCL。先以獨立 SSH 收集核心日誌與連線，核對實際 XRT 設定與啟用的載入模式，記錄關閉 firmware sysfs 檔案後的 FPGA Manager 狀態。再以板端既有 strace 記錄 XRT 檔案操作和 ioctl，將輸出直接送回主機。每次由原 AXI shutdown 進入，保留待確認紀錄與舊 boot 證據。
2. 若可證明停在 ZOCL 註冊 CU，才檢查 CU 控制匯流排與 reset、clock lock，以及 IRQ 啟用前後。由實際 HWH 比對已知工作的 DPU 控制路徑，避免直接對未確認時鐘及 reset 的 CU 位址作 MMIO 讀取。若證據指向 HPM1_FPD，將 DPU 控制路由至既有 HPM0_LPD／SmartConnect，維持 OFDM 位址、時鐘、DPU DDR 和 IRQ 資源，重新用 Vitis linker 產生一致的 XCLBIN。
3. 若追蹤指出 ZOCL／XRT ABI，而 CU 連線無異常，才在獨立 SD 卡或可回復的映像測試成套 runtime（kernel、ZOCL、XRT、VART），先用 AMD DPU-PYNQ 參考映像建立正向對照，再跑同一份 OFDM+DPU 測試。避免在目前可運作的 SD 卡上單換一個 XRT 套件。
4. 完成條件為 DAC-off 載入、Boot ID 不變、DPU fingerprint 正確、YOLO26 VART 推論成功，再驗證同一映像 OFDM 傳回辨識欄位、CRC、EVM、BER 與 DPU/RF 同時運作。

ROSS 使用 `vitis-platform` 的介面與時鐘核對方式。專案使用原生 Vivado/Vitis 2024.2；新版 ROSS helper 版本要求較高，因此僅採用適用流程。Linux XRT 失聯主要用 SSH 追蹤，硬體 JTAG 診斷只有在需要板外觀測時才引入。

參考：[AMD PG338 DPU kernel link](https://docs.amd.com/r/3.4-English/pg338-dpu/Customizing-and-Generating-the-Core-in-the-Vitis-IDE)、[DPU-PYNQ RFSoC4x2 參考](https://github.com/Xilinx/DPU-PYNQ)、[XRT 2024.1 ZOCL 載入程式](https://raw.githubusercontent.com/Xilinx/XRT/2024.1/src/runtime_src/core/edge/drm/zocl/edge/zocl_edge_xclbin.c)。

## DAC-off strace 試載

- `results/ross_csa_strace_01` 保存原始 stage、strace、即時核心日誌。Boot ID 為 d6316bf4 開頭。DAC 均關閉，原 AXI shutdown 返回。
- FPGA Manager firmware fd 在 07:43:55.045471 正常關閉，載入的 XCLBIN 檔也正常關閉。07:43:55.294277 對 renderD128 發出 DRM ZOCL READ_AXLF（ioctl type 0x64、nr 0x4a），未見返回，SSH keepalive 逾時。
- 核心紀錄顯示舊 XCLBIN context ref 回到 0、FPGA Manager 只記錄一次寫入 lab7.bin，未收到新 READ_AXLF ret 或 kernel panic。此證據定位至 kernel ioctl 範圍，無法分辨內部究竟停在 aperture、CU、IRQ 或其他初始化。
- HPM0_LPD 對照修復在獨立平台專案 `hardware/ofdm_ross_platform_csa_lpd`。使用同一正式 link 路徑、保留 DDR port/時鐘與 OFDM，僅把 DPU 控制 PFM 改為既有 LPD SmartConnect 的額外 master。需確認 Vitis update_bd 實際產出的位址與連接後再做完整 build。這是待驗證修復，尚未部署。

## HPM0_LPD 修正版建置

SSH 已於板子重開後恢復，Boot ID c5a3dc19-3e72-4f94-8cf5-f65dbf0f7e51。前一輪板端 persistent journal 補存至 `results/ross_csa_strace_01/kernel-previous-boot.log`，沒有比即時串流更多的故障資訊。LPD extensible XSA 匯出成功，Vitis `update_bd` 通過，實際連接為 HPM0_LPD → kernel_intc_smc → DPU S_AXI_CONTROL，DPU 位址 0x80010000。既有 OFDM、INTC 位址與 DPU DDR 映射經 BD 比對相同。完整硬體建置已從 `vpl.generate_target` 續跑，日誌 `hardware/ross_recovery/vpp_link_csa_lpd/full_link.log`。待此輪結束再簽核、封裝並試載。尚未在板上測此版本。

## HPM0_LPD DAC-off 實板結果

Vitis 2024.2 完成正式 link，耗時 50 分 18 秒。獨立簽核記錄 setup WNS +0.005 ns、hold WHS +0.009 ns，bus skew、ACK 結構與 DRC 通過。CDC 報告另存，硬體行為由實板驗證。

試載證據位於 `results/coexist_csa_lpd_20261220T165816/compatibility.log`。四個 DAC tile 在重配置前均讀回關閉，原 AXI shutdown 已返回，FPGA Manager firmware 寫入與 AXI port width 設定均返回。最後收到 `_xrt_download_begin`，隨後 Tailscale 與 USB Ethernet 的 SSH 均逾時，主機也未偵測到 UART。這版與 HPM1_FPD 版的失聯階段一致，但本次沒有 ioctl trace，無法證明停在同一個 kernel 呼叫。尚未到達 DPU fingerprint 或 VART，也未開始 OFDM 發射。

下次連線先擷取上一個 boot 的核心日誌並保存板端待確認載入記錄。進一步診斷應在 DAC 關閉時取得 ZOCL 內部階段證據，優先使用板外 UART 或獨立可回復的 SD 卡。避免直接重跑同一失聯載入。

重開後已保存上次開機的 kernel journal、板端載入日誌與待確認紀錄。待確認紀錄時間為 08:59:02 UTC，核心 journal 最後一筆在 08:03:22 UTC，全系統 journal 則到 08:58:45 UTC 的試載命令啟動。Base XCLBIN 的 READ_AXLF 曾正常返回，故障時間點沒有落盤的 lab7／READ_AXLF 或 panic 記錄。板端為 Linux 6.6.10 Xilinx 2024.1、ZOCL 2.17.0。參考 XCLBIN 的首個 CU 同為 0x80010000／IRQ ID 1；這些靜態一致性仍不足以驗證實際匯流排、時鐘、reset 或 IRQ 行為。保留原待確認紀錄。

## 無 UART 的離線比對與診斷準備

- `results/coexist_csa_lpd_20261220T165816/offline/comparison.json` 解析 IP_LAYOUT、MEM_TOPOLOGY、CONNECTIVITY，並將索引還原為 DDR port。首個 CU 的控制位址、IRQ ID 與 AP_CTRL_HS 相同。參考兩個 CU，LPD 為一個。LPD 唯一 CU 的 arg 3–4、5–8、9–12 分別接 HP0、HP2、HP3；參考映像首個 CU 對應 HPC0、HP0、HP1，第二個 CU 對應 HPC0、HP2、HP3。各連線均指向有啟用的 bank。
- 參考 DPU 時鐘為 300/600 MHz，LPD 為 250/500 MHz。兩者使用各自的 clock wizard 與 reset。AXI INTC 均為 32 路，C_KIND_OF_INTR 皆為 0xFFFFFFFF。靜態比對無法確認載入瞬間的 clock lock 或 bus response。
- 核心建置配置未啟用 KPROBES、FTRACE、NETCONSOLE、PSTORE、DYNAMIC_DEBUG。已確認板端有該核心的 build 樹與 Module.symvers，及 ZOCL 2.17.0 的符號。診斷版應使用同版 ZOCL，針對 READ_AXLF 入口與返回、aperture 更新、CU 建立和 IRQ 設定加成對的記錄；保留目前開機映像及模組。要在全機失聯時取回資料，診斷環境還需可落盤或板外收集的核心輸出。

## ZOCL 2.17.0 診斷版

- 從原裝模組辨識出 XRT commit `a75e9843c875bac0f52d34a1763e39e16fb3c9a7`，以同一 commit 編譯診斷版。版本 2.17.0，vermagic `6.6.10-xilinx-v2024.1-gf467d9c9097e SMP mod_unload aarch64`，SHA-256 `f1f3e57ec7c48d194695ae5281cff912806891a8621740617ae27ade01f71ac6`。診斷補丁和收集程式位於 `hardware/ross_recovery/zocl217_diag`。以獨立目錄中的 GCC 12 與核心標頭副本建置。
- 已用測試訊息驗證 `/dev/kmsg` 收集並 fdatasync。從板端暫時 insmod 診斷模組，原本 /boot 檔案及已安裝 zocl.ko 都保留。原先待確認載入紀錄在確認不同 boot ID 後已移至板端 `~/fpga_class/zocl217_diag/prior-lpd-pending.json`。
- 使用同一份已簽核 HPM0_LPD 套件試載。四個 DAC tile 關閉。主機端最後的核心紀錄是 FPGA Manager 開始寫 lab7.bin；使用者空間回報 firmware write 和 AXI port width 設定均返回，隨後停在 _xrt_download_begin。主機串流尚未收到 READ_AXLF 入口或任何後續追蹤。SSH 兩條路徑都逾時；重開後先取板端 `~/fpga_class/zocl217_diag/attempt-01.kmsg`，它可能保存主機串流未收到的最後幾筆。若仍無入口訊息，下一輪將 FPGA Manager 載入與 XRT ioctl 分開，以中間停點判斷單獨重配置是否可維持連線。不得據此先判定 aperture、CU 或 IRQ 為根因。

已在現有 SSH 測試入口加入選用的 `--split-load-diagnostics`，保留 DAC 關閉和正常 shutdown 檢查。韌體檔案 close 返回後與 AXI port width 返回後各觀察 15 秒，接著才進到下一階段。主機測試確認兩個停點與 XRT 入口順序，以及未開啟診斷時無額外等待。下一次先取回既有板端 kmsg，再依日誌決定是否啟用此模式。

### 分段試載前的靜態排查

- 從原始 HWH 逐段確認參考映像與 LPD 映像的首個 DPU IRQ 都走 DPU interrupt → concat In1 → AXI INTC → PS pl_ps_irq0，與 XCLBIN 的 interrupt ID 1 一致。參考映像 In0 接第二個 DPU，單 CU 版 In0 接常數。這降低了首個 CU 連錯槽位的可能，仍未驗證 ZOCL 實際註冊的 IRQ 或線路電氣行為。
- 兩個 HWH 都由 PS PL clock 0 驅動 DPU clock wizard，且 wizard reset 連 PS PL reset 0。DPU reset 控制器的鎖定輸入連到該 wizard 的 locked 輸出，慢時鐘接該設計的 DPU 主時鐘。這確認接線，實際 lock 與 reset 釋放仍需觀測。
- LPD XCLBIN 由 2024.2 產生，含 BITSTREAM，未列 PARTITION_METADATA。相同版本原始碼顯示 ZOCL 內的 flat 重配置分支還需要 userspace 啟用的 DRM_ZOCL_PLATFORM_FLAT。單憑容器有 BITSTREAM 無法推定有第二次重配置，仍先以板端日誌和分段觀察區分。

### 第二輪 DAC 關閉分段試載

- RFSoC 重開後從板端取回 `attempt-01.kmsg`。板端先前落盤的最後一筆是建立 KDS client，主機串流已額外保留 FPGA Manager 開始寫入，兩者都沒有 READ_AXLF 入口。
- 以同一簽核映像與暫時載入的 ZOCL 2.17.0 診斷模組，完成韌體檔案 close 後 15 秒及 AXI port width 設定返回後 15 秒的觀察，兩個觀察終點均成功傳到主機。進入 `_xrt_download` 後 SSH 逾時。此輪將可重現的觸發點縮小至 XRT 載入路徑，尚不能判定 ZOCL 內部函式。證據在 `hardware/ross_recovery/zocl217_diag/attempt-02.log` 和 `attempt-02-live.kmsg`。
- 下一次開機先保存 `~/fpga_class/zocl217_diag/attempt-02.kmsg`。若仍沒有 READ_AXLF 入口，須對此次實際使用的 PYNQ pyxrt 載入流程同時串流 strace 和診斷版核心訊息，以區分進入 ioctl 前後。未完成推論，沒有發射。

已加入選用的 `--trace-xrt-load`。它只追蹤 DAC-off 載入子程序的 openat、close、ioctl、mmap 及 munmap，保留原有標準輸出檢查，另寫入板端相容性結果目錄的 `overlay_load.strace`。受控試載時須由另一 SSH 連線 tail 該檔並同時收集診斷版 kmsg，以便板端失聯時仍保留主機證據。尚未部署，須先取回第二輪板端 kmsg。

### 第三輪 DAC 關閉 strace 與核心追蹤

第二輪板端 kmsg 已取回，沒有 READ_AXLF 入口。第三輪以同一簽核映像同步串流 strace 與 ZOCL 訊息。FPGA Manager 與 AXI 設定之後的兩次 15 秒觀察均完成。strace 記錄 renderD128 上 DRM ioctl type 0x64、nr 0x4a、size 0x38，未見返回。同一 PID 1358 的核心訊息確認 READ_AXLF 已進入。主機串流未見 sections、aperture、CU、IRQ 或 ioctl 返回。重開後需核對板端 attempt-03.kmsg。已準備擴充診斷補丁，增加 AXLF header、slot resolver、slot mutex、AIE section 和舊 section 清理的邊界紀錄，尚未上板。

### 第四輪擴充 ZOCL 診斷試載

已取回 `attempt-03-board.kmsg`，板端檔最後在 FPGA Manager 開始寫入，早於主機先前收到的 READ_AXLF 入口。擴充診斷模組已在板上用相同 XRT commit 編譯並暫時載入，version 2.17.0、vermagic 與板端核心一致，SHA-256 `e225f7d0bc53ba6a605a2b30f6ec79549d2e79ee4d0b1cc94b155da77fc278a8`。保留原開機映像和預設模組。第四輪確認四 DAC tile 關閉，FPGA Manager firmware 檔關閉、AXI 埠寬設定均返回。主機 user-space 日誌最後為 _xrt_download_begin，而 dmesg 串流最後為 FPGA Manager 寫入，尚無新增階段訊息。先恢復板端連線，再保存 attempt-04.kmsg、overlay_load.strace 及前次 kernel journal。若仍無更深紀錄，應改善跨失聯觀測方式，再判讀實際驅動根因。

### 第五輪定位結果

主機 `attempt-05-live.kmsg` 確認 READ_AXLF 入口、header 與 slot lookup/lock 均通過。AIE section 不存在的回報符合 Zynq 平台；section 解析與 aperture 更新返回 0，三個記憶體 bank 使用 CMA。隨後進入 CU，IRQ ID 1 被映射為 Linux IRQ 20，與 arm-pmu handler 衝突，request_irq 回 -EBUSY，驅動明確記錄降級為 polling。之後失聯，未收到 CU 完成。不應把 IRQ 註冊錯誤直接視為全機失聯根因：在該分支後，xrt_cu_hls_init 仍會 ioremap CU 控制區並同步讀 CTRL。已另備補丁 `zocl217-trace-cu-read.patch`，記錄實際 Linux IRQ mapping 及 CTRL 讀取前後與實體位址，並保留可同步落盤的延遲；尚未重新編譯。下次先取得板端 DT 的 zocl interrupt-parent、interrupts、GIC mapping 與 /proc/interrupts，再驗證是否須改成與 PL IRQ 實際拓樸一致的 IRQ 描述，並核對 CU 控制路徑是否可回應。不要任意把 IRQ 20 解除註冊。

### 根因候選：DPU reset 極性接錯（靜態證據）

前版實際 HWH 顯示 kernel_reset_250 與 kernel_reset_500 的 C_AUX_RESET_HIGH=0（低有效），aux_reset_in 都接 kernel_reset_zero/dout（CONST_VAL=0）。這會使輔助 reset 持續 asserted，可能使 DPU 控制 AXI 無法回應。在相同接線中 mb_debug_sys_rst 需保持低，因此選擇將兩個 reset IP 的 AUX polarity 明確設為 active high，而保留 external reset active low。已修正平台產生 Tcl，並從獨立副本匯出新 XSA、正式 Vitis link 及獨立簽核。須從最終 HWH 驗證兩個極性，再實板 DAC-off 讀回及同映像推論、OFDM。IRQ 20/PMU 衝突是已觀察的另一項問題，待 SSH 恢復核對板端 DT，並按實際 PL IRQ 拓樸修正。新平台與流程位於 vpp_link_csa_lpd_resetfix。

### USB Ethernet 恢復後的 IRQ 根因確認

SSH 192.168.3.1 正常，已取得第五輪板端 kmsg、live FDT 和 /proc/interrupts。ZOCL live DT 使用 GIC parent (phandle 5)，IRQ index 0 的 SPI 0x89，index 1 的 SPI 0x90，後續為 0x91–0x96。SPI 0x90 加上 GIC SPI offset 32 為硬體 IRQ 176，Linux IRQ 20，已由 arm-pmu 使用。這確認了資源衝突的原因。現有 FPGA DPU interrupt 接 AXI INTC In1，INTC output 接 PS pl_ps_irq0（GIC 121），該線同時由 base 的 fabric UIO 使用。僅改成 GIC 121/122 不足以修復：需配合 AXI INTC child IRQ domain，或在新平台將 DPU IRQ 直接接獨立 PS PL IRQ 並對應正確 DT GIC SPI，且保留 fabric UIO 的用途。已有 reset 修正版正在 full link；須先驗證其控制路徑與時序。板端 live DT 已保存，尚未修改生效的映射。

### IRQ 直接連接修正

使用 AMD PG201 3.4 的 PL PS IRQ 映射，pl_ps_irq1[0] 為 GIC ID 136 / DT SPI 104。已重新匯出 XSA 並通過 zip 完整性驗證，Vitis update_bd 返回 0，確認 DPUCZDX8G_1/interrupt 直接連至 zynq_ultra_ps_e_0/pl_ps_irq1。Reset 修正也納入此平台。完整 link 已從 generate_target 開始。獨立 DT overlay 在板端編譯成功，slot 1 對應 SPI 104，slot 0 保留未使用的 105；原 fabric IRQ0 不改。待最終 HWH 和 XCLBIN IRQ ID、reset、時序均核對後，透過 USB SSH 暫時 unbind ZOCL、套用 overlay、bind 並檢查 IRQ property，接續 DAC-off 與同映像實測。原 boot SD 檔案未改。參考 https://docs.amd.com/r/3.4-English/pg201-zynq-ultrascale-plus-processing-system/Programmable-Logic-Clocks-and-Interrupts

### Reset + 直接 IRQ 修正版實板驗證成功

Vitis link 退出碼 0，獨立時序／DRC 簽核 WNS +0.085 ns、WHS +0.010 ns，原 boot ID 5cad143d-7dc2-4a51-b2e7-4b8d0fbccd05 保持不變。Device Tree overlay 已生效，ZOCL slot 1 -> GIC 136，Linux IRQ 63，由 zocl_irq_intc 使用（692 次中斷），ARM PMU 仍使用原 175–178。READ_AXLF ret 0。DAC 關閉相容性、DPU fingerprint、YOLO26 推論、PL marker 保持、同映像 DPU/RF overlap、最終 DAC 關閉均通過。

實測資料 `results/coexist_csa_lpd_irqfix_20261220T223134`。6/6 辨識紀錄收到，245/245 snapshots 資料 symbols CRC/格式驗證及預期 payload 比對成功；application EVM 2.6208%、BER 0/31360，reference EVM 2.7120%、BER 0/177632。122 次 DPU 呼叫完整落於 RF 活動區間，6/18 application captures 有 DPU overlap。最終 summary passed=true。主機端初次後處理因 system python 缺 numpy 中斷，使用既有 .venv 對相同實板擷取完成後處理，並修正後續 script interpreter。上述 IRQ 與 reset 修復共同通過實板驗證，原開機映像保留；IRQ DT overlay 是當前 boot 的暫時設定，重開需重新套用。
