open_project [file normalize [lindex $argv 0]]
reset_runs impl_1 -from_step write_bitstream
puts "BITSTREAM_STEP_RESET [get_property STATUS [get_runs impl_1]]"
close_project
exit
