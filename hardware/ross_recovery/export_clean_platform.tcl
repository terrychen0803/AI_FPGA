# Clean platform copy: preserve the validated design_1 and remove legacy run state.
set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
set project $root/ofdm_ross_platform_clean
set output $root/ross_recovery/ofdm_extensible_clean.xsa
if {[file exists $output]} {error "Refusing to replace $output"}
open_project $project/project_3.xpr
set bd [get_files -quiet */design_1.bd]
if {[llength $bd] != 1} {error "Expected a unique design_1 BD"}
# Disable stale incremental checkpoint and remove OOC runs tied to missing filesets.
foreach run [get_runs -quiet] {
 if {[get_property NAME $run] ni {synth_1 impl_1} && [get_property IS_IMPLEMENTATION $run]} {delete_runs $run}
}
foreach run [get_runs -quiet] {
 if {[get_property NAME $run] ni {synth_1 impl_1}} {delete_runs $run}
}
puts "RUNS_AFTER_CLEANUP [get_runs]"
foreach fs [get_filesets -quiet] {
 puts "FILESET $fs TYPE=[get_property FILESET_TYPE $fs]"
 if {[get_property FILESET_TYPE $fs] eq "BlockSrcs"} {delete_fileset $fs}
}
set stale [get_files -quiet {*design_2.bd *design_2_wrapper.v *design_2_wrapper_behav.wcfg}]
if {[llength $stale]} {remove_files $stale}
foreach run [get_runs synth_1] {
 reset_property AUTO_INCREMENTAL_CHECKPOINT $run
 reset_property INCREMENTAL_CHECKPOINT $run
}
set old_dcp [get_files -quiet -of_objects [get_filesets utils_1] *.dcp]
if {[llength $old_dcp]} {remove_files $old_dcp}
set_property top design_1_wrapper [get_filesets sources_1]
set_property top design_1_wrapper [get_filesets sim_1]
set_property top_auto_set false [get_filesets sim_1]
open_bd_design $bd
set_property synth_checkpoint_mode None $bd
validate_bd_design
save_bd_design
# The cloned project's design and wrapper are current; refresh generated files in this copy.
generate_target all $bd
update_compile_order -fileset sources_1
puts "FINAL_RUNS [get_runs]"
puts "FINAL_BDS [get_files -quiet *.bd]"
puts "FINAL_TOP [get_property top [get_filesets sources_1]]"
write_hw_platform -hw -file $output
puts "CLEAN_PFM_EXPORT_DONE $output"
close_project
exit
