set root /home/icclz1/FPGA_class/edge_ai_traffic/hardware
open_project $root/ofdm_payload_project/project_3.xpr
update_compile_order -fileset sources_1
open_bd_design $root/ofdm_payload_project/project_3.srcs/sources_1/bd/design_1/design_1.bd
update_ip_catalog -update_module_ref
update_module_reference [get_ips design_1_test_memory_write_0_3]
update_module_reference [get_ips design_1_tx_gen_0_2]
current_bd_instance /data_capture
create_bd_pin -dir O -from 1 -to 0 app_shift
current_bd_instance /OFDM_TRX
create_bd_pin -dir I -from 1 -to 0 app_shift
current_bd_instance /
connect_bd_net [get_bd_pins data_capture/test_memory_write_0/app_shift] [get_bd_pins data_capture/app_shift]
connect_bd_net [get_bd_pins data_capture/app_shift] [get_bd_pins OFDM_TRX/app_shift]
connect_bd_net [get_bd_pins OFDM_TRX/app_shift] [get_bd_pins OFDM_TRX/tx_gen_0/app_shift]
validate_bd_design
save_bd_design
close_project
exit
