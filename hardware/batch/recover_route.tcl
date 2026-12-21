set checkpoint [file normalize [lindex $argv 0]]
set output [file normalize [lindex $argv 1]]
open_checkpoint $checkpoint
set setup [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set hold [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
puts "BEFORE setup=$setup hold=$hold"
route_design -directive Explore -tns_cleanup
phys_opt_design -directive Explore
report_timing_summary -file $output/after.rpt
set setup [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set hold [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
puts "RECOVERY_TIMING setup=$setup hold=$hold"
write_checkpoint -force $output/recovered.dcp
if {$setup < 0 || $hold < 0} {error "Timing remains negative"}
report_route_status -file $output/route_status.rpt
report_bus_skew -file $output/bus_skew.rpt
report_drc -file $output/drc.rpt
exit
