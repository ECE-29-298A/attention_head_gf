# What-if slews on a finished run's signoff parasitics (derived, not a flow result).
# env: NR_ENV NR_LIB NR_SPEF NR_ODB(opt) WI_NETS (file: one net per line) WI_OUT (tsv)
# For every listed net it reports the worst pin slew of the net
#   base     : as signed off (RCX SPEF)
#   nowire   : with the net's wire removed (set_load 0 on the net: pins only), all listed nets at once.
#              If this is still above the limit, no placement of the cells can fix the net at its current
#              driver size: the driver must get stronger (or the load must be split).
#   upsize   : with every listed net's driver replaced by the next drive strength (_1->_2, _2->_4), on the same
#              routing and parasitics, all at once.
source $::env(NR_ENV)
set odb [expr {[info exists ::env(NR_ODB)] ? $::env(NR_ODB) : $::env(CURRENT_ODB)}]
set ::env(OPENLANE_SDC_IDEAL_CLOCKS) 0
read_db $odb
read_liberty $::env(NR_LIB)
read_sdc $::env(FALLBACK_SDC)
set_cmd_units -time ns -capacitance pF -resistance kOhm -distance um
read_spef $::env(NR_SPEF)
set block [ord::get_db_block]
set limit $::env(MAX_TRANSITION_CONSTRAINT)
set nets [list]
set fh [open $::env(WI_NETS) r]
foreach l [split [read $fh] "\n"] { set l [string trim $l]; if {$l ne ""} { lappend nets $l } }
close $fh
# optional: extra nets whose slews are reported (their drivers are not changed)
set extra [list]
if { [info exists ::env(WI_REPORT)] } {
    set fh [open $::env(WI_REPORT) r]
    foreach l [split [read $fh] "\n"] { set l [string trim $l]; if {$l ne ""} { lappend extra $l } }
    close $fh
}
proc worst {n} {
    set w 0.0
    foreach p [get_pins -quiet -of_objects [get_nets $n]] {
        set s [get_property $p slew_max]
        if { $s ne "" && $s > $w } { set w $s }
    }
    return $w
}
proc drv {n} {
    set d [get_pins -quiet -of_objects [get_nets $n] -filter "direction == output"]
    if { [llength $d] == 0 } { return "" }
    return [get_cells -of_objects [lindex $d 0]]
}
proc esc {n} { return [string map {"\[" "\\\[" "\]" "\\\]"} $n] }
set res [dict create]
foreach n $nets {
    set c [drv [esc $n]]
    dict set res $n base [worst [esc $n]]
    dict set res $n inst [expr {$c eq "" ? "" : [get_full_name $c]}]
    dict set res $n cell [expr {$c eq "" ? "" : [get_property $c ref_name]}]
}
foreach n $extra { dict set xres $n base [worst [esc $n]] }
# upsize (all at once)
foreach n $nets {
    set iname [dict get $res $n inst]
    set cname [dict get $res $n cell]
    if { $iname eq "" } { dict set res $n newcell ""; continue }
    if { ![regexp {^(.*)_(\d+)$} $cname -> stem sz] } { dict set res $n newcell ""; continue }
    set nxt [expr {$sz == 1 ? 2 : ($sz == 2 ? 4 : ($sz == 4 ? 8 : 0))}]
    set m [[ord::get_db] findMaster "${stem}_$nxt"]
    if { $m eq "NULL" } { dict set res $n newcell ""; continue }
    set inst [$block findInst $iname]
    if { $inst eq "NULL" } { set inst [$block findInst [esc $iname]] }
    $inst swapMaster $m
    dict set res $n newcell "${stem}_$nxt"
}
foreach n $nets { dict set res $n upsize [worst [esc $n]] }
set xres [dict create]
foreach n $extra { dict set xres $n upsize [worst [esc $n]] }
# undo the upsizes, then remove the wires (all at once)
foreach n $nets {
    set iname [dict get $res $n inst]
    if { [dict get $res $n newcell] eq "" } { continue }
    set inst [$block findInst $iname]
    if { $inst eq "NULL" } { set inst [$block findInst [esc $iname]] }
    $inst swapMaster [[ord::get_db] findMaster [dict get $res $n cell]]
}
foreach n $nets { set_load 0 [get_nets [esc $n]] }
foreach n $nets { dict set res $n nowire [worst [esc $n]] }
foreach n $extra { dict set xres $n nowire [worst [esc $n]] }
set fo [open $::env(WI_OUT) w]
puts $fo [join {net driver cell base_slew nowire_slew next_cell upsize_slew limit} "\t"]
foreach n $nets {
    puts $fo [join [list $n [dict get $res $n inst] [dict get $res $n cell] [format %.4f [dict get $res $n base]] \
        [format %.4f [dict get $res $n nowire]] [dict get $res $n newcell] [format %.4f [dict get $res $n upsize]] $limit] "\t"]
}
foreach n $extra {
    puts $fo [join [list "REPORT:$n" "" "" "" [format %.4f [dict get $xres $n nowire]] "" [format %.4f [dict get $xres $n upsize]] $limit] "\t"]
}
close $fo
puts "whatif: [llength $nets] nets written to $::env(WI_OUT)"
