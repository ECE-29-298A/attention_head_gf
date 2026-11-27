#!/usr/bin/env python3
"""Signoff summary of one or more LibreLane runs, straight from final/metrics.json.
usage: signoff_metrics.py <run_dir (…/runs/wokwi)> [...] [--json OUT]
Prints std-cell area by class, 9-corner setup/hold worst slack, slew/cap/fanout per corner, DRC/LVS/antenna, power."""
import json, sys, os
args = sys.argv[1:]; out = None
if '--json' in args:
    i = args.index('--json'); out = args[i + 1]; del args[i:i + 2]
CLASSES = ['sequential_cell', 'multi_input_combinational_cell', 'inverter', 'buffer', 'timing_repair_buffer',
           'clock_buffer', 'clock_inverter', 'tap_cell', 'endcap_cell', 'tie_cell']
CORNERS = ['nom_tt_025C_3v30', 'nom_ss_125C_3v00', 'nom_ff_n40C_3v60', 'min_tt_025C_3v30', 'min_ss_125C_3v00',
           'min_ff_n40C_3v60', 'max_tt_025C_3v30', 'max_ss_125C_3v00', 'max_ff_n40C_3v60']
res = {}
for run in args:
    m = json.load(open(os.path.join(run, 'final', 'metrics.json'))); g = m.get
    r = {'run': run, 'stdcell': g('design__instance__area__stdcell'),
         'classes': {c: (g(f'design__instance__area__class:{c}'), g(f'design__instance__count__class:{c}')) for c in CLASSES},
         'utilization': g('design__instance__utilization__stdcell'),
         'setup_ws': {c: g(f'timing__setup__ws__corner:{c}') for c in CORNERS},
         'hold_ws': {c: g(f'timing__hold__ws__corner:{c}') for c in CORNERS},
         'setup_tns': g('timing__setup__tns'), 'hold_tns': g('timing__hold__tns'),
         'slew': g('design__max_slew_violation__count'), 'cap': g('design__max_cap_violation__count'),
         'fanout': g('design__max_fanout_violation__count'),
         'slew_c': {c: g(f'design__max_slew_violation__count__corner:{c}') for c in CORNERS},
         'cap_c': {c: g(f'design__max_cap_violation__count__corner:{c}') for c in CORNERS},
         'fanout_c': {c: g(f'design__max_fanout_violation__count__corner:{c}') for c in CORNERS},
         'route_drc': g('route__drc_errors'), 'magic_drc': g('magic__drc_error__count'),
         'klayout_drc': g('klayout__drc_error__count'), 'illegal_overlap': g('magic__illegal_overlap__count'),
         'lvs_errors': g('design__lvs_error__count'), 'antenna_nets': g('antenna__violating__nets'),
         'antenna_pins': g('antenna__violating__pins'), 'route_antenna': g('route__antenna_violation__count'),
         'disconnected_pins': g('design__disconnected_pin__count'),
         'critical_disconnected': g('design__critical_disconnected_pin__count'),
         'power_grid_viol': g('design__power_grid_violation__count'), 'wire_um': g('route__wirelength'),
         'power_total_W': g('power__total'), 'power_internal_W': g('power__internal__total'),
         'power_switching_W': g('power__switching__total'), 'power_leakage_W': g('power__leakage__total'),
         'ir_drop_worst_V': g('design_powergrid__drop__worst')}
    res[run] = r
    print(f"== {run}\nstd-cell {r['stdcell']} um2, utilization {r['utilization']}")
    for c, (a, n) in r['classes'].items(): print(f"  {c:32s} {a:10.1f} ({n})")
    print('  setup ws min', min(r['setup_ws'].values()), 'hold ws min', min(r['hold_ws'].values()))
    for c in CORNERS: print(f"  {c:18s} setup {r['setup_ws'][c]:8.3f} hold {r['hold_ws'][c]:7.3f} slew {r['slew_c'][c]} cap {r['cap_c'][c]} fo {r['fanout_c'][c]}")
    print(f"  slew/cap/fanout {r['slew']}/{r['cap']}/{r['fanout']}; route DRC {r['route_drc']}, Magic DRC {r['magic_drc']}, "
          f"KLayout DRC (in-flow) {r['klayout_drc']}, illegal overlap {r['illegal_overlap']}, LVS {r['lvs_errors']}, "
          f"antenna nets/pins {r['antenna_nets']}/{r['antenna_pins']}, disconnected pins {r['disconnected_pins']} "
          f"(critical {r['critical_disconnected']}), PG violations {r['power_grid_viol']}, wire {r['wire_um']} um, "
          f"power {r['power_total_W']} W, IR drop {r['ir_drop_worst_V']} V")
if out: json.dump(res, open(out, 'w'), indent=1)
