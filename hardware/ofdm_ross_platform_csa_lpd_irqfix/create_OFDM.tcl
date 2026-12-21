
################################################################
# This is a generated script based on design: design_2
#
# Though there are limitations about the generated script,
# the main purpose of this utility is to make learning
# IP Integrator Tcl commands easier.
################################################################

namespace eval _tcl {
proc get_script_folder {} {
   set script_path [file normalize [info script]]
   set script_folder [file dirname $script_path]
   return $script_folder
}
}
variable script_folder
set script_folder [_tcl::get_script_folder]

################################################################
# Check if script is running in correct Vivado version.
################################################################
set scripts_vivado_version 2024.2
set current_vivado_version [version -short]

if { [string first $scripts_vivado_version $current_vivado_version] == -1 } {
   puts ""
   if { [string compare $scripts_vivado_version $current_vivado_version] > 0 } {
      catch {common::send_gid_msg -ssname BD::TCL -id 2042 -severity "ERROR" " This script was generated using Vivado <$scripts_vivado_version> and is being run in <$current_vivado_version> of Vivado. Sourcing the script failed since it was created with a future version of Vivado."}

   } else {
     catch {common::send_gid_msg -ssname BD::TCL -id 2041 -severity "ERROR" "This script was generated using Vivado <$scripts_vivado_version> and is being run in <$current_vivado_version> of Vivado. Please run the script in Vivado <$scripts_vivado_version> then open the design in Vivado <$current_vivado_version>. Upgrade the design by running \"Tools => Report => Report IP Status...\", then run write_bd_tcl to create an updated script."}

   }

   return 1
}

################################################################
# START
################################################################

# To test this script, run the following commands from Vivado Tcl console:
# source design_2_script.tcl


# The design that will be created by this Tcl script contains the following 
# module references:
# tb_top, fft_time_sync, tx_gen, tx_ifft_slice, rx_fft_slice, channelEst, EQ, prbs7_generator, prbs7_generator, prbs7_generator, prbs7_generator

# Please add the sources of those modules before sourcing this Tcl script.

# If there is no project opened, this script will create a
# project, but make sure you do not have an existing project
# <./myproj/project_1.xpr> in the current working folder.

set list_projs [get_projects -quiet]
if { $list_projs eq "" } {
   create_project project_1 myproj -part xczu48dr-ffvg1517-2-e
   set_property BOARD_PART realdigital.org:rfsoc4x2:part0:1.0 [current_project]
}


# CHANGE DESIGN NAME HERE
variable design_name
set design_name design_2

# If you do not already have an existing IP Integrator design open,
# you can create a design using the following command:
#    create_bd_design $design_name

# Creating design if needed
set errMsg ""
set nRet 0

set cur_design [current_bd_design -quiet]
set list_cells [get_bd_cells -quiet]

if { ${design_name} eq "" } {
   # USE CASES:
   #    1) Design_name not set

   set errMsg "Please set the variable <design_name> to a non-empty value."
   set nRet 1

} elseif { ${cur_design} ne "" && ${list_cells} eq "" } {
   # USE CASES:
   #    2): Current design opened AND is empty AND names same.
   #    3): Current design opened AND is empty AND names diff; design_name NOT in project.
   #    4): Current design opened AND is empty AND names diff; design_name exists in project.

   if { $cur_design ne $design_name } {
      common::send_gid_msg -ssname BD::TCL -id 2001 -severity "INFO" "Changing value of <design_name> from <$design_name> to <$cur_design> since current design is empty."
      set design_name [get_property NAME $cur_design]
   }
   common::send_gid_msg -ssname BD::TCL -id 2002 -severity "INFO" "Constructing design in IPI design <$cur_design>..."

} elseif { ${cur_design} ne "" && $list_cells ne "" && $cur_design eq $design_name } {
   # USE CASES:
   #    5) Current design opened AND has components AND same names.

   set errMsg "Design <$design_name> already exists in your project, please set the variable <design_name> to another value."
   set nRet 1
} elseif { [get_files -quiet ${design_name}.bd] ne "" } {
   # USE CASES: 
   #    6) Current opened design, has components, but diff names, design_name exists in project.
   #    7) No opened design, design_name exists in project.

   set errMsg "Design <$design_name> already exists in your project, please set the variable <design_name> to another value."
   set nRet 2

} else {
   # USE CASES:
   #    8) No opened design, design_name not in project.
   #    9) Current opened design, has components, but diff names, design_name not in project.

   common::send_gid_msg -ssname BD::TCL -id 2003 -severity "INFO" "Currently there is no design <$design_name> in project, so creating one..."

   create_bd_design $design_name

   common::send_gid_msg -ssname BD::TCL -id 2004 -severity "INFO" "Making design <$design_name> as current_bd_design."
   current_bd_design $design_name

}

