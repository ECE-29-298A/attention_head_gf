#!/usr/bin/env python3
"""Write plan/violations_<corner>.csv: one row per net with a max-slew violation at signoff.

usage: make_violations_csv.py <analysis_dir> <out_dir> [run_dir]
Inputs (all from the same run):
  <analysis_dir>/nets_spef_<corner>.tsv      net_report.tcl with the signoff RCX SPEF (NR_ALL=1)
  <analysis_dir>/nets_estimate_<corner>.tsv  net_report.tcl with the flow's placement estimate on the same placement
  <analysis_dir>/def_wires.json              routed length per net and layer (def_wires.py on final/def)
Units: ns, pF, um. A violating pin is any driver or load pin of the net whose max slew exceeds the limit.

Cause classification (measured quantities only; the first matching rule is the primary cause, the others are
listed as secondary):
  long-wire         wire share of the total net capacitance >= 0.50, or routed length >= 100 um
  high-fanout       >= 8 load pins and pin share >= 0.50
  weak-driver       a drive-strength-1 cell (or dffq_1) whose own output pin violates while the net is neither
                    long-wire nor high-fanout by the rules above
  slow-input        (secondary only) the driver's worst input slew >= 2.5 ns: the slow input transition is
                    passed on and adds to the output slew
  wire-rc           (secondary only) worst load-pin slew exceeds the driver-pin slew by >= 0.05 ns
  near-limit        (secondary only) worst slew within 0.10 ns of the limit
  estimate-blind    (secondary, every row where true) the flow's own estimate on the same placement is below the
                    limit, so post-GPL repair_design never saw the violation
Derived columns (whatif.tcl on the same ODB and RCX SPEF, all listed nets changed at once; not a flow result):
  derived_slew_without_wire_ns  worst pin slew of the net with its wire removed (pins only): below the limit means
                                the net's own pins do not overload the driver; the wire is what breaks it
  derived_next_drive_cell / derived_slew_next_drive_ns  the driver one drive step up (_1->_2, _2->_4) and the
                                net's worst pin slew with it, on the same routing
"""
import csv
import json
import os
import re
import sys

ad, od = sys.argv[1], sys.argv[2]
run = sys.argv[3] if len(sys.argv) > 3 else ''
wires = json.load(open(os.path.join(ad, 'def_wires.json')))


def load(p):
    with open(p) as f:
        return {r['net']: r for r in csv.DictReader(f, delimiter='\t')}


def drive(cell):
    m = re.search(r'_(\d+)$', cell or '')
    return int(m.group(1)) if m else None


FIELDS = ['corner', 'net', 'driver_instance', 'driver_cell', 'driver_pin', 'n_loads', 'loads', 'driver_slew_ns',
          'worst_slew_ns', 'worst_pin', 'limit_ns', 'excess_ns', 'n_violating_pins', 'violating_pins',
          'total_cap_pF', 'pin_cap_pF', 'wire_cap_pF', 'wire_share', 'routed_length_um', 'routed_by_layer_um',
          'hpwl_um', 'est_worst_slew_ns', 'est_total_cap_pF', 'rcx_over_est_total_cap', 'driver_max_input_slew_ns',
          'driver_input_slews_ns', 'driver_xy_um', 'pins_bbox_um', 'cause_primary', 'cause_secondary',
          'derived_slew_without_wire_ns', 'derived_next_drive_cell', 'derived_slew_next_drive_ns']
