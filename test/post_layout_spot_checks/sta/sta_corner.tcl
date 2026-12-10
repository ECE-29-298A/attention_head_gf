# One corner of the extra STA checks. Environment: CORNER LIB SPEF NL SDC CRF.
# CRF is OpenSTA's coupling reduction factor: coupling caps are grounded and scaled by it
# (0 = no coupling, 1 = the flow's setting, 2 = a Miller-factor worst case for crosstalk).
read_liberty $::env(LIB)
read_verilog $::env(NL)
link_design tt_um_attention_head_gf
read_sdc $::env(SDC)
read_spef -coupling_reduction_factor $::env(CRF) $::env(SPEF)
set_propagated_clock [all_clocks]
puts "=== corner $::env(CORNER) crf $::env(CRF)"
puts "--- check_setup (unclocked, unconstrained, loops, generated clocks)"
check_setup -verbose
puts "--- violators: min_pulse_width min_period max_slew max_cap max_fanout"
report_check_types -min_pulse_width -min_period -max_slew -max_capacitance -max_fanout -violators
puts "--- recovery/removal paths"
report_check_types -recovery -removal -verbose
puts "--- worst min pulse width check"
report_check_types -min_pulse_width -verbose -format end
puts "--- worst setup / hold"
report_worst_slack -max
report_worst_slack -min
report_tns
