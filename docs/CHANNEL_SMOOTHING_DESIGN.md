# Pilot 通道估計平滑版本：設計與驗證條件

## 改動原因

原channelEst在pilot符號中，對每個載波直接保存當次帶正負號修正的RX pilot，下一個data符號使用該值等化。單次pilot的估計雜訊會同時影響該次資料。原pilot輸出的等化分子與估計分母來自同一次pilot，因此後端看到的pilot幾乎是理想值；對此EQ輸出再次做pilot追蹤，無法取回未保存的raw channel資訊。離線實驗已確認沒有改善，不能把它當新的有效等化器。

## 新版本

每個載波維護複數通道估計：

`H[n] = H[n-1] + floor((H_pilot[n] - H[n-1]) / 4)`

I/Q分開計算，17-bit signed差分及加法，存回16-bit。首次觀察直接初始化為該次pilot估計，不從0慢慢收斂。data符號不更新估計；reset清除64個初始化旗標。pilot與data的輸出通道參考都使用濾波後估計，其餘資料／valid／bin延遲維持原介面。

這是alpha=1/4的IIR／EMA，不增加TX功率、不使用TX辨識payload作接收校正，也沒有改變調變階數或CRC格式。

## 可檢驗假設與適用範圍

對靜態通道與獨立白雜訊，EMA估計雜訊的理論穩態方差比為alpha/(2-alpha)=1/7；這不是整體接收雜訊或EVM必然降低同樣比例的保證。真實pilot/data雜訊相關性、定點誤差、通道變動及失真仍會影響結果。

目前600kS/s、64FFT+60CP、pilot/data交替，pilot更新週期約413.3us。10ms應用紀錄等待涵蓋約24次更新，線性步階殘差約(3/4)^24≈0.1%。因此同一record前的pre-IFFT shift改變仍需保留既有settle，不可以移除等待直接量測過渡期。

此版本先針對5cm固定天線測試。不能由此推論移動通道、長距離或快速fading表現。

## 已完成的有限RTL驗證

`hardware/sim/tb_channel_smoothing.v`／`logs/channel_smoothing_sim.log`：64載波、8輪含正負值的更新，逐筆比對signed算術reference，驗證data hold及reset重新初始化，PASS。此模擬不證明RF品質或完整系統時序。

## 部署與採用條件

1. routed時序與bus-skew通過；核對ACK例外及CDC報告，修正XDC中不受支援的if語法。
2. 6筆與100筆新的真實辨識資料RF擷取，保留所有失敗資料。
3. 分開比較reference及application EVM／BER，另報CRC／格式失敗、每筆正確收到情況及DAC關閉狀態。
4. 若沒有改善或破壞同步／穩定性，保留數據並回退，不因理論推估而直接宣布成功。

原時序成功版本保存在hardware/payload_scalar_baseline；目前部署仍為舊版。新版本已完成時序及部署。四組mapping的EVM5.25%、BER0，但重新DPU後的完整流程仍未通過（固定window失敗、自動校準一個snapshot有7bit burst），尚未證明整體改善可穩定重現。詳INTEGRATION_RESULTS.md。
