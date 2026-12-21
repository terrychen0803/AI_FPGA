set checkpoint [file normalize [lindex $argv 0]]
set output [file normalize [lindex $argv 1]]
open_checkpoint $checkpoint
report_timing_summary -file $output/before.rpt
phys_opt_design -directive AggressiveExplore
report_timing_summary -file $output/after.rpt
set setup [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set hold [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
puts "RECOVERY_TIMING setup=$setup hold=$hold"
if {$setup < 0 || $hold < 0} {error "Timing remains negative"}
report_route_status -file $output/route_status.rpt
report_bus_skew -file $output/bus_skew.rpt
report_drc -file $output/drc.rpt
write_checkpoint -force $output/recovered.dcp
exit
