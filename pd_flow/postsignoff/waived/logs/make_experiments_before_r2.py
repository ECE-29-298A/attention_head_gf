#!/usr/bin/env python3
"""Write plan/experiments.csv from trials/*/summary.json (collect.py) and trials/descriptions.json.
usage: make_experiments.py [order...]   (default: all trials with a summary, reference first)
All numbers are measured: they are read from each run's final/metrics.json (or the last step's state if the harden
stopped early; column metrics_source says which)."""
import csv, json, os, sys
W = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived'
desc = json.load(open(f'{W}/trials/descriptions.json'))
tags = sys.argv[1:] or ['ref_17808ff'] + sorted(t for t in os.listdir(f'{W}/trials') if t != 'ref_17808ff' and os.path.exists(f'{W}/trials/{t}/summary.json'))
ref = json.load(open(f'{W}/trials/ref_17808ff/summary.json'))
F = ['trial', 'change_vs_HEAD', 'purpose', 'harden_rc', 'metrics_source', 'area_stdcell_um2', 'delta_area_um2',
     'slew_vio_max_ss', 'slew_vio_nom_ss', 'slew_vio_min_ss', 'slew_vio_tt_ff_corners', 'cap_vio', 'fanout_vio',
     'setup_ws_min_ns', 'hold_ws_min_ns', 'route_drc', 'magic_drc', 'klayout_drc', 'illegal_overlap', 'lvs_errors',
     'antenna_nets', 'antenna_pins', 'wirelength_um', 'rsz0065_warnings', 'run_dir', 'final_nl_sha256_16']
rows = []
for t in tags:
    p = f'{W}/trials/{t}/summary.json'
    if not os.path.exists(p):
        continue
    d = json.load(open(p))
    rc = open(f'{W}/trials/{t}/rc').read().strip() if os.path.exists(f'{W}/trials/{t}/rc') else ('0 (reference)' if t == 'ref_17808ff' else '')
    s = d.get('slew', {})
    other = sum(v or 0 for k, v in s.items() if k != 'overall' and '_ss_' not in k)
    g = lambda k: d.get(k, '')
    rows.append({'trial': t, 'change_vs_HEAD': desc.get(t, ['', ''])[0], 'purpose': desc.get(t, ['', ''])[1],
                 'harden_rc': rc, 'metrics_source': g('metrics_source'), 'area_stdcell_um2': g('area_stdcell'),
                 'delta_area_um2': round(d['area_stdcell'] - ref['area_stdcell'], 1) if d.get('area_stdcell') else '',
                 'slew_vio_max_ss': s.get('max_ss_125C_3v00'), 'slew_vio_nom_ss': s.get('nom_ss_125C_3v00'),
                 'slew_vio_min_ss': s.get('min_ss_125C_3v00'), 'slew_vio_tt_ff_corners': other,
                 'cap_vio': d.get('cap', {}).get('overall'), 'fanout_vio': d.get('fanout', {}).get('overall'),
                 'setup_ws_min_ns': round(d['setup_ws_min'], 3) if d.get('setup_ws_min') is not None else '',
                 'hold_ws_min_ns': round(d['hold_ws_min'], 4) if d.get('hold_ws_min') is not None else '',
                 'route_drc': g('route__drc_errors'), 'magic_drc': g('magic__drc_error__count'),
                 'klayout_drc': g('klayout__drc_error__count'), 'illegal_overlap': g('magic__illegal_overlap__count'),
                 'lvs_errors': g('design__lvs_error__count'), 'antenna_nets': g('antenna__violating__nets'),
                 'antenna_pins': g('antenna__violating__pins'), 'wirelength_um': g('route__wirelength'),
                 'rsz0065_warnings': g('flow__warnings__count:RSZ-0065'), 'run_dir': g('run_dir'),
                 'final_nl_sha256_16': (g('final_nl_sha256') or '')[:16]})
with open(f'{W}/plan/experiments.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=F); w.writeheader(); w.writerows(rows)
for r in rows:
    print('%-14s rc=%-3s %9s %+8s  slew %s/%s/%s cap %s fo %s setup %s hold %s drc %s/%s/%s lvs %s ant %s' % (
        r['trial'], str(r['harden_rc'])[:3], r['area_stdcell_um2'], r['delta_area_um2'], r['slew_vio_max_ss'], r['slew_vio_nom_ss'],
        r['slew_vio_min_ss'], r['cap_vio'], r['fanout_vio'], r['setup_ws_min_ns'], r['hold_ws_min_ns'], r['route_drc'],
        r['magic_drc'], r['klayout_drc'], r['lvs_errors'], r['antenna_nets']))
