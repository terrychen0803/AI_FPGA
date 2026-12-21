# Run after the coexist build has terminated successfully, before packaging.
set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_dpu_project/project_3.xpr
open_run impl_1
source $root/check_ack_structure.tcl
check_application_ack $root/coexist_ack_structure.txt
report_timing_summary -file $root/coexist_timing_summary.txt
report_bus_skew -file $root/coexist_bus_skew.txt
report_cdc -details -file $root/coexist_cdc.txt
report_drc -file $root/coexist_drc.txt
set bad [get_drc_violations -filter {SEVERITY == "Error" || SEVERITY == "Critical Warning"}]
if {[llength $bad]>0} {error "Unresolved DRC errors or critical warnings: $bad"}
set p [get_timing_paths -delay_type min_max -max_paths 1]
if {[llength $p]==0 || [get_property SLACK $p]<0} {error "Coexist timing does not pass"}
set f [open $root/coexist_bus_skew.txt r];set report [read $f];close $f
if {[string first "VIOLATED" $report]>=0} {error "Bus-skew check failed"}
set f [open $root/coexist_signoff.pass w]
puts $f "PASS: routed timing, bus skew, ACK synchronizer structure, no Error/Critical Warning DRC violations"
puts $f "Warnings and CDC findings remain in reports for review; this is not hardware runtime verification."
close $f
close_project
exit
