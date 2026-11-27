# What does the resizer see? OpenROAD (LibreLane 3.0.14 image) loads an ODB of a run the way the flow's resizer
# steps do (LibreLane io.tcl read_current_odb: all 9 PnR corners, base.sdc, dont_use; set_rc.tcl), estimates
# parasitics (-placement, or -global_routing when the ODB carries global routes and WV_EST=grt), and dumps:
#   <out>.all_corners.counts        worst-over-all-corners violation counts (see NOTE below)
#   <out>.<corner>.violators.rpt    per-corner report_check_types at the signoff limits
#   <out>.<corner>.probe_<lim>.rpt  every pin above a lower probe limit (distribution only)
#   <out>.nets.rpt                  report_net of the nets in WV_NETS at max_ss
# Read-only on the ODB: nothing is written back. env: _TCL_ENV_IN, SCRIPTS_DIR, _LIB_CORNER_<i>, WV_OUT, WV_EST,
# WV_PROBE_LIMITS, WV_NETS.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
set sta_report_default_digits 6
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
set est placement
if { [info exists ::env(WV_EST)] && $::env(WV_EST) eq "grt" } {
    if { [grt::have_routes] } {
        estimate_parasitics -global_routing
        set est global_routing
    } else {
        puts "WV: no global routes in this ODB, falling back to placement estimate"
        estimate_parasitics -placement
    }
} else {
    estimate_parasitics -placement
}
puts "WV: parasitics estimated from $est"
set out $::env(WV_OUT)
# NOTE: with all 9 corners loaded in one process, sta::max_*_violation_count is the worst over ALL corners (it does
# not follow the command corner), so it is written once as a global number; per-corner counts come from the
# per-corner report_check_types files below (count them with tools/count_checks.py).
set fh [open "${out}.all_corners.counts" w]
puts $fh "all_corners est $est slew [sta::max_slew_violation_count] cap [sta::max_capacitance_violation_count] fanout [sta::max_fanout_violation_count]"
close $fh
foreach corner [lln::get_corner_names] {
    sta::redirect_file_begin "${out}.${corner}.violators.rpt"
    report_check_types -max_slew -max_capacitance -max_fanout -violators -corner $corner
    sta::redirect_file_end
}
if { [info exists ::env(WV_NETS)] && $::env(WV_NETS) ne "" } {
    sta::redirect_file_begin "${out}.nets.rpt"
    set f [open $::env(WV_NETS) r]
    while { [gets $f n] >= 0 } {
        set n [string trim $n]
        if { $n eq "" } { continue }
        if { [get_nets -quiet $n] eq "" } { puts "WV: net $n not in this ODB"; continue }
        report_net -digits 6 -corner max_ss_125C_3v00 $n
    }
    close $f
    sta::redirect_file_end
}
if { [info exists ::env(WV_PROBE_LIMITS)] } {
    foreach lim $::env(WV_PROBE_LIMITS) {
        set_max_transition $lim [current_design]
        foreach corner {max_ss_125C_3v00} {
            sta::redirect_file_begin "${out}.${corner}.probe_${lim}.rpt"
            report_check_types -max_slew -violators -corner $corner
            sta::redirect_file_end
        }
    }
}
