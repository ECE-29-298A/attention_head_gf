# Independent signoff-style STA of one corner (OpenSTA `sta`, LibreLane 3.0.14 image). My own script, not the
# flow's corner.tcl. Inputs come from environment variables so the same script serves the reference, a candidate
# and what-if probes:
#   WV_CORNER  corner name              WV_LIB   Liberty file of the corner
#   WV_NL      gate netlist (final/nl)  WV_SPEF  SPEF of the corner's RC (optional: without it, pin caps only)
#   WV_ENV     Tcl file that sets ::env for base.sdc (the REFERENCE run's step-55 env file, so the SDC values
#              are the reference's whatever the candidate did)
#   WV_SDC     SDC to read (the flow's default SDC, base.sdc in the image)
#   WV_OUT     output prefix
#   WV_PROBE_LIMITS  optional space-separated lower transition limits for distribution dumps (e.g. "2.4 2.7")
#   WV_ECO     optional file of "instance lib_cell" lines: replace_cell before the analysis (what-if sizing)
#   WV_NETS    optional file of net names to report with report_net (pin/wire/total cap)
set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um
set sta_report_default_digits 6
set corner $::env(WV_CORNER)
define_corners $corner
read_liberty -corner $corner $::env(WV_LIB)
read_verilog $::env(WV_NL)
link_design tt_um_attention_head_gf
source $::env(WV_ENV)
# base.sdc reads these from the environment exactly as LibreLane's read_current_sdc provides them
set ::env(IO_PCT) [expr $::env(IO_DELAY_CONSTRAINT) / 100.0]
set ::env(SYNTH_TIMING_DERATE) [expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]
set ::env(SYNTH_MAX_FANOUT) $::env(MAX_FANOUT_CONSTRAINT)
set ::env(SYNTH_CLOCK_UNCERTAINTY) $::env(CLOCK_UNCERTAINTY_CONSTRAINT)
set ::env(SYNTH_CLOCK_TRANSITION) $::env(CLOCK_TRANSITION_CONSTRAINT)
set ::env(SYNTH_CAP_LOAD) $::env(OUTPUT_CAP_LOAD)
set ::env(SYNTH_MAX_TRAN) $::env(MAX_TRANSITION_CONSTRAINT)
read_sdc $::env(WV_SDC)
if { [info exists ::env(WV_SPEF)] && $::env(WV_SPEF) ne "" } {
    read_spef -corner $corner $::env(WV_SPEF)
}
# parasitic annotation completeness (an unannotated net is analysed with zero wire: optimistic)
sta::redirect_file_begin "$::env(WV_OUT).annot.rpt"
report_parasitic_annotation -report_unannotated
sta::redirect_file_end
if { [info exists ::env(WV_ECO)] && $::env(WV_ECO) ne "" } {
    set f [open $::env(WV_ECO) r]
    while { [gets $f line] >= 0 } {
        if { [string trim $line] eq "" || [string index $line 0] eq "#" } { continue }
        lassign $line inst cell
        set lc [get_lib_cells -quiet */$cell]
        if { [llength $lc] != 1 } { puts "ECO ERROR: lib cell $cell matches [llength $lc] cells"; exit 4 }
        set ic [get_cells -quiet $inst]
        if { [llength $ic] != 1 } { puts "ECO ERROR: instance $inst not found"; exit 4 }
        replace_cell $ic $lc
        set now [get_property $ic ref_name]
        if { $now ne $cell } { puts "ECO ERROR: $inst is $now after replace_cell, wanted $cell"; exit 4 }
        puts "ECO replace_cell $inst $cell"
    }
    close $f
}
set out $::env(WV_OUT)
set fh [open "${out}.counts" w]
puts $fh "corner $corner"
puts $fh "slew [sta::max_slew_violation_count]"
puts $fh "cap [sta::max_capacitance_violation_count]"
puts $fh "fanout [sta::max_fanout_violation_count]"
close $fh
sta::redirect_file_begin "${out}.violators.rpt"
report_check_types -max_slew -max_capacitance -max_fanout -violators -corner $corner
sta::redirect_file_end
sta::redirect_file_begin "${out}.timing.rpt"
report_tns -digits 6
report_wns -digits 6
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
sta::redirect_file_end
if { [info exists ::env(WV_NETS)] && $::env(WV_NETS) ne "" } {
    sta::redirect_file_begin "${out}.nets.rpt"
    set f [open $::env(WV_NETS) r]
    while { [gets $f n] >= 0 } {
        set n [string trim $n]
        if { $n eq "" } { continue }
        report_net -digits 6 -corner $corner $n
    }
    close $f
    sta::redirect_file_end
}
if { [info exists ::env(WV_PROBE_LIMITS)] } {
    foreach lim $::env(WV_PROBE_LIMITS) {
        # distribution probe only: a lower design limit makes report_check_types list every pin above it
        set_max_transition $lim [current_design]
        sta::redirect_file_begin "${out}.probe_${lim}.rpt"
        report_check_types -max_slew -violators -corner $corner
        sta::redirect_file_end
        set fh [open "${out}.probe_${lim}.count" w]
        puts $fh "slew_above_${lim} [sta::max_slew_violation_count]"
        close $fh
    }
}

if { [info exists ::env(WV_CAP_PROBE)] && $::env(WV_CAP_PROBE) ne "" } {
    # stage 3: cap distribution probe, run LAST so it cannot affect any report above. A tiny design limit makes
    # report_check_types list every driver pin with its load; the true limit per pin is min(0.2, Liberty
    # max_capacitance), applied afterwards by tools/cap_margin.py.
    set_max_capacitance $::env(WV_CAP_PROBE) [current_design]
    sta::redirect_file_begin "${out}.capprobe.rpt"
    report_check_types -max_capacitance -violators -corner $corner
    sta::redirect_file_end
}
