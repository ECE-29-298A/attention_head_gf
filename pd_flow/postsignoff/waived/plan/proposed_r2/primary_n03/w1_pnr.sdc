set clock_port __VIRTUAL_CLK__
if { [info exists ::env(CLOCK_PORT)] } {
    set port_count [llength $::env(CLOCK_PORT)]

    if { $port_count == "0" } {
        puts "\[WARNING] No CLOCK_PORT found. A dummy clock will be used."
    } elseif { $port_count != "1" } {
        puts "\[WARNING] Multi-clock files are not currently supported by the base SDC file. Only the first clock will be constrained."
    }

    if { $port_count > "0" } {
        set ::clock_port [lindex $::env(CLOCK_PORT) 0]
    }
}
set port_args [get_ports $clock_port]
puts "\[INFO] Using clock $clock_port…"
create_clock {*}$port_args -name $clock_port -period $::env(CLOCK_PERIOD)

set input_delay_value [expr $::env(CLOCK_PERIOD) * $::env(IO_DELAY_CONSTRAINT) / 100]
set output_delay_value [expr $::env(CLOCK_PERIOD) * $::env(IO_DELAY_CONSTRAINT) / 100]
puts "\[INFO] Setting output delay to: $output_delay_value"
puts "\[INFO] Setting input delay to: $input_delay_value"

set_max_fanout $::env(MAX_FANOUT_CONSTRAINT) [current_design]
if { [info exists ::env(MAX_TRANSITION_CONSTRAINT)] } {
    set_max_transition $::env(MAX_TRANSITION_CONSTRAINT) [current_design]
}
if { [info exists ::env(MAX_CAPACITANCE_CONSTRAINT)] } {
    set_max_capacitance $::env(MAX_CAPACITANCE_CONSTRAINT) [current_design]
} 

set clk_input [get_port $clock_port]
set clk_indx [lsearch [all_inputs] $clk_input]
set all_inputs_wo_clk [lreplace [all_inputs] $clk_indx $clk_indx ""]

#set rst_input [get_port resetn]
#set rst_indx [lsearch [all_inputs] $rst_input]
#set all_inputs_wo_clk_rst [lreplace $all_inputs_wo_clk $rst_indx $rst_indx ""]
set all_inputs_wo_clk_rst $all_inputs_wo_clk

# correct resetn
set clocks [get_clocks $clock_port]

set_input_delay $input_delay_value -clock $clocks $all_inputs_wo_clk_rst
set_output_delay $output_delay_value -clock $clocks [all_outputs]

if { ![info exists ::env(SYNTH_CLK_DRIVING_CELL)] } {
    set ::env(SYNTH_CLK_DRIVING_CELL) $::env(SYNTH_DRIVING_CELL)
}

set_driving_cell \
    -lib_cell [lindex [split $::env(SYNTH_DRIVING_CELL) "/"] 0] \
    -pin [lindex [split $::env(SYNTH_DRIVING_CELL) "/"] 1] \
    $all_inputs_wo_clk_rst

set_driving_cell \
    -lib_cell [lindex [split $::env(SYNTH_CLK_DRIVING_CELL) "/"] 0] \
    -pin [lindex [split $::env(SYNTH_CLK_DRIVING_CELL) "/"] 1] \
    $clk_input

set cap_load [expr $::env(OUTPUT_CAP_LOAD) / 1000.0]
puts "\[INFO] Setting load to: $cap_load"
set_load $cap_load [all_outputs]

puts "\[INFO] Setting clock uncertainty to: $::env(CLOCK_UNCERTAINTY_CONSTRAINT)"
set_clock_uncertainty $::env(CLOCK_UNCERTAINTY_CONSTRAINT) $clocks

puts "\[INFO] Setting clock transition to: $::env(CLOCK_TRANSITION_CONSTRAINT)"
set_clock_transition $::env(CLOCK_TRANSITION_CONSTRAINT) $clocks

puts "\[INFO] Setting timing derate to: $::env(TIME_DERATING_CONSTRAINT)%"
set_timing_derate -early [expr 1-[expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]]
set_timing_derate -late [expr 1+[expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]]

if { [info exists ::env(OPENLANE_SDC_IDEAL_CLOCKS)] && $::env(OPENLANE_SDC_IDEAL_CLOCKS) } {
    unset_propagated_clock [all_clocks]
} else {
    set_propagated_clock [all_clocks]
}


# ---- P&R only (W1, pd_flow/postsignoff/waived/plan/PLAN_round2.txt). Everything above is LibreLane 3.0.14
# scripts/base.sdc byte for byte. Signoff STA reads SIGNOFF_SDC_FILE (w1_signoff.sdc = base.sdc), not this file.
# set_load on a net replaces its estimated wire parasitics in the P&R steps (a lumped C, no wire R), so
# RepairDesignPostGPL sizes these 37 drivers for the given load. Fitted over trial layouts, not the final RCX
# caps (on the shipped layout RCX wire cap / set_load = 0.53 to 1.44).
set_load 0.036675 [get_nets {_0009_}]
set_load 0.032000 [get_nets {_0080_}]
set_load 0.005373 [get_nets {_0227_}]
set_load 0.017114 [get_nets {_0233_}]
set_load 0.013406 [get_nets {_0476_}]
set_load 0.010000 [get_nets {_0497_}]
set_load 0.003252 [get_nets {_0543_}]
set_load 0.015100 [get_nets {_0558_}]
set_load 0.022000 [get_nets {_0563_}]
set_load 0.006248 [get_nets {_0612_}]
set_load 0.008510 [get_nets {_0619_}]
set_load 0.004046 [get_nets {_0629_}]
set_load 0.008000 [get_nets {_0633_}]
set_load 0.011441 [get_nets {_0639_}]
set_load 0.016831 [get_nets {_0642_}]
set_load 0.041063 [get_nets {_0656_}]
set_load 0.055000 [get_nets {_0659_}]
set_load 0.018611 [get_nets {_0685_}]
set_load 0.019613 [get_nets {_0771_}]
set_load 0.025636 [get_nets {_0779_}]
set_load 0.024202 [get_nets {_0780_}]
set_load 0.026663 [get_nets {_0795_}]
set_load 0.020572 [get_nets {_0811_}]
set_load 0.014215 [get_nets {_0865_}]
set_load 0.008687 [get_nets {_0875_}]
set_load 0.018979 [get_nets {_0878_}]
set_load 0.015392 [get_nets {_0916_}]
set_load 0.018911 [get_nets {_0929_}]
set_load 0.037966 [get_nets {config_chain\[4\]}]
set_load 0.015700 [get_nets {config_chain\[5\]}]
set_load 0.047217 [get_nets {core.divider_unit.dq\[9\]}]
set_load 0.035469 [get_nets {core.mac.sel\[0\]}]
set_load 0.030000 [get_nets {core.mac.sel\[1\]}]
set_load 0.041384 [get_nets {core.mac.sel\[2\]}]
set_load 0.018925 [get_nets {core.out_valid}]
set_load 0.026883 [get_nets {core.spi_mosi_oe}]
set_load 0.023930 [get_nets {core.state\[0\]}]
