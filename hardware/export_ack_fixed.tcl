set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_payload_project/project_3.xpr
open_run impl_1
source $root/check_ack_structure.tcl
check_application_ack $root/ack_structure_verified.txt
set first [get_cells -hier -filter {NAME =~ */test_memory_write_0/inst/ack_meta_reg}]
if {[llength $first] != 1 || ![get_property ASYNC_REG $first]} {error "Invalid ACK synchronizer"}
set_false_path -to [get_pins $first/D]
report_timing_summary -file $root/payload_timing_summary.txt
set worst [get_timing_paths -delay_type min_max -max_paths 1]
if {[get_property SLACK $worst] < 0} {error "Timing still failing"}
report_bus_skew -file $root/payload_bus_skew.txt
report_cdc -details -file $root/payload_cdc_audit.txt
write_checkpoint -force $root/payload_ack_fixed_routed.dcp
write_bitstream -force $root/ofdm_payload_project/project_3.runs/impl_1/design_1_wrapper.bit
write_hw_platform -fixed -include_bit -force -file $root/lab7_payload.xsa
close_project
exit
