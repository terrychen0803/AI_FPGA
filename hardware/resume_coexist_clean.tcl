set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_dpu_project/project_3.xpr
set bd $root/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
open_bd_design $bd
set_property CONFIG.NUM_MI 6 [get_bd_cells axi_smc]
validate_bd_design
foreach c {dpu_reset_300 dpu_reset_600} {if {[get_property CONFIG.C_EXT_RESET_HIGH [get_bd_cells $c]]!=0} {error "Reset polarity mismatch"}}
if {[get_property CONFIG.C_NUM_INTR_INPUTS [get_bd_cells dpu_irq_controller]]!=32} {error "IRQ width mismatch"}
if {[get_property CONFIG.FREQ_HZ [get_bd_pins dpu_clocks/clk_in1]] != [get_property CONFIG.FREQ_HZ [get_bd_pins zynq_ultra_ps_e_0/pl_clk0]]} {error "Clock metadata mismatch"}
set v [open $root/coexist_validation.txt w];puts $v "PASS native2024.2 BD validation, clock-frequency metadata, active-low resets and32 IRQ inputs";close $v
save_bd_design
# Clear states left by the deliberately stopped prior project build. IP cache remains available.
foreach r [get_runs -filter {IS_SYNTHESIS == 1}] {
 set name [get_property NAME $r]
 set status [get_property STATUS $r]
 if {$name eq "synth_1" || [string match *axi_smc*synth* $name] || ![string match *Complete* $status]} {reset_run $r}
}
generate_target all [get_files $bd]
set wrappers [make_wrapper -files [get_files $bd] -top]
add_files -norecurse $wrappers
set_property top design_1_wrapper [get_filesets sources_1]
set_property AUTO_INCREMENTAL_CHECKPOINT 0 [get_runs synth_1]
set_property INCREMENTAL_CHECKPOINT {} [get_runs synth_1]
update_compile_order -fileset sources_1
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {error "Coexist implementation incomplete"}
open_run impl_1
source $root/check_ack_structure.tcl
check_application_ack $root/coexist_ack_structure.txt
report_timing_summary -file $root/coexist_timing_summary.txt
report_bus_skew -file $root/coexist_bus_skew.txt
report_cdc -details -file $root/coexist_cdc.txt
report_utilization -file $root/coexist_utilization.txt
set path [get_timing_paths -delay_type min_max -max_paths 1]
if {[get_property SLACK $path]<0} {error "Coexist timing failed; do not package"}
write_hw_platform -fixed -include_bit -force -file $root/lab7_dpu_coexist.xsa
close_project
exit
