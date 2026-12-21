



set_false_path -from [get_clocks clk_pl_0] -to [get_clocks RFADC0_CLK]

set_property C_CLK_INPUT_FREQ_HZ 300000000 [get_debug_cores dbg_hub]
set_property C_ENABLE_CLK_DIVIDER false [get_debug_cores dbg_hub]
set_property C_USER_SCAN_CHAIN 1 [get_debug_cores dbg_hub]

connect_debug_port dbg_hub/clk [get_nets clk]

# Application ACK: asynchronous entry only; stage-to-stage timing remains enabled.
set_false_path -to [get_pins -hier -filter {NAME =~ */test_memory_write_0/inst/ack_meta_reg/D}]
