set root [file normalize [file join [file dirname [info script]] ..]]
open_project $root/ofdm_ross_platform_csa_lpd_irqfix/project_3.xpr
set bd [get_files -quiet */design_1.bd]
open_bd_design $bd
set ps [get_bd_cells zynq_ultra_ps_e_0]
set intc [get_bd_cells kernel_intc]
foreach name {kernel_reset_250 kernel_reset_500} {
  set_property CONFIG.C_AUX_RESET_HIGH 1 [get_bd_cells $name]
}
# Preserve the base fabric IRQ0 path; expose separate PS IRQ1 for the DPU.
set_property PFM.IRQ {} $intc
if {[llength [get_bd_nets -quiet -of_objects [get_bd_pins $ps/pl_ps_irq1]]]} {error "PS IRQ1 already connected"}
set_property PFM.IRQ {pl_ps_irq1 {id 1 range 1}} $ps
puts "DPU_DIRECT_IRQ [get_property PFM.IRQ $ps]"
validate_bd_design
save_bd_design
generate_target all $bd
update_compile_order -fileset sources_1
write_hw_platform -hw -file $root/ross_recovery/ofdm_extensible_csa_lpd_irqfix.xsa
close_project
exit
