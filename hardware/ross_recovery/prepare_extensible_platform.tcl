# RFSoC4x2 OFDM platform for Vitis 2024.2 v++ link.
# Native syntax follows ROSS platform annotation and the RFSoC4x2 DPU-PYNQ example.
set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
set project $root/ofdm_ross_platform_project
set output $root/ross_recovery/ofdm_extensible.xsa
if {[file exists $output]} {error "Refusing to replace $output"}
open_project $project/project_3.xpr
set bd [get_files */design_1.bd]
if {[llength $bd] != 1} {error "Expected one BD, got $bd"}
open_bd_design $bd
validate_bd_design
set ps [get_bd_cells zynq_ultra_ps_e_0]
if {[llength $ps]!=1 || [llength [get_bd_cells -quiet DPUCZDX8G*]]} {error "Expected OFDM-only BD"}
# Leave DDR geometry as the previously verified OFDM image (17 rows).
if {[get_property CONFIG.PSU__DDRC__ROW_ADDR_COUNT $ps] != 17} {error "Unexpected DDR row geometry"}
# Dedicated kernel control via HPM1 and memory via the unused HP0/HP2/HP3 ports.
# The linker enables the declared PS interfaces, following the vendor platform example.
set_property PFM.AXI_PORT {M_AXI_HPM1_FPD {memport M_AXI_GP} S_AXI_HP0_FPD {memport S_AXI_HP sptag HP0 memory "zynq_ultra_ps_e_0 HP0_DDR_LOW"} S_AXI_HP2_FPD {memport S_AXI_HP sptag HP2 memory "zynq_ultra_ps_e_0 HP2_DDR_LOW"} S_AXI_HP3_FPD {memport S_AXI_HP sptag HP3 memory "zynq_ultra_ps_e_0 HP3_DDR_LOW"}} $ps
# Add a platform interrupt controller; its input is reserved for Vitis link.
set intc [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_intc:4.1 kernel_intc]
set_property -dict [list CONFIG.C_KIND_OF_INTR 0xFFFFFFFF CONFIG.C_ASYNC_INTR 0xFFFFFFFF CONFIG.C_IRQ_IS_LEVEL 1 CONFIG.C_HAS_FAST 0] $intc
set_property -dict [list CONFIG.PSU__DDRC__DEVICE_CAPACITY {16384 MBits} CONFIG.PSU__DDRC__ROW_ADDR_COUNT 17 CONFIG.PSU__USE__M_AXI_GP2 1] $ps
set ctrl [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:1.0 kernel_intc_smc]
set_property -dict [list CONFIG.NUM_SI 1 CONFIG.NUM_MI 1] $ctrl
connect_bd_intf_net [get_bd_intf_pins zynq_ultra_ps_e_0/M_AXI_HPM0_LPD] [get_bd_intf_pins kernel_intc_smc/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins kernel_intc_smc/M00_AXI] [get_bd_intf_pins kernel_intc/s_axi]
connect_bd_net [get_bd_pins zynq_ultra_ps_e_0/pl_clk0] [get_bd_pins zynq_ultra_ps_e_0/maxihpm0_lpd_aclk] [get_bd_pins kernel_intc_smc/aclk]
connect_bd_net [get_bd_pins rst_ps8_0_99M/peripheral_aresetn] [get_bd_pins kernel_intc_smc/aresetn]
connect_bd_net [get_bd_pins zynq_ultra_ps_e_0/pl_clk0] [get_bd_pins kernel_intc/s_axi_aclk]
connect_bd_net [get_bd_pins rst_ps8_0_99M/peripheral_aresetn] [get_bd_pins kernel_intc/s_axi_aresetn]
connect_bd_net [get_bd_pins kernel_intc/irq] [get_bd_pins zynq_ultra_ps_e_0/pl_ps_irq0]
assign_bd_address -offset 0x80000000 -range 0x00010000 -target_address_space [get_bd_addr_spaces zynq_ultra_ps_e_0/Data] [get_bd_addr_segs kernel_intc/s_axi/*]
set_property PFM.IRQ {intr {id 0 range 32}} $intc
# DPU main and DSP clocks use the previous routed 250/500MHz pair.
set clocks [create_bd_cell -type ip -vlnv xilinx.com:ip:clk_wiz:6.0 kernel_clocks]
set_property -dict [list CONFIG.PRIM_SOURCE No_buffer CONFIG.PRIM_IN_FREQ 99.999985 CONFIG.NUM_OUT_CLKS 2 CONFIG.CLKOUT2_USED true CONFIG.CLKOUT1_REQUESTED_OUT_FREQ 250 CONFIG.CLKOUT2_REQUESTED_OUT_FREQ 500 CONFIG.USE_RESET true CONFIG.RESET_TYPE ACTIVE_LOW] $clocks
connect_bd_net [get_bd_pins zynq_ultra_ps_e_0/pl_clk0] [get_bd_pins kernel_clocks/clk_in1]
connect_bd_net [get_bd_pins zynq_ultra_ps_e_0/pl_resetn0] [get_bd_pins kernel_clocks/resetn]
set zero [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:1.1 kernel_reset_zero]
set_property CONFIG.CONST_VAL 0 $zero
foreach {i name} {1 kernel_reset_250 2 kernel_reset_500} {
 create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 $name
 set_property CONFIG.C_AUX_RESET_HIGH 1 [get_bd_cells $name]
 connect_bd_net [get_bd_pins kernel_clocks/clk_out$i] [get_bd_pins $name/slowest_sync_clk]
 connect_bd_net [get_bd_pins kernel_clocks/locked] [get_bd_pins $name/dcm_locked]
 connect_bd_net [get_bd_pins zynq_ultra_ps_e_0/pl_resetn0] [get_bd_pins $name/ext_reset_in]
 connect_bd_net [get_bd_pins kernel_reset_zero/dout] [get_bd_pins $name/aux_reset_in] [get_bd_pins $name/mb_debug_sys_rst]
}
set_property PFM.CLOCK {clk_out1 {id 0 is_default true proc_sys_reset kernel_reset_250 status fixed} clk_out2 {id 1 is_default false proc_sys_reset kernel_reset_500 status fixed}} $clocks
set_property platform.extensible true [current_project]
set_property platform.default_output_type sd_card [current_project]
set_property platform.design_intent.embedded true [current_project]
set_property platform.design_intent.server_managed false [current_project]
set_property platform.design_intent.external_host false [current_project]
set_property platform.design_intent.datacenter false [current_project]
set_property pfm_name {realdigital:rfsoc4x2:ofdm:1.0} $bd
set_property platform.board_id rfsoc4x2 [current_project]
set_property platform.name ofdm [current_project]
set_property platform.description {RFSoC4x2 OFDM hardware platform for DPU kernel integration} [current_project]
validate_bd_design
save_bd_design
puts "AXI [get_property PFM.AXI_PORT $ps]"
puts "CLOCK [get_property PFM.CLOCK $clocks]"
puts "IRQ [get_property PFM.IRQ $intc]"
set_property synth_checkpoint_mode None $bd
generate_target all $bd
update_compile_order -fileset sources_1
write_hw_platform -hw -file $output
puts "PFM_EXPORT_DONE $output"
close_project
exit
