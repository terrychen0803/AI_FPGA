set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_payload_project/project_3.xpr
update_compile_order -fileset sources_1
open_bd_design $root/ofdm_payload_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
update_ip_catalog -update_module_ref
update_module_reference [get_ips design_1_test_memory_write_0_3]
update_module_reference [get_ips design_1_tx_gen_0_2]
update_module_reference [get_ips design_1_channelEst_0_0]
validate_bd_design
save_bd_design
foreach r [get_runs -filter {NAME =~ *tx_gen*synth* || NAME =~ *test_memory_write*synth* || NAME =~ *channelEst*synth*}] {reset_run $r}
reset_run synth_1
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {error "Implementation incomplete"}
open_run impl_1
source $root/check_ack_structure.tcl
check_application_ack $root/ack_structure_verified.txt
report_timing_summary -file $root/payload_timing_summary.txt
report_bus_skew -file $root/payload_bus_skew.txt
report_utilization -file $root/payload_utilization.txt
report_cdc -details -file $root/payload_cdc_audit.txt
write_hw_platform -fixed -include_bit -force -file $root/lab7_payload.xsa
close_project
exit
