# Application ACK CDC 查核

2026-12-19，Vivado2024.2，原routed checkpoint。

ACK跨 RFADC0_CLK（307.2MHz）到 clk_pl_0（100MHz）。ack_meta_reg及ack_sync_reg均為ASYNC_REG=1。all_fanin確認來源為TX app_ack_reg_replica，all_fanout確認第一級Q僅到第二級D。第一級不是同步時序關係，對其D pin加入精確set_false_path；沒有排除整個反向時脈群組。第二級仍正常檢查，setup slack +9.604ns。

原布局不需改變，加入入口約束後完整timing summary通過；RFADC0_CLK仍只有+0.005ns餘裕。完整報告包含原有及新應用CDC warnings，並非CDC零警告的宣告。

report_cdc列出38項Critical（6項launch fanout、32項RFDC非FD primitive路徑），沒有指向新test_memory_write/tx_gen路徑的Critical。新增payload bundle被辨識為clock-enable-controlled CDC warning，仍依賴TX token兩級同步、payload在ACK前保持及符號邊界擷取的握手契約；不把false-path當作資料一致性證明。現有RTL模擬是有限案例驗證，不是形式化CDC簽核。

證據：hardware/ack_cdc_audit.txt、ack_cdc_before.txt、ack_sync_stage_timing.txt、payload_timing_ack_audit.txt、payload_cdc_audit.txt。既有bus-skew四項檢查均MET，最小餘裕+2.247ns。

約束保存於隔離工程project_3.srcs/constrs_1/new/timeing_constr.xdc。hardware/export_ack_fixed.tcl由原routed implementation套用約束、重新輸出checkpoint/bitstream/XSA並重新產出報告；不可將舊失敗報告配舊XSA宣稱成功。
