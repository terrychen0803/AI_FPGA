# Run only in the linked/routed top-level design, not inside XDC.
proc check_application_ack {report_path} {
    set first [get_cells -hier -filter {NAME =~ */test_memory_write_0/inst/ack_meta_reg}]
    set second [get_cells -hier -filter {NAME =~ */test_memory_write_0/inst/ack_sync_reg}]
    if {[llength $first]!=1 || [llength $second]!=1} {error "ACK stages must resolve uniquely"}
    foreach c [list $first $second] {
        if {![get_property ASYNC_REG $c]} {error "Missing ACK ASYNC_REG: $c"}
        if {[get_clocks -of_objects [get_pins $c/C]] ne "clk_pl_0"} {error "Unexpected ACK receive clock"}
    }
    set source [all_fanin -flat -startpoints_only -to [get_pins $first/D]]
    if {[llength $source]!=1 || [get_clocks -of_objects $source] ne "RFADC0_CLK"} {error "Unexpected ACK launch domain"}
    set sinks [all_fanout -flat -endpoints_only -from [get_pins $first/Q]]
    if {[llength $sinks]!=1 || $sinks ne [get_pins $second/D]} {error "ACK first stage must only feed second stage"}
    set f [open $report_path w]
    puts $f "PASS: both ACK stages unique, ASYNC_REG=1, clock=clk_pl_0"
    puts $f "Asynchronous launch: $source"
    puts $f "First-stage sink: $sinks"
    close $f
}
