set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
set repo $root/dpu_kernel_pack/packaged_kernel_DPUCZDX8G_hw_xczu48dr-ffvg1517-2-e
open_project $root/ofdm_dpu_project/project_3.xpr
set_property ip_repo_paths [list $repo] [current_project]
update_ip_catalog
set defs [get_ipdefs -all xilinx.com:RTLKernel:DPUCZDX8G:1.0]
if {[llength $defs]!=1} {error "Packaged DPU kernel must resolve uniquely"}
open_bd_design $root/ofdm_dpu_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
if {[llength [get_bd_cells -quiet DPUCZDX8G_1]]!=0} {error "DPU cell already exists"}
set dpu [create_bd_cell -type ip -vlnv xilinx.com:RTLKernel:DPUCZDX8G:1.0 DPUCZDX8G_1]
set f [open $root/coexist_native_inventory.txt w]
puts $f "STATUS: DPU instantiated, not connected/configured/validated; not deployable"
puts $f "PART: [get_property PART [current_project]]"
foreach obj [list $dpu [get_bd_cells zynq_ultra_ps_e_0]] {
    puts $f "CELL $obj"
    foreach p [lsort [list_property $obj]] {
        if {[string match CONFIG.* $p]} {puts $f "$p = [get_property $p $obj]"}
    }
    foreach pin [get_bd_intf_pins -of_objects $obj] {puts $f "INTERFACE $pin MODE=[get_property MODE $pin] VLNV=[get_property VLNV $pin]"}
    foreach pin [get_bd_pins -of_objects $obj] {puts $f "PIN $pin TYPE=[get_property TYPE $pin]"}
}
close $f
save_bd_design
close_project
exit
