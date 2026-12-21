set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_dpu_project/project_3.xpr
open_bd_design $root/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
set_property offset 0x80010000 [get_bd_addr_segs /zynq_ultra_ps_e_0/Data/SEG_DPUCZDX8G_1_reg0]
set_property offset 0x80000000 [get_bd_addr_segs /zynq_ultra_ps_e_0/Data/SEG_dpu_irq_controller_Reg]
validate_bd_design
save_bd_design
set f [open $root/coexist_address_compat_readback.txt w]
puts $f "DPU first-control and INTC base addresses follow the known-working reference. Single CU IRQ0 maps to concat In0; xclbin must use interrupt_id0."
foreach name {SEG_DPUCZDX8G_1_reg0 SEG_dpu_irq_controller_Reg} {
 set s [get_bd_addr_segs /zynq_ultra_ps_e_0/Data/$name]
 puts $f "$name OFFSET=[get_property OFFSET $s] RANGE=[get_property RANGE $s]"
}
close $f
foreach r [get_runs -filter {IS_SYNTHESIS == 1}] {reset_run $r}
close_project
source $root/build_coexist.tcl
