set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_checkpoint $root/ofdm_payload_project/project_3.runs/impl_1/design_1_wrapper_routed.dcp
set first [get_cells -hier -filter {NAME =~ */test_memory_write_0/inst/ack_meta_reg}]
set second [get_cells -hier -filter {NAME =~ */test_memory_write_0/inst/ack_sync_reg}]
if {[llength $first] != 1 || [llength $second] != 1} {error "ACK synchronizer not uniquely found"}
set fp [open $root/ack_cdc_audit.txt w]
foreach c [list $first $second] {puts $fp "$c ASYNC_REG=[get_property ASYNC_REG $c]"; if {![get_property ASYNC_REG $c]} {error "Missing ASYNC_REG"}}
puts $fp "First-stage D fanin: [all_fanin -flat -startpoints_only -to [get_pins $first/D]]"
puts $fp "First-stage Q fanout: [all_fanout -flat -endpoints_only -from [get_pins $first/Q]]"
close $fp
report_timing -to [get_pins $first/D] -max_paths 3 -file $root/ack_cdc_before.txt
set_false_path -to [get_pins $first/D]
report_timing -from [get_pins $first/Q] -to [get_pins $second/D] -file $root/ack_sync_stage_timing.txt
report_timing_summary -file $root/payload_timing_ack_audit.txt
report_cdc -details -file $root/payload_cdc_audit.txt
exit
