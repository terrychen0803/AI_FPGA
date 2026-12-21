# OFDM PHY 與應用封包規格

本專案是 RFSoC4x2 單板的窄頻 OTA 實驗。OFDM 使用既有 Lab7 RTL，新增低速率橋接、同步、通道估計、應用 payload 和 CRC。實際交通物件資料由 PL 發射並經實體 DAC B / ADC C 天線路徑接收；介面顯示為實板解碼結果。

## PHY parameters

| Parameter | Final design |
|---|---|
| Device | RFSoC4x2, ZU48DR xczu48dr-ffvg1517-2-e |
| Carrier | 500 MHz RF DAC B → antenna → ADC C; runtime TX +500 MHz and RX −500 MHz mixer settings |
| RFDC converter sample rate | 4.9152 GS/s for enabled tiles 0/2 (HWH configuration) |
| RFDC interpolation / decimation | 16 / 16, enabled paths |
| Complex converter stream | 307.2 MS/s |
| Digital rate change | 512, TX/RX rate bridge / CIC |
| OFDM complex sample rate | 600 kS/s |
| FFT/IFFT | 64 points |
| Subcarrier spacing | 9.375 kHz (600 kHz / 64) |
| Cyclic prefix | 60 samples |
| Useful symbol / CP / total symbol | 106.667 / 100 / 206.667 µs |
| Data bins (FFT index) | 0–16, 48–63 (33 bins) |
| Additional pilot detection bins | 2, pilot-inclusive 35 bins |
| Nominal occupied data / pilot-inclusive bandwidth | 309.375 / 328.125 kHz (bin count × spacing; not measured spectrum mask) |
| Modulation | 16-QAM, 4 bits per data bin |
| Pilot | BPSK-like known real ±8192; alternating reference and data symbols |
| Frame | One pilot OFDM symbol + one data OFDM symbol, 248 samples, 413.333 µs |
| Raw symbol payload rate | 319.355 kbit/s = 132 × 600000 / 248 |
| Application record rate | 309.677 kbit/s = 128 × 600000 / 248 (ideal repeated record rate; excludes software/guard/calibration) |
| FEC | None |
| Whitening | Fixed PRBS7 XOR mask; public, no secrecy |
| EQ capture | 1024 valid-only complex samples per frozen snapshot |
| RF initialization | Once per Live batch; DAC off at completion |

The 33rd nibble is padding, so 32 nibbles carry the 16-byte record. The actual UI latency includes batch preprocessing, inference, network, preflight, RF calibration and capture; the nominal PHY rate is not application delivered throughput.

## Mapping and synchronization

The source of truth is [decode_ofdm.py](../src/decode_ofdm.py), [tx_gen_tunable.v](../hardware/tx_gen_tunable.v) and [features.json](../deployment/coexist_vitis2024_2_csa_lpd_irqfix/features.json).

- I/Q alphabet in bit-index order: +7772, +2591, −7772, −2591. Nibble bits 1:0 choose I and 3:2 choose Q. Mapping uses MSB nibble first.
- Pilot sequence: fixed pattern in decode_ofdm.py. Receiver estimates candidate phase over an alternating 33+33 valid-bin sequence, fits complex gain using the first 132 valid samples from pilots, and requires normalized MSE < 0.1.
- FPGA CP correlation and FFT window advance: signed −60…+60 samples; channel estimation uses pilot EMA and fixed-point equalization. Details in [CHANNEL_SMOOTHING_DESIGN.md](CHANNEL_SMOOTHING_DESIGN.md).
- Application-only pre-IFFT TX scaling: 0–2 right-shift selected by bit-accurate AMD FFT model; the data and pilots use the same shift. RX CIC gain 128; TX gain control supports shifts 0–3.
- PRBS7 polynomial x^7+x^6+1, seed 0x7F, discard 17 bits; fixed mask 30a3c8b3a9f438936b7b1a5dccabf810.
- CRC-16/CCITT-FALSE: polynomial 0x1021, initial 0xFFFF, no reflection, xorout 0; computed on first 14 bytes before whitening. No FEC.

## Application record (network byte order)

| Byte offset | Size | Field |
|---:|---:|---|
| 0 | 1 | Version 1 |
| 1 | 1 | Valid flag 0/1 |
| 2 | 2 | Sequence |
| 4 | 1 | Class ID; 0=person, 255=empty, protocol reserves bicycle/car/motorcycle/bus/truck |
| 5 | 1 | Confidence, 0–255 |
| 6 | 8 | x1,y1,x2,y2 each uint16 normalized to image dimensions |
| 14 | 2 | CRC16 |

The deployed model recognizes only person. The other class IDs are reserved in the protocol. See [payload.py](../src/payload.py) and [PAYLOAD_INTERFACE.md](../hardware/PAYLOAD_INTERFACE.md) for AXI addresses, generation/ACK and CDC.

## Verified results

54/54 application records across ARM/DPU/GPU, each 18/18. Zero observed bit errors in 279,424 evaluation bits across repeated snapshots, EVM across nine runs 2.48–9.55%. Pooled EVM ARM 7.42%, DPU 4.78%, GPU 5.54%. The experiment is one-board OTA loopback, not a standalone remote RF receiver. BER counts repeated captured wire symbols, not independent live traffic or a certified link rate. Actual whole-system latency and component power are reported in [LIVE_GPU_BENCHMARK.md](LIVE_GPU_BENCHMARK.md).
