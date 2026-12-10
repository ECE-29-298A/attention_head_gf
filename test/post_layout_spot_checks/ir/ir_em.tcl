# Static IR drop and power-grid EM of the final layout. Environment: ODB LIB SDC SPEF VDD ACT OUT.
# ACT = "default" (OpenSTA's default activity) or a toggle rate applied to every net and input.
read_db $::env(ODB)
read_liberty $::env(LIB)
read_sdc $::env(SDC)
read_spef $::env(SPEF)
set_propagated_clock [all_clocks]
if {$::env(ACT) ne "default"} {
  set_power_activity -global -activity $::env(ACT)
  set_power_activity -input -activity $::env(ACT)
}
report_power
set_pdnsim_net_voltage -net VPWR -voltage $::env(VDD)
set_pdnsim_net_voltage -net VGND -voltage 0
analyze_power_grid -net VPWR -enable_em -em_outfile $::env(OUT)_VPWR_em.csv
analyze_power_grid -net VGND -enable_em -em_outfile $::env(OUT)_VGND_em.csv
