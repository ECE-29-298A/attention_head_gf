# What-if: give one instance at a time a different master (normally its reference, smaller size) on a finished
# run's signoff parasitics, and report the worst pin slew of the net it drives and of the nets driving its inputs.
# Derived, not a flow result: routing and parasitics stay as signed off; only the pin caps and drive change.
# env: NR_ENV NR_LIB NR_SPEF WD_LIST (file: "inst master" per line, master without the library prefix) WD_OUT (tsv)
source $::env(NR_ENV)
set ::env(OPENLANE_SDC_IDEAL_CLOCKS) 0
read_db $::env(CURRENT_ODB)
read_liberty $::env(NR_LIB)
read_sdc $::env(FALLBACK_SDC)
set_cmd_units -time ns -capacitance pF -resistance kOhm -distance um
read_spef $::env(NR_SPEF)
set block [ord::get_db_block]
set limit $::env(MAX_TRANSITION_CONSTRAINT)
set pfx gf180mcu_fd_sc_mcu7t5v0__
proc worst_net {n} {
    set w 0.0
    foreach p [get_pins -quiet -of_objects $n] {
        set s [get_property $p slew_max]
        if { $s ne "" && $s > $w } { set w $s }
    }
    return $w
}
proc nets_of {iname dir} {
    set out {}
    foreach p [get_pins -quiet -of_objects [get_cells $iname] -filter "direction == $dir"] {
        set n [get_nets -quiet -of_objects $p]
        if { $n ne "" } { lappend out $n }
    }
    return $out
}
set fh [open $::env(WD_LIST) r]; set items {}
foreach l [split [read $fh] "\n"] { set l [string trim $l]; if {$l ne ""} { lappend items $l } }
close $fh
set fo [open $::env(WD_OUT) w]
puts $fo [join {inst cur_master new_master out_net base_out_slew new_out_slew worst_in_net base_in_slew new_in_slew limit} "\t"]
foreach it $items {
    lassign $it iname newm
    set inst [$block findInst $iname]
    if { $inst eq "NULL" } { puts "whatif_down: WARNING no instance $iname"; continue }
    set curm [[$inst getMaster] getName]
    set m [[ord::get_db] findMaster "$pfx$newm"]
    if { $m eq "NULL" } { puts "whatif_down: WARNING no master $newm"; continue }
    set onets [nets_of $iname output]; set inets [nets_of $iname input]
    set bo 0.0; set onm ""
    foreach n $onets { set s [worst_net $n]; if {$s >= $bo} { set bo $s; set onm [get_full_name $n] } }
    set bi [dict create]
    foreach n $inets { dict set bi [get_full_name $n] [worst_net $n] }
    $inst swapMaster $m
    set no 0.0
    foreach n $onets { set s [worst_net $n]; if {$s > $no} { set no $s } }
    set wi ""; set wib 0.0; set win 0.0
    foreach n $inets { set s [worst_net $n]; if {$s >= $win} { set win $s; set wi [get_full_name $n]; set wib [dict get $bi [get_full_name $n]] } }
    $inst swapMaster [[ord::get_db] findMaster $curm]
    puts $fo [join [list $iname [string map [list $pfx ""] $curm] $newm $onm [format %.4f $bo] [format %.4f $no] $wi [format %.4f $wib] [format %.4f $win] $limit] "\t"]
}
close $fo
puts "whatif_down: [llength $items] items written to $::env(WD_OUT)"
