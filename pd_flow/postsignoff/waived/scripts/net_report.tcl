# Per-net slew/cap/length report for one corner of a finished LibreLane run, in the signoff setup.
# Run inside the LibreLane image with openroad:
#   openroad -exit -no_splash net_report.tcl
# Environment:
#   NR_ENV     the STAPostPNR per-corner env file (…/55-openroad-stapostpnr/<corner>/_env_*.tcl); it sets the
#              signoff SDC variables, FALLBACK_SDC, the libs and the step's CURRENT_ODB
#   NR_CORNER  corner name (e.g. max_ss_125C_3v00)
#   NR_LIB     liberty file of the corner
#   NR_SPEF    SPEF of the corner (signoff RCX), or the word "estimate" for estimate_parasitics -placement,
#              or "grt" for estimate_parasitics -global_routing (needs routes in the ODB)
#   NR_ODB     ODB to read (default: CURRENT_ODB of the env file)
#   NR_OUT     output TSV path
#   NR_ALL     1 = one row for every signal net; 0 = only nets with a max-slew violation (default 0)
source $::env(NR_ENV)
set corner $::env(NR_CORNER)
set odb [expr {[info exists ::env(NR_ODB)] ? $::env(NR_ODB) : $::env(CURRENT_ODB)}]
set all [expr {[info exists ::env(NR_ALL)] ? $::env(NR_ALL) : 0}]
set ::env(OPENLANE_SDC_IDEAL_CLOCKS) 0

read_db $odb
read_liberty $::env(NR_LIB)
read_sdc $::env(FALLBACK_SDC)
set_cmd_units -time ns -capacitance pF -resistance kOhm -distance um
if { $::env(NR_SPEF) eq "estimate" } {
    # same as LibreLane's set_rc.tcl without LAYERS_RC: set_wire_rc over the "constrained" routing layers
    # (Metal2..Metal5 here; DumpRCValues shows Signal Avg 2.751623e-01 ohm/um, 6.4324e-05 pF/um)
    set_wire_rc -signal -layers {Metal2 Metal3 Metal4 Metal5}
    set_wire_rc -clock -layers {Metal2 Metal3 Metal4 Metal5}
    estimate_parasitics -placement
} elseif { $::env(NR_SPEF) eq "grt" } {
    # same as LibreLane's set_rc.tcl without LAYERS_RC: set_wire_rc over the "constrained" routing layers
    # (Metal2..Metal5 here; DumpRCValues shows Signal Avg 2.751623e-01 ohm/um, 6.4324e-05 pF/um)
    set_wire_rc -signal -layers {Metal2 Metal3 Metal4 Metal5}
    set_wire_rc -clock -layers {Metal2 Metal3 Metal4 Metal5}
    estimate_parasitics -global_routing
} else {
    read_spef $::env(NR_SPEF)
}

set block [ord::get_db_block]
set dbu [$block getDbUnitsPerMicron]
set fh [open $::env(NR_OUT) w]
puts $fh [join {net driver driver_cell driver_pin n_loads loads drv_slew max_load_slew worst_pin worst_slew limit n_vio_pins vio_pins pin_cap wire_cap total_cap lib_pin_cap_sum routed_um hpwl_um drv_max_in_slew drv_in_pins drv_x drv_y bbox} "\t"]

proc pslew {pin} {
    set s [get_property $pin slew_max]
    if { $s eq "" } { return 0.0 }
    return $s
}

