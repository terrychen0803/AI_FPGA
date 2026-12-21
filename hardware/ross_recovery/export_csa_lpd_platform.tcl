# Reuse clean extensible BD with the exact previous routed-signoff channel estimator RTL.
set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
set project $root/ofdm_ross_platform_csa_lpd
set output $root/ross_recovery/ofdm_extensible_csa_lpd.xsa
if {[file exists $output]} {error "Refusing to replace $output"}
open_project $project/project_3.xpr
set bd [get_files -quiet */design_1.bd]
if {[llength $bd] != 1} {error "Expected one design_1 BD"}
open_bd_design $bd
# Reuse the reference-style LPD control path already clocked at PL_CLK0.
set ps [get_bd_cells /zynq_ultra_ps_e_0]
set lpd [get_bd_cells /kernel_intc_smc]
set ports [get_property PFM.AXI_PORT $ps]
if {![dict exists $ports M_AXI_HPM1_FPD]} {error "Missing original HPM1 PFM entry"}
dict unset ports M_AXI_HPM1_FPD
set_property PFM.AXI_PORT $ports $ps
if {[get_property CONFIG.NUM_MI $lpd] != 1} {error "Unexpected LPD interconnect layout"}
set_property PFM.AXI_PORT {M01_AXI {memport M_AXI_GP}} $lpd
puts "DPU_CONTROL_PFM $lpd [get_property PFM.AXI_PORT $lpd]"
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
