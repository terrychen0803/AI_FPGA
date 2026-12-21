# Lab7 天線窄頻版（SD／SSH／Tailscale）

## 已驗證的設定

- RFSoC4x2：DAC B天線 → 空中 → ADC C天線，500MHz。
- OFDM收發、CIC速率轉換、FFT、通道估計與等化都在PL執行；PS透過SSH控制並擷取結果。
- 64點FFT、CP60、33資料子載波、16QAM；額外2個pilot偵測子載波。
- 有效取樣率600kS/s；子載波間距9.375kHz。名義資料頻寬309.375kHz，含額外pilot約328.125kHz（不是實測99%占用頻寬）。
- 這是較低頻寬與較低資料率版本。每248取樣有1個33*4bit資料symbol，名義未編碼payload率約319.35kbit/s；CP與pilot已計入，沒有FEC。
- RFDC維持4.9152GSPS與16倍硬體內插／抽取；PL再以CIC3做512倍速率轉換。TX數位增益1x；RX CIC後增益128只保留數位精度，不提升RF SNR。
- RX增益128是目前天線設定，強纜線輸入可能飽和。原寬頻／纜線版本仍在 `/home/icclz1/FPGA_class/lab7_sd`。

## 一般PRBS星座圖操作

在主機：

```bash
cd /home/icclz1/FPGA_class/lab7_air_narrow
python3 remote.py doctor
python3 remote.py init
python3 remote.py capture --frames 100 > prbs.csv
python3 remote.py stop
```

`init`會啟動RF並自動校準FFT時窗；沒有合格時窗會回報錯誤並關閉DAC。擷取完成後請執行`stop`。

分析PRBS星座圖（主機已有分析環境）：

```bash
/home/icclz1/FPGA_class/lab7_verify/iteration3/.venv/bin/python analyze_prbs.py prbs.csv --out prbs_metrics
```

PRBS只報decision-directed EVM；沒有擷取TX PRBS相位，因此不能把最近星座點判決當成真正BER。

## 已知參考資料的EVM／BER

在主機：

```bash
cd /home/icclz1/FPGA_class/lab7_air_narrow
python3 remote.py init --known-payload
python3 remote.py capture --frames 100 > reference.csv
python3 remote.py stop
/home/icclz1/FPGA_class/lab7_verify/iteration3/.venv/bin/python analyze.py reference.csv --out reference_metrics
```

分析器在每個快照的前132筆尋找pilot位置與估計複數增益，後段payload才納入EVM／BER。所有資料子載波均比對原定16QAM標籤，不做評估資料的逐子載波事後修正。

有限測試的0bit errors不代表真實BER永久為0；已知payload重複，不能宣稱獨立bit試驗或任何無線標準認證。

## Raw ADC擷取

`python3 remote.py capture --source raw --frames 1`預設取得CIC後ADC C的1024筆有效凍結樣本。不要誤當307.2MS/s；預設是600kS/s。進階測試程式可設定控制word的bit11取得CIC前307.2MS/s原始資料。RAW與EQ均檢查完成標記與凍結狀態，最多1024筆。

## 部署、路徑與重建

- 主機：`/home/icclz1/FPGA_class/lab7_air_narrow`
- 板上：`/home/xilinx/fpga_class/lab7_air_narrow`
- 預設SSH：`xilinx@100.109.2.34`；USB網路可加`--host 192.168.3.1`。
- `remote.py deploy`同步本目錄並執行doctor；檢查bit/HWH SHA256。`doctor`不重載FPGA、不發射。
- Vivado2024.2建置專案與來源：`/home/icclz1/FPGA_class/lab7_verify/project_3`、`iteration5`。
- 已修改BD請用`iteration5/rebuild.tcl`；`build.tcl`是一次性BD修改腳本，不可盲目重跑。
- 目前bit SHA256：`97c773c92a6af40476e43a443a2944c12f169647e488f74a4fa2ea96901708cd`
- HWH SHA256：`4142febc7d35c27b62a85e073b39580c2d62ab3d44307a2ac6b638658778f929`
- 最終WNS+0.015ns、WHS+0.005ns，4項bus-skew通過。餘裕偏小；已有例外約束，並非完整CDC或跨環境時序認證。
- 詳細調研與測試資料：`/home/icclz1/FPGA_class/lab7_verify/ANTENNA_REPORT.md`。

## 本次實板結果

兩次獨立已知參考PL測試：EVM5.4498%／6.0266%，合計0/355904已測試bit errors；PRBS DD-EVM5.9722%（不報PRBS BER）。最後DAC已關閉。完整報告與原始資料見上方ANTENNA_REPORT.md。