set limit $::env(MAX_TRANSITION_CONSTRAINT)
set nrows 0
foreach net [get_nets *] {
    set nname [get_full_name $net]
    set dbnet [$block findNet $nname]
    if { $dbnet eq "NULL" } { set dbnet [$block findNet [string map {"\[" "\\\[" "\]" "\\\]"} $nname]] }
    if { $dbnet eq "NULL" } { puts "net_report: WARNING no ODB net for $nname"; continue }
    set st [$dbnet getSigType]
    if { $st eq "POWER" || $st eq "GROUND" } { continue }
    set drvs [get_pins -quiet -of_objects $net -filter "direction == output"]
    set loads [get_pins -quiet -of_objects $net -filter "direction == input"]
    set ports [get_ports -quiet -of_objects $net]
    # slews and violations over all pins of the net
    set worst_pin ""; set worst 0.0; set vio [list]
    foreach p [concat $drvs $loads] {
        set s [pslew $p]
        if { $s > $worst } { set worst $s; set worst_pin [get_full_name $p] }
        if { $s > $limit } { lappend vio [get_full_name $p] }
    }
    if { !$all && [llength $vio] == 0 } { continue }
    set drv_name ""; set drv_cell ""; set drv_pin ""; set dslew 0.0; set dx ""; set dy ""
    set inslew 0.0; set inpins [list]
    if { [llength $drvs] > 0 } {
        set d [lindex $drvs 0]
        set drv_name [get_full_name [get_cells -of_objects $d]]
        set drv_cell [get_property [get_cells -of_objects $d] ref_name]
        set drv_pin [get_property $d lib_pin_name]
        set dslew [pslew $d]
        foreach ip [get_pins -quiet -of_objects [get_cells -of_objects $d] -filter "direction == input"] {
            set s [pslew $ip]
            lappend inpins "[get_property $ip lib_pin_name]=[format %.3f $s]"
            if { $s > $inslew } { set inslew $s }
        }
        set inst [$block findInst $drv_name]
        if { $inst eq "NULL" } { set inst [$block findInst [string map {"\[" "\\\[" "\]" "\\\]"} $drv_name]] }
        if { $inst ne "NULL" } {
            set loc [$inst getLocation]
            set dx [format %.2f [expr [lindex $loc 0] / double($dbu)]]
            set dy [format %.2f [expr [lindex $loc 1] / double($dbu)]]
        }
    } elseif { [llength $ports] > 0 } {
        set drv_name "PORT:[get_full_name [lindex $ports 0]]"
    }
    set maxload 0.0; set lnames [list]
    foreach p $loads {
        lappend lnames "[get_full_name $p]([get_property [get_cells -of_objects $p] ref_name])"
        set s [pslew $p]
        if { $s > $maxload } { set maxload $s }
    }
    foreach p $ports { lappend lnames "PORT:[get_full_name $p]" }
    # capacitance: total from STA (pin + wire, max over rise/fall), pin sum from liberty
    set pin_cap 0.0
    # pin / wire / total capacitance as STA sees them (report_net, max over rise/fall)
    sta::redirect_string_begin
    report_net -digits 6 $nname
    set rn [sta::redirect_string_end]
    set pcap_sta ""; set wcap ""; set tot ""
    if { [regexp {Pin capacitance:\s*([0-9.]+(?:[eE][+-]?[0-9]+)?)(?:-([0-9.]+(?:[eE][+-]?[0-9]+)?))?} $rn -> a b] } { set pcap_sta [expr {$b ne "" ? $b : $a}] }
    if { [regexp {Wire capacitance:\s*([0-9.]+(?:[eE][+-]?[0-9]+)?)(?:-([0-9.]+(?:[eE][+-]?[0-9]+)?))?} $rn -> a b] } { set wcap [expr {$b ne "" ? $b : $a}] }
    if { [regexp {Total capacitance:\s*([0-9.]+(?:[eE][+-]?[0-9]+)?)(?:-([0-9.]+(?:[eE][+-]?[0-9]+)?))?} $rn -> a b] } { set tot [expr {$b ne "" ? $b : $a}] }
    # routed length and pin bounding box from the ODB
    set rlen 0.0
    set xs [list]; set ys [list]
    foreach it [$dbnet getITerms] {
        set bb [$it getBBox]
        lappend xs [expr ([$bb xMin] + [$bb xMax]) / 2]; lappend ys [expr ([$bb yMin] + [$bb yMax]) / 2]
    }
    foreach bt [$dbnet getBTerms] {
        foreach bp [$bt getBPins] {
            set bb [$bp getBBox]
            lappend xs [expr ([$bb xMin] + [$bb xMax]) / 2]; lappend ys [expr ([$bb yMin] + [$bb yMax]) / 2]
        }
    }
    set hpwl 0.0; set bbox ""
    if { [llength $xs] > 0 } {
        set x0 [tcl::mathfunc::min {*}$xs]; set x1 [tcl::mathfunc::max {*}$xs]
        set y0 [tcl::mathfunc::min {*}$ys]; set y1 [tcl::mathfunc::max {*}$ys]
        set hpwl [expr (($x1 - $x0) + ($y1 - $y0)) / double($dbu)]
        set bbox [format "%.1f,%.1f,%.1f,%.1f" [expr $x0/double($dbu)] [expr $y0/double($dbu)] [expr $x1/double($dbu)] [expr $y1/double($dbu)]]
    }
    puts $fh [join [list $nname $drv_name $drv_cell $drv_pin [llength $loads] [join $lnames " "] \
        [format %.4f $dslew] [format %.4f $maxload] $worst_pin [format %.4f $worst] $limit [llength $vio] [join $vio " "] \
        $pcap_sta $wcap $tot "" [format %.2f $rlen] [format %.2f $hpwl] [format %.4f $inslew] [join $inpins " "] $dx $dy $bbox] "\t"]
    incr nrows
}
close $fh
puts "net_report: corner $corner parasitics $::env(NR_SPEF) rows $nrows max_slew_violation_count [sta::max_slew_violation_count]"