summary = {}
for corner in ['max_ss_125C_3v00', 'nom_ss_125C_3v00', 'min_ss_125C_3v00']:
    sp = load(os.path.join(ad, f'nets_spef_{corner}.tsv'))
    es = load(os.path.join(ad, f'nets_estimate_{corner}.tsv'))
    wp = os.path.join(ad, f'whatif_{corner}.tsv')
    wi = load(wp) if os.path.exists(wp) else {}
    rows = []
    for n, r in sp.items():
        if int(r['n_vio_pins']) == 0:
            continue
        e = es.get(n, {})
        tc, pc, wc = float(r['total_cap']), float(r['pin_cap']), float(r['wire_cap'])
        share = wc / tc if tc else 0.0
        L = wires.get(n, {}).get('routed_um', 0.0)
        nl = int(r['n_loads'])
        lim = float(r['limit'])
        worst, dsl = float(r['worst_slew']), float(r['drv_slew'])
        inslew = float(r['drv_max_in_slew'] or 0)
        est = float(e['worst_slew']) if e.get('worst_slew') else None
        etc = float(e['total_cap']) if e.get('total_cap') else None
        causes = []
        if share >= 0.5 or L >= 100:
            causes.append('long-wire')
        if nl >= 8 and (pc / tc if tc else 0) >= 0.5:
            causes.append('high-fanout')
        drv_vio = r['driver'] and (f"{r['driver']}/{r['driver_pin']}" in r['vio_pins'].split())
        if not causes and drv_vio and (drive(r['driver_cell']) == 1):
            causes.append('weak-driver')
        if not causes:
            causes.append('weak-driver' if drv_vio else 'wire-rc')
        sec = []
        if drive(r['driver_cell']) == 1 and 'weak-driver' not in causes:
            sec.append('drive-1 driver')
        if inslew >= 2.5:
            sec.append('slow-input')
        if worst - dsl >= 0.05:
            sec.append('wire-rc')
        if worst - lim <= 0.10:
            sec.append('near-limit')
        if est is not None and est < lim:
            sec.append('estimate-blind')
        rows.append({
            'corner': corner, 'net': n, 'driver_instance': r['driver'], 'driver_cell': r['driver_cell'],
            'driver_pin': r['driver_pin'], 'n_loads': nl, 'loads': r['loads'], 'driver_slew_ns': f'{dsl:.4f}',
            'worst_slew_ns': f'{worst:.4f}', 'worst_pin': r['worst_pin'], 'limit_ns': f'{lim:.3f}',
            'excess_ns': f'{worst - lim:.4f}', 'n_violating_pins': r['n_vio_pins'], 'violating_pins': r['vio_pins'],
            'total_cap_pF': f'{tc:.6f}', 'pin_cap_pF': f'{pc:.6f}', 'wire_cap_pF': f'{wc:.6f}',
            'wire_share': f'{share:.3f}', 'routed_length_um': f'{L:.2f}',
            'routed_by_layer_um': ' '.join(f'{k}={v:.1f}' for k, v in sorted(wires.get(n, {}).get('per_layer', {}).items()) if v),
            'hpwl_um': r['hpwl_um'], 'est_worst_slew_ns': f'{est:.4f}' if est is not None else '',
            'est_total_cap_pF': f'{etc:.6f}' if etc is not None else '',
            'rcx_over_est_total_cap': f'{tc / etc:.3f}' if etc else '',
            'driver_max_input_slew_ns': f'{inslew:.4f}', 'driver_input_slews_ns': r['drv_in_pins'],
            'driver_xy_um': f"{r['drv_x']},{r['drv_y']}", 'pins_bbox_um': r['bbox'],
            'cause_primary': causes[0], 'cause_secondary': ';'.join(causes[1:] + sec),
            'derived_slew_without_wire_ns': wi.get(n, {}).get('nowire_slew', ''),
            'derived_next_drive_cell': wi.get(n, {}).get('next_cell', ''),
            'derived_slew_next_drive_ns': wi.get(n, {}).get('upsize_slew', '')})
    rows.sort(key=lambda x: -float(x['worst_slew_ns']))
    with open(os.path.join(od, f'violations_{corner}.csv'), 'w', newline='') as f:
        wr = csv.DictWriter(f, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerows(rows)
    cnt = {}
    for x in rows:
        cnt[x['cause_primary']] = cnt.get(x['cause_primary'], 0) + 1
    summary[corner] = {'nets': len(rows), 'violating_pins': sum(int(x['n_violating_pins']) for x in rows),
                       'primary_causes': cnt,
                       'estimate_blind': sum('estimate-blind' in x['cause_secondary'] for x in rows)}
    print(corner, json.dumps(summary[corner]))
json.dump({'run': run, 'summary': summary}, open(os.path.join(od, 'violations_summary.json'), 'w'), indent=1)