common::send_gid_msg -ssname BD::TCL -id 2005 -severity "INFO" "Currently the variable <design_name> is equal to \"$design_name\"."

if { $nRet != 0 } {
   catch {common::send_gid_msg -ssname BD::TCL -id 2006 -severity "ERROR" $errMsg}
   return $nRet
}

set bCheckIPsPassed 1
##################################################################
# CHECK IPs
##################################################################
set bCheckIPs 1
if { $bCheckIPs == 1 } {
   set list_check_ips "\ 
xilinx.com:ip:xfft:9.1\
xilinx.com:ip:cmpy:6.0\
xilinx.com:ip:div_gen:5.1\
"

   set list_ips_missing ""
   common::send_gid_msg -ssname BD::TCL -id 2011 -severity "INFO" "Checking if the following IPs exist in the project's IP catalog: $list_check_ips ."

   foreach ip_vlnv $list_check_ips {
      set ip_obj [get_ipdefs -all $ip_vlnv]
      if { $ip_obj eq "" } {
         lappend list_ips_missing $ip_vlnv
      }
   }

   if { $list_ips_missing ne "" } {
      catch {common::send_gid_msg -ssname BD::TCL -id 2012 -severity "ERROR" "The following IPs are not found in the IP Catalog:\n  $list_ips_missing\n\nResolution: Please add the repository containing the IP(s) to the project." }
      set bCheckIPsPassed 0
   }

}

##################################################################
# CHECK Modules
##################################################################
set bCheckModules 1
if { $bCheckModules == 1 } {
   set list_check_mods "\ 
tb_top\
fft_time_sync\
tx_gen\
tx_ifft_slice\
rx_fft_slice\
channelEst\
EQ\
prbs7_generator\
prbs7_generator\
prbs7_generator\
prbs7_generator\
"

   set list_mods_missing ""
   common::send_gid_msg -ssname BD::TCL -id 2020 -severity "INFO" "Checking if the following modules exist in the project's sources: $list_check_mods ."

   foreach mod_vlnv $list_check_mods {
      if { [can_resolve_reference $mod_vlnv] == 0 } {
         lappend list_mods_missing $mod_vlnv
      }
   }

   if { $list_mods_missing ne "" } {
      catch {common::send_gid_msg -ssname BD::TCL -id 2021 -severity "ERROR" "The following module(s) are not found in the project: $list_mods_missing" }
      common::send_gid_msg -ssname BD::TCL -id 2022 -severity "INFO" "Please add source files for the missing module(s) above."
      set bCheckIPsPassed 0
   }
}

if { $bCheckIPsPassed != 1 } {
  common::send_gid_msg -ssname BD::TCL -id 2023 -severity "WARNING" "Will not continue with creation of design due to the error(s) above."
  return 3
}

##################################################################
# DESIGN PROCs
##################################################################



