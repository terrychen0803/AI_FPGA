# Read-only PFM candidate discovery, using Vivado 2024.2 native Tcl.
set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_payload_project/project_3.xpr
open_bd_design $root/ofdm_payload_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
puts "VIVADO [version -short]"
puts "PART [get_property PART [current_project]]"
puts "BOARD [get_property BOARD_PART [current_project]]"
validate_bd_design
set ps [get_bd_cells zynq_ultra_ps_e_0]
foreach key {CONFIG.PSU__DDRC__DEVICE_CAPACITY CONFIG.PSU__DDRC__ROW_ADDR_COUNT CONFIG.PSU__USE__M_AXI_GP2 CONFIG.PSU__USE__S_AXI_GP2 CONFIG.PSU__USE__IRQ0} {
 puts "$key=[get_property $key $ps]"
}
foreach cell [get_bd_cells] {
 puts "CELL $cell VLNV=[get_property VLNV $cell]"
 foreach pin [get_bd_intf_pins -of_objects $cell] {
  puts "INTERFACE $pin MODE=[get_property MODE $pin] NET=[get_bd_intf_nets -quiet -of_objects $pin]"
 }
 foreach pin [get_bd_pins -of_objects $cell -filter {TYPE == clk || TYPE == rst || TYPE == intr}] {
  puts "SIGNAL $pin TYPE=[get_property TYPE $pin] DIR=[get_property DIR $pin] NET=[get_bd_nets -quiet -of_objects $pin]"
 }
}
puts "PFM_CANDIDATE_DISCOVERY_DONE"
close_project
exit
