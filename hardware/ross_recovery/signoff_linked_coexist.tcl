# Run only on the completed linked Vivado project in Vitis' saved temporary tree.
if {[llength $argv] != 3} {error "Usage: signoff_linked_coexist.tcl <project.xpr> <bitstream.bit> <new-report-directory>"}
lassign $argv project bitstream report_dir
if {![file isfile $project] || ![file isfile $bitstream]} {error "Project or bitstream missing"}
if {[file exists $report_dir]} {error "Use a new signoff directory"}
file mkdir $report_dir
open_project $project
set impl [get_runs impl_1]
set run_dir [file normalize [get_property DIRECTORY $impl]]
set bitstream [file normalize $bitstream]
if {[file dirname $bitstream] ne $run_dir} {error "Bitstream must be from this project's impl_1 run"}
set status [get_property STATUS $impl]
if {![string match {*write_bitstream*Complete*} $status]} {error "Implementation bitstream step not complete: $status"}
open_run impl_1
source [file join [file dirname [info script]] .. check_ack_structure.tcl]
check_application_ack $report_dir/ack_structure.txt
report_timing_summary -file $report_dir/timing_summary.txt
report_bus_skew -file $report_dir/bus_skew.txt
report_cdc -details -file $report_dir/cdc.txt
reset_property SEVERITY [get_drc_checks HDPR-5]
report_drc -file $report_dir/drc.txt
set bad [get_drc_violations -filter {SEVERITY == "Error" || SEVERITY == "Critical Warning"}]
if {[llength $bad]>0} {error "Unresolved DRC errors/critical warnings: $bad"}
foreach delay {max min} {
 set paths [get_timing_paths -delay_type $delay -max_paths 1]
 if {[llength $paths]!=1 || [get_property SLACK $paths]<0} {error "Timing $delay failed"}
 puts "TIMING_$delay [get_property SLACK $paths]"
}
set f [open $report_dir/timing_summary.txt r];set timing [read $f];close $f
if {[string first {All user specified timing constraints are met.} $timing] < 0} {error "Timing report does not confirm all constraints met"}
set f [open $report_dir/bus_skew.txt r];set skew [read $f];close $f
if {[string first "VIOLATED" $skew]>=0} {error "Bus-skew check failed"}
set hash [lindex [exec sha256sum $bitstream] 0]
set f [open $report_dir/signoff.pass w]
puts $f "PASS: routed setup/hold, bus skew, ACK structure, DRC without Error/Critical Warning"
puts $f "BIT_SHA256=$hash"
puts $f "PROJECT=[file normalize $project]"
puts $f "BITSTREAM=$bitstream"
puts $f "CDC report requires review; hardware runtime not yet verified."
close $f
close_project
exit
