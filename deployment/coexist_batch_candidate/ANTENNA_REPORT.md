# Lab7 天線鏈路調研與演算法迭代（窄頻版已驗證）

## 範圍
RFSoC4x2，DAC B天線→空中→ADC C天線，500MHz，SD/PYNQ與SSH/Tailscale。使用者已授權在目前核准設定內重複測試。原始Lab7與既有寬頻lab7_sd部署保留。已完成窄頻版的實板驗證；不宣稱原寬頻條件下達到相同結果。

## 已確認的證據

1. 原寬頻天線實測（results/20261218T164024Z）無法穩定解調。100EQ快照的診斷比較EVM290.77%、80475/178960bit mismatches；pilot alignment未通過，不能稱為正常鎖定鏈路的BER品質。
2. 已新增真正ADC C的凍結原始IQ擷取；舊raw擷取實際是ADC D。測得的ADC設定為4.9152GSPS、decimation16、DSA0dB、Nyquist1、mixer−500MHz，沒有ADC clipping/FIFO警報。
3. 同一啟動的1x/4x/off量測（iteration3/results/20261218T171629Z）：中位數帶內功率42.803/160.459/18.010數位樣本平方單位。估算excess/background為1.388/8.981dB，excess增幅7.593dB。此估算假設背景平穩，不是校準RF dBm或精確SNR。少數頻帶外突發干擾會大幅污染整體平均。
4. 前次1xADC資料中，97.921%的CP相關乘積分量經舊程式>>>8後只剩0/-1（iteration5/correlation_precision_evidence.json）。已確認數值精度損失；分離快照無法還原連續運行的相關峰歷史。
5. 4x測試暴露TX削波。先前將IFFT縮放誤算成/16，正確為{00,01,01}總共右移2bit，即/4。官方AMD位元精確Cmodel依實際HWH設定執行，1x最大分量31303、IFFT overflow0；4x有75/256I/Q分量削波，理想通道仍產生46.40%EVM與15/132payload bit errors（iteration3/tx_clipping_model.json）。因此不得再聲稱4x有充足headroom。

## 已實作的改善

- 校準品質檢查：沒有合格時窗時保存診斷並回報失敗，避免選出最不差的時窗就視為鎖定。
- Pilot匹配同步、低通、兩個pilot通道平均與雜訊正則化；同步/通道估計不使用後段評估payload標籤。
- 原始擷取直接同步GPIO電位：1x/4x/off各100快照均0觸發重試。
- 窄頻候選：CIC3收發速率轉換512倍，PL時脈仍307.2MHz；OFDM有效取樣率600kS/s、64FFT、33資料子載波、16QAM。子載波間距9.375kHz，名義資料頻帶約309.375kHz，含額外pilot約328.125kHz。這是明確的頻寬與吞吐率變更，不是原158MHz資料頻寬下的同條件改善。
- RX CIC後數位增益128用來保存DSP精度，不能增加RF SNR；強纜線訊號可能飽和，屬於天線設定。TX維持1x。
- 修正FFT對間斷valid的處理；保留64筆/視窗與正確tlast/背壓握手。
- CP相關乘法32bit、複數加減33bit、累加40bit與41bit內部峰值比較；只對debug輸出飽和。修正緩衝初始化期間累加器可能讀到未知值的流程。
- 乘法與複數加減分級暫存，解決先前delaymemory→DSP複數乘法的時序長路徑；不以放寬例外約束繞過時序。

## 已驗證與未驗證

- CIC在R8與R512：各5000隨機週期，包含valid間斷/DAC背壓，與48bit整數模型一致。
- FFT視窗：10個間斷valid視窗，各64筆、正確tlast、無重複資料。
- 弱訊號相關器：初始化、34個視窗、2176有序FFT樣本與動態advance變更通過。分級乘法版也通過。
- 獨立FIR/upfirdn窄頻模擬（使用官方IFFT輸出與舊實測量級的RFgain/noise假設）：4.960%EVM、0/29172mismatches。這不是實際RF結果。
- 第一個未分級的窄頻硬體候選繞線WNS−.445ns，未部署。最終分級版已通過setup/hold（WNS+.015ns、WHS+.005ns）與4項bus-skew，沒有critical warning；bit/HWH雜湊與結構已驗證。時序餘裕較小，不是跨環境或完整CDC認證。
- 實板結果與部署如下。

