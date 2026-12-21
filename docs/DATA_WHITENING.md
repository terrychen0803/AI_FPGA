# 固定資料白化：目的、介面與驗證

## 原始證據

results/demo_resume_20261219_100：未縮幅65筆（shift0）的應用評估BER0／336512、EVM6.61767%；縮幅35筆（shift1）為70／180992、EVM12.50214%。這是同輪資料的分層結果，不是對所有鏈路條件的因果證明。

## 方法

在16 Bytes應用紀錄完成CRC後，AXI寫入前，以公開固定128-bit mask XOR。PL仍負責既有QAM／IFFT／CP／RF資料路徑；此白化步驟在ARM軟體，未聲稱新增PL scrambler。接收端完成QAM hard decision後用相同mask還原，再檢查原CRC／版本／欄位。

mask：`30a3c8b3a9f438936b7b1a5dccabf810`。來源為PRBS7、seed0x7f、x^7+x^6+1、MSB first、跳過17 bits後取128 bits；預先固定，未從100筆資料搜尋最佳mask。

目的為打散低熵欄位的QAM排列以降低IFFT高峰值機會；不提供加密、保密或身分驗證，也不保證任意16 Bytes都能保持原幅度。原逐筆AMD Cmodel預檢及shift0..2保留，不會以白化為理由忽略overflow。

## 介面

- `prepare_tx_records.py --whitening`：預檢實際wire bytes，同時保存原payload SHA、wire bytes/SHA、mode與選定shift。
- `run_payload_rf.py`：檢查原payload及wire bytes一致性，將wire bytes寫入TX，接收只知道公開固定mode，不使用該筆TX labels作同步。
- `decode_snapshot(..., whitening=True)`：還原後才做CRC。raw mapping模式只核對還原bytes與padding，不假稱原始全0／全1是合法應用CRC紀錄。
- `analyze_application_rf.py`：以實際wire QAM符號作參考，包含CRC失敗資料；原payload及wire經XOR前後的bit差異數相同。

預設不白化，以保留舊資料與工具行為；明確傳`--whitening`啟用。CRC成功紀錄的payload_hex仍是還原的原始應用bytes。

## 已取得證據

- 同一組100筆真實DPU紀錄，AMD bit-accurate預檢由65筆shift0改善為99筆shift0，仍有1筆shift1。
- 四組固定mapping向量（全0、全1、交錯、遞增）白化後均可shift0。
- 合成IQ的100筆不同phase完整還原、CRC及原bytes比對PASS；不將此當RF結果。
- 舊scalar硬體上的四組白化mapping實測4／4成功，mapping EVM8.00473%、BER0／20736，DAC關閉。這是raw mapping測試，不是AI／應用CRC通過的證明。

## 對照測試

`demo_scalar_whitening_100`重播已保存的真實DPU輸出，不重新執行推論；與原100筆使用相同bytes、相同舊硬體及固定FFT advance24。所有時間變動、天線及通道條件仍可能影響結果，不能當隨機化對照實驗或單憑一次測試宣稱因果。

平滑濾波EMA另以新硬體驗證，避免把其效果混稱為白化本身的改善。

對照RF結果：100／100筆取得、應用EVM7.52235%、BER15／518400，CRC／格式失敗5／4050；reference0／178784，gate通過。新EMA完整流程另有固定window失敗及自動校準burst失敗，不能混為白化對照成功。
