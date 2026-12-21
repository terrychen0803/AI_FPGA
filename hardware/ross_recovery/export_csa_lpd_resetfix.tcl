set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_ross_platform_csa_lpd_resetfix/project_3.xpr
set bd [get_files -quiet */design_1.bd]
open_bd_design $bd
foreach name {kernel_reset_250 kernel_reset_500} {
  set cell [get_bd_cells $name]
  set_property CONFIG.C_AUX_RESET_HIGH 1 $cell
  if {[get_property CONFIG.C_AUX_RESET_HIGH $cell] != 1} {error "AUX reset polarity failed"}
  puts "RESET_CONTRACT $name AUX_ACTIVE_HIGH=1 EXT_ACTIVE_HIGH=[get_property CONFIG.C_EXT_RESET_HIGH $cell]"
}
validate_bd_design
save_bd_design
generate_target all $bd
update_compile_order -fileset sources_1
write_hw_platform -hw -file $root/ross_recovery/ofdm_extensible_csa_lpd_resetfix.xsa
close_project
exit