## 實板完成結果

| 模式 | 擷取次數 | EVM | 已知參考bit errors |
|---|---:|---:|---:|
| 窄頻PL等化，第1次啟動 |100|5.4498%|0/178400|
| 窄頻PL等化，獨立第2次啟動 |100|6.0266%|0/177504|
| 原始PRBS，獨立初始化 |100|DD-EVM5.9722%|未量測TX PRBS相位，不報BER|

前兩次皆通過校準與工程驗收門檻，合計0/355904已測試bits。每個快照先使用132筆訓練樣本，再用後段資料比對。不是只靠pilot自等化點判斷成功。有限測試、重複payload與相關通道不支持「真實BER永遠為0」或獨立bit統計認證。

第1次CIC後TX-on/off RMS為571.09/22.89數位單位，估算excess/background27.94dB；CP coherence中位峰值0.99585on、0.10509off。CIC前後ADC快照皆未發現分量飽和。這是數位擷取比較，未做校準RF功率量測。RF路徑損耗的物理細項（距離、天線增益與失配）尚未各別量測；現有證據足以確認原設定的弱訊號與DSP精度問題。

### 實際部署與操作

- 主機：`/home/icclz1/FPGA_class/lab7_air_narrow`
- 板上：`/home/xilinx/fpga_class/lab7_air_narrow`
- [操作說明](/home/icclz1/FPGA_class/lab7_air_narrow/README.md)
- [第1次PL星座圖](/home/icclz1/FPGA_class/lab7_verify/iteration5/results/20261218T175253Z/pl_metrics/constellation_evm.png)
- [第2次PL星座圖](/home/icclz1/FPGA_class/lab7_verify/iteration5/results/restart_validation_2/pl_metrics/constellation_evm.png)
- [PRBS星座圖](/home/icclz1/FPGA_class/lab7_verify/iteration5/results/prbs_validation_1/metrics/prbs_constellation.png)

最終doctor確認RFSoC4x2、PYNQ/xrfdc/xrfclk、位址與bit/HWH雜湊正常，FPGA operating；兩個DAC tile皆已關閉。一般初始化含自動校準、EQ100快照與raw1024筆擷取已透過正常driver函式驗證。主機remote.py已部署並執行doctor/status。原寬頻版仍保留。

bit SHA256：`97c773c92a6af40476e43a443a2944c12f169647e488f74a4fa2ea96901708cd`
HWH SHA256：`4142febc7d35c27b62a85e073b39580c2d62ab3d44307a2ac6b638658778f929`

### 結論與限制

此次改善來自縮小雜訊頻寬、保留CP相關精度及修正間斷valid處理。不能靠任意數位加大振幅補償低SNR；4x削波模型與實測顯示其限制。保留64FFT/33資料子載波/16QAM/PL處理，但已降低頻寬與資料率（名義未編碼payload319.35kbit/s）。若必須維持原約158MHz資料頻寬，需要另行改善實體RF鏈路與做相應量測，不能將此次窄頻結果直接套用。

## 來源

- AMD PG109，SCALE_SCH每一組兩bit代表右移位數：https://docs.amd.com/r/en-US/pg109-xfft/Pipelined-Streaming-I/O-Architecture
- RealDigital RFSoC4x2手冊revA6，RF輸入為電容/balun被動鏈路，無內建主動RF放大：https://www.realdigital.org/downloads/d6a7543b5033e5dadde272a48bcb5090.pdf
- MathWorks custom OFDM，使用偵測門檻、CP相關與同步：https://www.mathworks.com/help/wireless-hdl/ug/intro-custom-ofdm.html
- NXP AN3059，OFDM通道估計及LS/MMSE：https://www.nxp.com/docs/en/application-note/AN3059.pdf
