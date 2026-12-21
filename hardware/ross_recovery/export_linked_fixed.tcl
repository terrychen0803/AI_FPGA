lassign $argv project destination
if {[file exists $destination]} {error "Output already exists"}
open_project $project
open_run impl_1
reset_property SEVERITY [get_drc_checks HDPR-5]
report_drc -checks [get_drc_checks HDPR-5] -file [file join [file dirname $destination] linked_hdpr5.rpt]
write_hw_platform -fixed -include_bit -file $destination
close_project
exit
