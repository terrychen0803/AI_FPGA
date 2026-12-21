# Reuse clean extensible BD with the exact previous routed-signoff channel estimator RTL.
set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
set project $root/ofdm_ross_platform_csa
set output $root/ross_recovery/ofdm_extensible_csa.xsa
if {[file exists $output]} {error "Refusing to replace $output"}
open_project $project/project_3.xpr
set bd [get_files -quiet */design_1.bd]
if {[llength $bd] != 1} {error "Expected one design_1 BD"}
open_bd_design $bd
update_ip_catalog -update_module_ref
set ip [get_ips -quiet design_1_channelEst_0_0]
if {[llength $ip] != 1} {error "Expected one channelEst module reference"}
update_module_reference $ip
validate_bd_design
save_bd_design
set_property synth_checkpoint_mode None $bd
generate_target all $bd
update_compile_order -fileset sources_1
if {[llength [get_runs]] != 2} {error "Unexpected stale runs: [get_runs]"}
write_hw_platform -hw -file $output
puts "CSA_PFM_EXPORT_DONE $output"
close_project
exit
