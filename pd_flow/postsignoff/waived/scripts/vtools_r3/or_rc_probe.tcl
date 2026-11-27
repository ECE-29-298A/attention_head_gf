# Print the per-layer RC that LibreLane's set_rc.tcl would apply from the tech LEF (set_layers_default_rc formula,
# in set_layer_rc units) and the resulting set_wire_rc signal/clock values per corner. Read-only.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
puts "WV units: distance [sta::unit_scale distance] resistance [sta::unit_scale resistance] capacitance [sta::unit_scale capacitance]"
foreach layer [get_layers -type ROUTING] {
    set layer_name [$layer getName]
    lassign [est::dblayer_wire_rc $layer] r_ohm_m c_f_m
    set r [expr $r_ohm_m * [sta::unit_scale distance] / [sta::unit_scale resistance]]
    set c [expr $c_f_m * [sta::unit_scale distance] / [sta::unit_scale capacitance]]
    puts "WV layer $layer_name res $r cap $c"
}
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
foreach corner [lln::get_corner_names] {
    set sc [sta::find_corner $corner]
    puts "WV wire $corner signal_res [est::wire_signal_resistance $sc] signal_cap [est::wire_signal_capacitance $sc] clk_res [est::wire_clk_resistance $sc] clk_cap [est::wire_clk_capacitance $sc]"
}
