# Run against a writable copy of the final linked project, never the deployed image.
set project [file normalize [lindex $argv 0]]
set rtl [file dirname [file normalize [info script]]]
open_project $project
set control [get_files */lab7_control_narrow.v]
if {[llength $control] != 1} {error "Expected exactly one control RTL source"}
set fd [open [file join $rtl lab7_batch_control.v] r]
set text [string map {lab7_batch_control lab7_control_narrow} [read $fd]]
close $fd
set control_path [file normalize [get_property NAME $control]]
if {![string match "[file dirname $project]/*" $control_path]} {
    remove_files $control
    set control_path [file join [file dirname $project] lab7_control_narrow.v]
    set add_control 1
}
set fd [open $control_path w]
puts -nonewline $fd $text
close $fd
if {[info exists add_control]} {add_files -norecurse $control_path}
add_files -norecurse [file join $rtl ofdm_rx_axis.v]
update_compile_order -fileset sources_1
set bd [get_files */design_1.bd]
open_bd_design $bd
if {[info exists ::env(BATCH_DPU_MAIN_MHZ)]} {
    set main_freq $::env(BATCH_DPU_MAIN_MHZ)
    set dsp_freq [expr {2*$main_freq}]
    set_property -dict [list CONFIG.CLKOUT1_REQUESTED_OUT_FREQ $main_freq CONFIG.CLKOUT2_REQUESTED_OUT_FREQ $dsp_freq] [get_bd_cells kernel_clocks]
    puts "BATCH_DPU_CLOCKS main=$main_freq dsp=$dsp_freq"
}
update_module_reference [get_ips design_1_test_memory_write_0_3]
current_bd_instance [get_bd_cells data_capture]
create_bd_pin -dir O -from 31 -to 0 batch_rx_config
connect_bd_net [get_bd_pins test_memory_write_0/batch_rx_config] [get_bd_pins batch_rx_config]
current_bd_instance /
create_bd_cell -type module -reference ofdm_rx_axis rx_batch
foreach {source sink} {
 OFDM_TRX/sys_clk rx_batch/clk
 OFDM_TRX/sys_rst_n rx_batch/resetn
 OFDM_TRX/dout_I rx_batch/i_data
 OFDM_TRX/dout_Q rx_batch/q_data
 OFDM_TRX/eq_valid rx_batch/eq_valid
 data_capture/batch_rx_config rx_batch/config_word
} {connect_bd_net [get_bd_pins $source] [get_bd_pins $sink]}
set fifo [create_bd_cell -type ip -vlnv xilinx.com:ip:axis_data_fifo:2.0 rx_batch_fifo]
set_property -dict [list CONFIG.IS_ACLK_ASYNC {1} CONFIG.TDATA_NUM_BYTES {4} CONFIG.HAS_TLAST {1} CONFIG.FIFO_DEPTH {1024}] $fifo
set dma [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_dma:7.1 rx_dma]
set_property -dict [list CONFIG.c_include_sg {0} CONFIG.c_include_mm2s {0} CONFIG.c_include_s2mm {1} CONFIG.c_sg_length_width {23} CONFIG.c_m_axi_s2mm_data_width {64} CONFIG.c_s_axis_s2mm_tdata_width {32}] $dma
set ps [get_bd_cells zynq_ultra_ps_e_0]
set_property CONFIG.PSU__USE__S_AXI_GP3 1 $ps
set mem [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:1.0 rx_dma_memory]
set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {1}] $mem
set_property CONFIG.NUM_MI 7 [get_bd_cells axi_smc]
connect_bd_intf_net [get_bd_intf_pins rx_batch/M_AXIS] [get_bd_intf_pins rx_batch_fifo/S_AXIS]
connect_bd_intf_net [get_bd_intf_pins rx_batch_fifo/M_AXIS] [get_bd_intf_pins rx_dma/S_AXIS_S2MM]
connect_bd_intf_net [get_bd_intf_pins rx_dma/M_AXI_S2MM] [get_bd_intf_pins rx_dma_memory/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins rx_dma_memory/M00_AXI] [get_bd_intf_pins $ps/S_AXI_HP1_FPD]
connect_bd_intf_net [get_bd_intf_pins axi_smc/M06_AXI] [get_bd_intf_pins rx_dma/S_AXI_LITE]
foreach pin {rx_batch_fifo/m_axis_aclk rx_dma/s_axi_lite_aclk rx_dma/m_axi_s2mm_aclk rx_dma_memory/aclk zynq_ultra_ps_e_0/saxihp1_fpd_aclk} {
 connect_bd_net [get_bd_pins $ps/pl_clk0] [get_bd_pins $pin]
}
connect_bd_net [get_bd_pins OFDM_TRX/sys_clk] [get_bd_pins rx_batch_fifo/s_axis_aclk]
connect_bd_net [get_bd_pins OFDM_TRX/sys_rst_n] [get_bd_pins rx_batch_fifo/s_axis_aresetn]
foreach pin {rx_dma/axi_resetn rx_dma_memory/aresetn} {
 connect_bd_net [get_bd_pins rst_ps8_0_99M/peripheral_aresetn] [get_bd_pins $pin]
}
assign_bd_address -offset 0xA0100000 -range 0x10000 -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs rx_dma/S_AXI_LITE/Reg] -force
assign_bd_address
validate_bd_design
save_bd_design
generate_target all $bd
if {[llength $argv] > 1} {write_hw_platform -hw -file [file normalize [lindex $argv 1]]}
puts "BATCH_BD_READY"
close_project
