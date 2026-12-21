set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_dpu_project/project_3.xpr
open_bd_design $root/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
set_property CONFIG.PSU__DDRC__ROW_ADDR_COUNT 16 [get_bd_cells zynq_ultra_ps_e_0]
create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:1.0 dpu_control_smc
# Native2024.2 workflow: settings grounded in native readback and RFSoC4x2 reference.
set_property -dict [list CONFIG.PRIM_SOURCE No_buffer CONFIG.PRIM_IN_FREQ 99.999985 CONFIG.NUM_OUT_CLKS 2 CONFIG.CLKOUT2_USED true CONFIG.CLKOUT1_REQUESTED_OUT_FREQ 300 CONFIG.CLKOUT2_REQUESTED_OUT_FREQ 600 CONFIG.USE_RESET true CONFIG.RESET_TYPE ACTIVE_LOW] [get_bd_cells dpu_clocks]
set_property -dict [list CONFIG.NUM_SI 3 CONFIG.NUM_MI 1] [get_bd_cells dpu_memory_smc]
set_property -dict [list CONFIG.PROTOCOL AXI4LITE CONFIG.DATA_WIDTH 32 CONFIG.ACLK_ASYNC 1] [get_bd_cells dpu_control_cc]
set_property -dict [list CONFIG.C_KIND_OF_INTR 0xFFFFFFFF CONFIG.C_ASYNC_INTR 0xFFFFFFFF CONFIG.C_IRQ_IS_LEVEL 1 CONFIG.C_HAS_FAST 0] [get_bd_cells dpu_irq_controller]
set_property CONFIG.NUM_PORTS 32 [get_bd_cells dpu_irq_concat]
set_property -dict [list CONFIG.CONST_WIDTH 1 CONFIG.CONST_VAL 0] [get_bd_cells dpu_irq_zero]
set_property -dict [list CONFIG.PSU__DDRC__ROW_ADDR_COUNT 16 CONFIG.PSU__USE__S_AXI_GP2 1] [get_bd_cells zynq_ultra_ps_e_0]
set_property CONFIG.NUM_MI 6 [get_bd_cells axi_smc]
set_property CONFIG.PSU__USE__M_AXI_GP2 1 [get_bd_cells zynq_ultra_ps_e_0]
set_property -dict [list CONFIG.NUM_SI 1 CONFIG.NUM_MI 2] [get_bd_cells dpu_control_smc]
proc wire {args} {
    set pins {};foreach name $args {set p [get_bd_pins $name];if {[llength $p]!=1} {error "Pin not unique: $name"};lappend pins $p}
    connect_bd_net {*}$pins
}
proc axi {a b} {connect_bd_intf_net [get_bd_intf_pins $a] [get_bd_intf_pins $b]}
wire zynq_ultra_ps_e_0/pl_clk0 dpu_clocks/clk_in1 dpu_control_cc/s_axi_aclk dpu_irq_controller/s_axi_aclk dpu_control_smc/aclk zynq_ultra_ps_e_0/maxihpm0_lpd_aclk
wire zynq_ultra_ps_e_0/pl_resetn0 dpu_clocks/resetn dpu_reset_300/ext_reset_in dpu_reset_600/ext_reset_in
wire rst_ps8_0_99M/peripheral_aresetn dpu_control_cc/s_axi_aresetn dpu_irq_controller/s_axi_aresetn dpu_control_smc/aresetn
wire dpu_clocks/clk_out1 dpu_reset_300/slowest_sync_clk DPUCZDX8G_1/aclk dpu_memory_smc/aclk dpu_control_cc/m_axi_aclk zynq_ultra_ps_e_0/saxihp0_fpd_aclk
wire dpu_clocks/clk_out2 dpu_reset_600/slowest_sync_clk DPUCZDX8G_1/ap_clk_2
wire dpu_clocks/locked dpu_reset_300/dcm_locked dpu_reset_600/dcm_locked
wire dpu_reset_300/peripheral_aresetn DPUCZDX8G_1/aresetn dpu_control_cc/m_axi_aresetn dpu_memory_smc/aresetn
wire dpu_reset_600/peripheral_aresetn DPUCZDX8G_1/ap_rst_n_2
wire dpu_irq_zero/dout dpu_reset_300/aux_reset_in dpu_reset_600/aux_reset_in dpu_reset_300/mb_debug_sys_rst dpu_reset_600/mb_debug_sys_rst
axi zynq_ultra_ps_e_0/M_AXI_HPM0_LPD dpu_control_smc/S00_AXI
axi dpu_control_smc/M00_AXI dpu_control_cc/S_AXI
axi dpu_control_cc/M_AXI DPUCZDX8G_1/S_AXI_CONTROL
axi dpu_control_smc/M01_AXI dpu_irq_controller/s_axi
axi DPUCZDX8G_1/M_AXI_GP0 dpu_memory_smc/S00_AXI
axi DPUCZDX8G_1/M_AXI_HP0 dpu_memory_smc/S01_AXI
axi DPUCZDX8G_1/M_AXI_HP2 dpu_memory_smc/S02_AXI
axi dpu_memory_smc/M00_AXI zynq_ultra_ps_e_0/S_AXI_HP0_FPD
wire DPUCZDX8G_1/interrupt dpu_irq_concat/In0
for {set n 1} {$n<32} {incr n} {wire dpu_irq_zero/dout dpu_irq_concat/In$n}
wire dpu_irq_concat/dout dpu_irq_controller/intr
wire dpu_irq_controller/irq zynq_ultra_ps_e_0/pl_ps_irq0
set cpu [get_bd_addr_spaces /zynq_ultra_ps_e_0/Data]
set dpu_seg [get_bd_addr_segs /DPUCZDX8G_1/S_AXI_CONTROL/*]
set irq_seg [get_bd_addr_segs /dpu_irq_controller/s_axi/*]
if {[llength $dpu_seg]!=1 || [llength $irq_seg]!=1} {error "New control segments must resolve uniquely"}
assign_bd_address -offset 0x80010000 -range 0x00010000 -target_address_space $cpu $dpu_seg
assign_bd_address -offset 0x80000000 -range 0x00010000 -target_address_space $cpu $irq_seg
set ddr [get_bd_addr_segs /zynq_ultra_ps_e_0/SAXIGP2/HP0_DDR_LOW]
set spaces {}
foreach name {M_AXI_GP0 M_AXI_HP0 M_AXI_HP2} {
 set space [get_bd_addr_spaces /DPUCZDX8G_1/$name]
 if {[llength $space]!=1} {error "Master address space not unique: $name"}
 lappend spaces $space
}
if {[llength $ddr]!=1 || [llength $spaces]!=3} {error "Expected one low-DDR segment and three DPU master address spaces; observed $ddr / $spaces"}
foreach space $spaces {assign_bd_address -target_address_space $space $ddr}
validate_bd_design
foreach c {dpu_reset_300 dpu_reset_600} {if {[get_property CONFIG.C_EXT_RESET_HIGH [get_bd_cells $c]]!=0} {error "Reset polarity did not propagate active-low"}}
if {[get_property CONFIG.C_NUM_INTR_INPUTS [get_bd_cells dpu_irq_controller]]!=32} {error "IRQ width did not propagate to32"}
save_bd_design
set f [open $root/coexist_connected_readback.txt w]
puts $f "VALIDATE_BD_DESIGN completed; not yet synthesized or runtime-verified"
foreach c {DPUCZDX8G_1 dpu_clocks dpu_reset_300 dpu_reset_600 dpu_control_cc dpu_memory_smc dpu_irq_controller dpu_control_smc axi_smc zynq_ultra_ps_e_0} {
 puts $f "CELL $c"
 foreach p [lsort [list_property [get_bd_cells $c]]] {if {[string match CONFIG.* $p]} {puts $f "$p=[get_property $p [get_bd_cells $c]]"}}
}
foreach space [get_bd_addr_spaces] {
 puts $f "SPACE $space"
 foreach seg [get_bd_addr_segs -of_objects $space] {puts $f "SEG $seg OFFSET=[get_property OFFSET $seg] RANGE=[get_property RANGE $seg]"}
}
close $f
close_project