# Procedure to create entire design; Provide argument to make
# procedure reusable. If parentCell is "", will use root.
proc create_root_design { parentCell } {

  variable script_folder
  variable design_name

  if { $parentCell eq "" } {
     set parentCell [get_bd_cells /]
  }

  # Get object for parentCell
  set parentObj [get_bd_cells $parentCell]
  if { $parentObj == "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2090 -severity "ERROR" "Unable to find parent cell <$parentCell>!"}
     return
  }

  # Make sure parentObj is hier blk
  set parentType [get_property TYPE $parentObj]
  if { $parentType ne "hier" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2091 -severity "ERROR" "Parent <$parentObj> has TYPE = <$parentType>. Expected to be <hier>."}
     return
  }

  # Save current instance; Restore later
  set oldCurInst [current_bd_instance .]

  # Set parent object as current
  current_bd_instance $parentObj


  # Create interface ports

  # Create ports

  # Create instance: ifft_1, and set properties
  set ifft_1 [ create_bd_cell -type ip -vlnv xilinx.com:ip:xfft:9.1 ifft_1 ]
  set_property -dict [list \
    CONFIG.cyclic_prefix_insertion {true} \
    CONFIG.implementation_options {pipelined_streaming_io} \
    CONFIG.number_of_stages_using_block_ram_for_data_and_phase_factors {0} \
    CONFIG.output_ordering {natural_order} \
    CONFIG.scaling_options {scaled} \
    CONFIG.target_clock_frequency {400} \
    CONFIG.transform_length {64} \
    CONFIG.xk_index {true} \
  ] $ifft_1


  # Create instance: tb_top_0, and set properties
  set block_name tb_top
  set block_cell_name tb_top_0
  if { [catch {set tb_top_0 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $tb_top_0 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
  
  # Create instance: fft_1, and set properties
  set fft_1 [ create_bd_cell -type ip -vlnv xilinx.com:ip:xfft:9.1 fft_1 ]
  set_property -dict [list \
    CONFIG.cyclic_prefix_insertion {true} \
    CONFIG.implementation_options {pipelined_streaming_io} \
    CONFIG.number_of_stages_using_block_ram_for_data_and_phase_factors {0} \
    CONFIG.output_ordering {natural_order} \
    CONFIG.scaling_options {scaled} \
    CONFIG.target_clock_frequency {400} \
    CONFIG.transform_length {64} \
    CONFIG.xk_index {true} \
  ] $fft_1


  # Create instance: fft_time_sync_0, and set properties
  set block_name fft_time_sync
  set block_cell_name fft_time_sync_0
  if { [catch {set fft_time_sync_0 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $fft_time_sync_0 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
  
  # Create instance: tx_gen_0, and set properties
  set block_name tx_gen
  set block_cell_name tx_gen_0
  if { [catch {set tx_gen_0 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $tx_gen_0 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
  
  # Create instance: tx_ifft_slice_0, and set properties
  set block_name tx_ifft_slice
  set block_cell_name tx_ifft_slice_0
  if { [catch {set tx_ifft_slice_0 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $tx_ifft_slice_0 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
  
  # Create instance: rx_fft_slice_0, and set properties
  set block_name rx_fft_slice
  set block_cell_name rx_fft_slice_0
  if { [catch {set rx_fft_slice_0 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $rx_fft_slice_0 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
  
  # Create instance: channelEst_0, and set properties
  set block_name channelEst
  set block_cell_name channelEst_0
  if { [catch {set channelEst_0 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $channelEst_0 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
  
  # Create instance: EQ_0, and set properties
  set block_name EQ
  set block_cell_name EQ_0
  if { [catch {set EQ_0 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $EQ_0 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
  
  # Create instance: cmpy_0, and set properties
  set cmpy_0 [ create_bd_cell -type ip -vlnv xilinx.com:ip:cmpy:6.0 cmpy_0 ]

  # Create instance: cmpy_1, and set properties
  set cmpy_1 [ create_bd_cell -type ip -vlnv xilinx.com:ip:cmpy:6.0 cmpy_1 ]

  # Create instance: div_gen_0, and set properties
  set div_gen_0 [ create_bd_cell -type ip -vlnv xilinx.com:ip:div_gen:5.1 div_gen_0 ]
  set_property -dict [list \
    CONFIG.dividend_and_quotient_width {32} \
    CONFIG.divisor_width {32} \
    CONFIG.fractional_width {32} \
    CONFIG.latency {68} \
    CONFIG.remainder_type {Fractional} \
  ] $div_gen_0


  # Create instance: div_gen_1, and set properties
  set div_gen_1 [ create_bd_cell -type ip -vlnv xilinx.com:ip:div_gen:5.1 div_gen_1 ]
  set_property -dict [list \
    CONFIG.dividend_and_quotient_width {32} \
    CONFIG.divisor_width {32} \
    CONFIG.fractional_width {32} \
    CONFIG.latency {68} \
    CONFIG.remainder_type {Fractional} \
  ] $div_gen_1


  # Create instance: prbs7_generator_0, and set properties
  set block_name prbs7_generator
  set block_cell_name prbs7_generator_0
  if { [catch {set prbs7_generator_0 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $prbs7_generator_0 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
  
  # Create instance: prbs7_generator_1, and set properties
  set block_name prbs7_generator
  set block_cell_name prbs7_generator_1
  if { [catch {set prbs7_generator_1 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $prbs7_generator_1 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
    set_property CONFIG.SEED {"1110011"} $prbs7_generator_1


  # Create instance: prbs7_generator_2, and set properties
  set block_name prbs7_generator
  set block_cell_name prbs7_generator_2
  if { [catch {set prbs7_generator_2 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $prbs7_generator_2 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
    set_property CONFIG.SEED {"0011111"} $prbs7_generator_2


  # Create instance: prbs7_generator_3, and set properties
  set block_name prbs7_generator
  set block_cell_name prbs7_generator_3
  if { [catch {set prbs7_generator_3 [create_bd_cell -type module -reference $block_name $block_cell_name] } errmsg] } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2095 -severity "ERROR" "Unable to add referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   } elseif { $prbs7_generator_3 eq "" } {
     catch {common::send_gid_msg -ssname BD::TCL -id 2096 -severity "ERROR" "Unable to referenced block <$block_name>. Please add the files for ${block_name}'s definition into the project."}
     return 1
   }
    set_property CONFIG.SEED {"1111100"} $prbs7_generator_3


  # Create port connections
  connect_bd_net -net EQ_0_div_din0_A  [get_bd_pins EQ_0/div_din0_divisor] \
  [get_bd_pins div_gen_0/s_axis_divisor_tdata]
  connect_bd_net -net EQ_0_div_din0_B  [get_bd_pins EQ_0/div_din0_dividend] \
  [get_bd_pins div_gen_0/s_axis_dividend_tdata]
  connect_bd_net -net EQ_0_div_din1_A  [get_bd_pins EQ_0/div_din1_divisor] \
  [get_bd_pins div_gen_1/s_axis_divisor_tdata]
  connect_bd_net -net EQ_0_div_din1_B  [get_bd_pins EQ_0/div_din1_dividend] \
  [get_bd_pins div_gen_1/s_axis_dividend_tdata]
  connect_bd_net -net EQ_0_div_din_valid  [get_bd_pins EQ_0/div_din_valid] \
  [get_bd_pins div_gen_0/s_axis_divisor_tvalid] \
  [get_bd_pins div_gen_0/s_axis_dividend_tvalid] \
  [get_bd_pins div_gen_1/s_axis_dividend_tvalid] \
  [get_bd_pins div_gen_1/s_axis_divisor_tvalid]
  connect_bd_net -net EQ_0_mul_din0_A  [get_bd_pins EQ_0/mul_din0_A] \
  [get_bd_pins cmpy_0/s_axis_a_tdata]
  connect_bd_net -net EQ_0_mul_din0_B  [get_bd_pins EQ_0/mul_din0_B] \
  [get_bd_pins cmpy_0/s_axis_b_tdata]
  connect_bd_net -net EQ_0_mul_din1_A  [get_bd_pins EQ_0/mul_din1_A] \
  [get_bd_pins cmpy_1/s_axis_a_tdata]
  connect_bd_net -net EQ_0_mul_din1_B  [get_bd_pins EQ_0/mul_din1_B] \
  [get_bd_pins cmpy_1/s_axis_b_tdata]
  connect_bd_net -net EQ_0_mul_din_valid  [get_bd_pins EQ_0/mul_din_valid] \
  [get_bd_pins cmpy_0/s_axis_a_tvalid] \
  [get_bd_pins cmpy_0/s_axis_b_tvalid] \
  [get_bd_pins cmpy_1/s_axis_a_tvalid] \
  [get_bd_pins cmpy_1/s_axis_b_tvalid]
  connect_bd_net -net channelEst_0_dout_I  [get_bd_pins channelEst_0/dout_I] \
  [get_bd_pins EQ_0/din_I]
  connect_bd_net -net channelEst_0_dout_I_ch  [get_bd_pins channelEst_0/dout_I_ch] \
  [get_bd_pins EQ_0/din_I_ch]
  connect_bd_net -net channelEst_0_dout_Q  [get_bd_pins channelEst_0/dout_Q] \
  [get_bd_pins EQ_0/din_Q]
  connect_bd_net -net channelEst_0_dout_Q_ch  [get_bd_pins channelEst_0/dout_Q_ch] \
  [get_bd_pins EQ_0/din_Q_ch]
  connect_bd_net -net channelEst_0_dout_cnt  [get_bd_pins channelEst_0/dout_cnt] \
  [get_bd_pins EQ_0/din_cnt]
  connect_bd_net -net channelEst_0_dout_valid  [get_bd_pins channelEst_0/dout_valid] \
  [get_bd_pins EQ_0/din_valid]
  connect_bd_net -net cmpy_0_m_axis_dout_tdata  [get_bd_pins cmpy_0/m_axis_dout_tdata] \
  [get_bd_pins EQ_0/mul_dout0]
  connect_bd_net -net cmpy_0_m_axis_dout_tvalid  [get_bd_pins cmpy_0/m_axis_dout_tvalid] \
  [get_bd_pins EQ_0/mul_dout_valid]
  connect_bd_net -net cmpy_1_m_axis_dout_tdata  [get_bd_pins cmpy_1/m_axis_dout_tdata] \
  [get_bd_pins EQ_0/mul_dout1]
  connect_bd_net -net div_gen_0_m_axis_dout_tdata  [get_bd_pins div_gen_0/m_axis_dout_tdata] \
  [get_bd_pins EQ_0/div_dout0]
  connect_bd_net -net div_gen_0_m_axis_dout_tvalid  [get_bd_pins div_gen_0/m_axis_dout_tvalid] \
  [get_bd_pins EQ_0/div_dout_valid]
  connect_bd_net -net div_gen_1_m_axis_dout_tdata  [get_bd_pins div_gen_1/m_axis_dout_tdata] \
  [get_bd_pins EQ_0/div_dout1]
  connect_bd_net -net fft_1_m_axis_data_tdata  [get_bd_pins fft_1/m_axis_data_tdata] \
  [get_bd_pins rx_fft_slice_0/fft_dout]
  connect_bd_net -net fft_1_m_axis_data_tlast  [get_bd_pins fft_1/m_axis_data_tlast] \
  [get_bd_pins fft_time_sync_0/fft_dout_last]
  connect_bd_net -net fft_1_m_axis_data_tvalid  [get_bd_pins fft_1/m_axis_data_tvalid] \
  [get_bd_pins rx_fft_slice_0/fft_dout_valid] \
  [get_bd_pins channelEst_0/din_valid]
  connect_bd_net -net fft_1_s_axis_data_tready  [get_bd_pins fft_1/s_axis_data_tready] \
  [get_bd_pins ifft_1/m_axis_data_tready] \
  [get_bd_pins tx_ifft_slice_0/ifft_dout_ready] \
  [get_bd_pins fft_time_sync_0/fft_din_ready]
  connect_bd_net -net fft_time_sync_0_fft_din  [get_bd_pins fft_time_sync_0/fft_din] \
  [get_bd_pins fft_1/s_axis_data_tdata]
  connect_bd_net -net fft_time_sync_0_fft_din_last  [get_bd_pins fft_time_sync_0/fft_din_last] \
  [get_bd_pins fft_1/s_axis_data_tlast]
  connect_bd_net -net fft_time_sync_0_fft_din_valid  [get_bd_pins fft_time_sync_0/fft_din_valid] \
  [get_bd_pins fft_1/s_axis_data_tvalid]
  connect_bd_net -net fft_time_sync_0_symbol_index_FD  [get_bd_pins fft_time_sync_0/symbol_index_FD] \
  [get_bd_pins channelEst_0/symbol_index]
  connect_bd_net -net ifft_1_m_axis_data_tdata  [get_bd_pins ifft_1/m_axis_data_tdata] \
  [get_bd_pins tx_ifft_slice_0/ifft_dout]
  connect_bd_net -net ifft_1_m_axis_data_tlast  [get_bd_pins ifft_1/m_axis_data_tlast] \
  [get_bd_pins tx_ifft_slice_0/ifft_dout_last]
  connect_bd_net -net ifft_1_m_axis_data_tvalid  [get_bd_pins ifft_1/m_axis_data_tvalid] \
  [get_bd_pins tx_ifft_slice_0/ifft_dout_valid] \
  [get_bd_pins fft_time_sync_0/rf_din_valid]
  connect_bd_net -net prbs7_generator_0_prbs_out  [get_bd_pins prbs7_generator_0/prbs_out] \
  [get_bd_pins tx_gen_0/rand_in0]
  connect_bd_net -net prbs7_generator_1_prbs_out  [get_bd_pins prbs7_generator_1/prbs_out] \
  [get_bd_pins tx_gen_0/rand_in1]
  connect_bd_net -net prbs7_generator_2_prbs_out  [get_bd_pins prbs7_generator_2/prbs_out] \
  [get_bd_pins tx_gen_0/rand_in2]
  connect_bd_net -net prbs7_generator_3_prbs_out  [get_bd_pins prbs7_generator_3/prbs_out] \
  [get_bd_pins tx_gen_0/rand_in3]
  connect_bd_net -net rx_fft_slice_0_fft_dout_cnt  [get_bd_pins rx_fft_slice_0/fft_dout_cnt] \
  [get_bd_pins channelEst_0/din_cnt]
  connect_bd_net -net rx_fft_slice_0_fft_dout_ready  [get_bd_pins rx_fft_slice_0/fft_dout_ready] \
  [get_bd_pins fft_1/m_axis_data_tready]
  connect_bd_net -net rx_fft_slice_0_fft_dout_slice_I_16bit  [get_bd_pins rx_fft_slice_0/fft_dout_slice_I_16bit] \
  [get_bd_pins channelEst_0/din_I]
  connect_bd_net -net rx_fft_slice_0_fft_dout_slice_Q_16bit  [get_bd_pins rx_fft_slice_0/fft_dout_slice_Q_16bit] \
  [get_bd_pins channelEst_0/din_Q]
  connect_bd_net -net tb_top_0_fft_start  [get_bd_pins tx_ifft_slice_0/fft_start] \
  [get_bd_pins fft_time_sync_0/rf_din_start]
  connect_bd_net -net tb_top_0_sys_clk  [get_bd_pins tb_top_0/sys_clk] \
  [get_bd_pins ifft_1/aclk] \
  [get_bd_pins fft_1/aclk] \
  [get_bd_pins rx_fft_slice_0/sys_clk] \
  [get_bd_pins tx_ifft_slice_0/sys_clk] \
  [get_bd_pins fft_time_sync_0/sys_clk] \
  [get_bd_pins cmpy_0/aclk] \
  [get_bd_pins cmpy_1/aclk] \
  [get_bd_pins div_gen_0/aclk] \
  [get_bd_pins channelEst_0/sys_clk] \
  [get_bd_pins div_gen_1/aclk] \
  [get_bd_pins prbs7_generator_0/sys_clk] \
  [get_bd_pins prbs7_generator_1/sys_clk] \
  [get_bd_pins prbs7_generator_2/sys_clk] \
  [get_bd_pins prbs7_generator_3/sys_clk] \
  [get_bd_pins tx_gen_0/sys_clk] \
  [get_bd_pins EQ_0/sys_clk]
  connect_bd_net -net tb_top_0_sys_rst_n  [get_bd_pins tb_top_0/sys_rst_n] \
  [get_bd_pins rx_fft_slice_0/sys_rst_n] \
  [get_bd_pins tx_ifft_slice_0/sys_rst_n] \
  [get_bd_pins fft_time_sync_0/sys_rst_n] \
  [get_bd_pins channelEst_0/sys_rst_n] \
  [get_bd_pins prbs7_generator_3/sys_rst_n] \
  [get_bd_pins prbs7_generator_2/sys_rst_n] \
  [get_bd_pins prbs7_generator_1/sys_rst_n] \
  [get_bd_pins prbs7_generator_0/sys_rst_n] \
  [get_bd_pins tx_gen_0/sys_rst_n] \
  [get_bd_pins EQ_0/sys_rst_n]
  connect_bd_net -net tx_gen_0_cfg_fft  [get_bd_pins tx_gen_0/cfg_fft] \
  [get_bd_pins fft_1/s_axis_config_tdata]
  connect_bd_net -net tx_gen_0_cfg_ifft  [get_bd_pins tx_gen_0/cfg_ifft] \
  [get_bd_pins ifft_1/s_axis_config_tdata]
  connect_bd_net -net tx_gen_0_cfg_valid  [get_bd_pins tx_gen_0/cfg_valid] \
  [get_bd_pins ifft_1/s_axis_config_tvalid] \
  [get_bd_pins fft_1/s_axis_config_tvalid]
  connect_bd_net -net tx_gen_0_ifft_din  [get_bd_pins tx_gen_0/ifft_din] \
  [get_bd_pins ifft_1/s_axis_data_tdata]
  connect_bd_net -net tx_gen_0_ifft_din_last  [get_bd_pins tx_gen_0/ifft_din_last] \
  [get_bd_pins ifft_1/s_axis_data_tlast]
  connect_bd_net -net tx_gen_0_ifft_din_valid  [get_bd_pins tx_gen_0/ifft_din_valid] \
  [get_bd_pins ifft_1/s_axis_data_tvalid]
  connect_bd_net -net tx_gen_0_ifft_dout_slice  [get_bd_pins tx_ifft_slice_0/ifft_dout_slice] \
  [get_bd_pins fft_time_sync_0/rf_din]
  connect_bd_net -net tx_gen_0_tx_pattern0  [get_bd_pins tx_gen_0/tx_pattern0] \
  [get_bd_pins channelEst_0/tx_pattern0]
  connect_bd_net -net tx_ifft_slice_0_ifft_symbol_index  [get_bd_pins tx_ifft_slice_0/ifft_symbol_index] \
  [get_bd_pins fft_time_sync_0/symbol_index]
  connect_bd_net -net xfft_0_s_axis_data_tready  [get_bd_pins ifft_1/s_axis_data_tready] \
  [get_bd_pins tx_gen_0/ifft_din_ready]

  # Create address segments


  # Restore current instance
  current_bd_instance $oldCurInst

  validate_bd_design
  save_bd_design
}
# End of create_root_design()


##################################################################
# MAIN FLOW
##################################################################

create_root_design ""


