# Earliest and latest arrival at the combinationally decoded output pins from each flop in their cone
# (FLOPS, space separated). The spread bounds the widest glitch the decode can make.
read_liberty $::env(LIB)
read_verilog $::env(NL)
link_design tt_um_attention_head_gf
read_sdc $::env(SDC)
read_spef $::env(SPEF)
set_propagated_clock [all_clocks]
foreach o {uo_out[1] uio_oe[1]} {
  foreach f $::env(FLOPS) {
    foreach t {min max} {
      puts "Q $o $f $t"
      report_checks -from [get_cells $f] -to [get_ports $o] -path_delay $t -format end
    }
  }
}
