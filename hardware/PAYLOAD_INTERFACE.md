# 任意辨識紀錄 TX 介面

原 word0：bits7:0 advance、bit8 known、bits10:9 TX gain、bit11 raw；新增 bit12 application enable。

- `0xA0000004…0xA0000010`：word1…4，payload 的四個 big-endian uint32 數值。第一個word是16Bytes的前四個bytes組成的數值。
- `0xA0000014`：generation。PS先完整寫四個word，再寫與前次不同的generation（第一筆1）。
- `0xA0000018`：TX在pilot符號邊界鎖存後的ack generation。PS等待它等於提交代號，才改寫下一筆。
- PS提交期間必須等待ack；寫入中不能同時有另一個producer。
- 控制BRAM在100MHz domain先讀generation，再讀payload，再核對generation未變。輸出128bit保持至TX ack返回。
- app_toggle／ack使用雙級同步；128bit採bundled-data，在token同步後、完整pilot符號起點取樣，並保持完整資料符號。
- payload MSB nibble先送：slots0…31共128bits；slot32為0padding。資料bins仍是0…16、48…63。
- 應用模式前先用known reference校準；啟用app模式後不可用固定payload標籤做接收對齊。
- 舊baseline bit不具有此功能，必須核對新overlay manifest。

證據：`sim/simulation.log` 已通過獨立控制／TX時脈、同步BRAM、commit/ack、超過1024個accepted bins、pilot、mapping、padding及隨機背壓。此模擬不代表RF測試已完成。

## 振幅預檢補充

新增word0 bits14:13＝應用模式pre-IFFT右移0…2。pilot／data使用相同shift；在下一個pilot之前鎖存，避免第一個pilot bin沿用舊增益。先以`prepare_tx_records.py`對每筆payload及pilot跑官方AMD位元精確模型，選出無overflow且峰值≤32000的shift，並保存payload SHA256。RF driver只接受對應預檢紀錄。

目前100筆ARM行人結果均可用shift0，AMD模型峰值31480，無overflow。這不表示任意payload都能用shift0。不要將數位縮放當成RF功率校準。
