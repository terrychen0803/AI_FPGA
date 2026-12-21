set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_dpu_project/project_3.xpr
open_bd_design $root/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
set f [open $root/coexist_support_inventory.txt w]
puts $f "STATUS: discovery only; cells not connected/configured/validated; not deployable"
foreach {name ip} {dpu_clocks clk_wiz dpu_reset_300 proc_sys_reset dpu_reset_600 proc_sys_reset dpu_memory_smc smartconnect dpu_control_cc axi_clock_converter dpu_irq_controller axi_intc dpu_irq_concat xlconcat dpu_irq_zero xlconstant} {
    set cell [get_bd_cells -quiet $name]
    if {[llength $cell]==0} {
        set defs [lsort -dictionary [get_ipdefs -all xilinx.com:ip:$ip:*]]
        if {[llength $defs]==0} {error "Required IP unavailable: $ip"}
        set cell [create_bd_cell -type ip -vlnv [lindex $defs end] $name]
    }
    puts $f "CELL $name VLNV=[get_property VLNV $cell]"
    foreach p [lsort [list_property $cell]] {
        if {[string match CONFIG.* $p]} {
            puts $f "$p=[get_property $p $cell]"
            if {![catch {list_property_value $p $cell} legal] && [llength $legal]>0} {puts $f "LEGAL $p=$legal"}
        }
    }
}
close $f
save_bd_design
close_project
exit
