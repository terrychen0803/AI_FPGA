# Native Vivado 2024.2 path; installed ROSS IPI MCP requires 2026.1 and is not used.
set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_payload_project/project_3.xpr
foreach leaf {lab7_control_narrow.v tx_gen_tunable.v} {
 set old [get_files -quiet */$leaf]
 if {[llength $old]} {remove_files $old}
 add_files -norecurse $root/$leaf
}
update_compile_order -fileset sources_1
open_bd_design $root/ofdm_payload_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
update_ip_catalog -update_module_ref
update_module_reference [get_ips design_1_test_memory_write_0_3]
update_module_reference [get_ips design_1_tx_gen_0_2]
# Name discovery/readback before connection; fail if required cells/ports differ.
set ctrl data_capture/test_memory_write_0
set tx OFDM_TRX/tx_gen_0
foreach spec {{app_payload 127} {app_enable 0} {app_toggle 0}} {
 lassign $spec name high
 if {$high>0} {
  current_bd_instance /data_capture
  create_bd_pin -dir O -from $high -to 0 $name
  current_bd_instance /
  current_bd_instance /OFDM_TRX
  create_bd_pin -dir I -from $high -to 0 $name
  current_bd_instance /
 } else {
  current_bd_instance /data_capture
  create_bd_pin -dir O $name
  current_bd_instance /
  current_bd_instance /OFDM_TRX
  create_bd_pin -dir I $name
  current_bd_instance /
 }
 connect_bd_net [get_bd_pins $ctrl/$name] [get_bd_pins data_capture/$name]
 connect_bd_net [get_bd_pins data_capture/$name] [get_bd_pins OFDM_TRX/$name]
 connect_bd_net [get_bd_pins OFDM_TRX/$name] [get_bd_pins $tx/$name]
}
current_bd_instance /data_capture
create_bd_pin -dir I app_ack
current_bd_instance /
current_bd_instance /OFDM_TRX
create_bd_pin -dir O app_ack
current_bd_instance /
connect_bd_net [get_bd_pins $tx/app_ack] [get_bd_pins OFDM_TRX/app_ack]
connect_bd_net [get_bd_pins OFDM_TRX/app_ack] [get_bd_pins data_capture/app_ack]
connect_bd_net [get_bd_pins data_capture/app_ack] [get_bd_pins $ctrl/app_ack]
validate_bd_design
save_bd_design
update_compile_order -fileset sources_1
set f [open $root/payload_project_readback.txt w]
puts $f "PART [get_property PART [current_project]]"
puts $f "BOARD [get_property BOARD_PART [current_project]]"
puts $f "CTRL [get_property VLNV [get_bd_cells $ctrl]]"
puts $f "TX [get_property VLNV [get_bd_cells $tx]]"
foreach p {app_payload app_enable app_toggle app_ack} {
 puts $f "$p [get_bd_nets -of_objects [get_bd_pins $ctrl/$p]] [get_bd_nets -of_objects [get_bd_pins $tx/$p]]"
}
close $f
close_project
exit
