#!/usr/bin/env python3
"""Scrape one LibreLane run (…/runs/wokwi) into a JSON summary on stdout.

usage: collect.py <run_dir> [tag]

Uses final/metrics.json when the flow finished; otherwise the metrics of the newest step's state_out.json
(a run that a checker failed has no final/), and says so in "metrics_source".
"""
import glob
import hashlib
import json
import os
import sys

run = sys.argv[1]
tag = sys.argv[2] if len(sys.argv) > 2 else os.path.basename(os.path.dirname(os.path.dirname(run)))
CORNERS = ['nom_tt_025C_3v30', 'nom_ss_125C_3v00', 'nom_ff_n40C_3v60', 'min_tt_025C_3v30', 'min_ss_125C_3v00',
           'min_ff_n40C_3v60', 'max_tt_025C_3v30', 'max_ss_125C_3v00', 'max_ff_n40C_3v60']
CLASSES = ['sequential_cell', 'multi_input_combinational_cell', 'inverter', 'buffer', 'timing_repair_buffer',
           'clock_buffer', 'clock_inverter', 'tap_cell', 'endcap_cell', 'tie_cell']


def sha(p):
    try:
        return hashlib.sha256(open(p, 'rb').read()).hexdigest()
    except OSError:
        return None


src = os.path.join(run, 'final', 'metrics.json')
if os.path.exists(src):
    m = json.load(open(src))
    msrc = 'final/metrics.json'
else:
    steps = sorted(d for d in glob.glob(os.path.join(run, '[0-9]*-*')) if os.path.exists(os.path.join(d, 'state_out.json')))
    m = json.load(open(os.path.join(steps[-1], 'state_out.json')))['metrics'] if steps else {}
    msrc = (os.path.relpath(steps[-1], run) + '/state_out.json') if steps else 'none'


def g(k):
    return m.get(k)


out = {'tag': tag, 'run_dir': run, 'metrics_source': msrc}
out['area_stdcell'] = g('design__instance__area__stdcell')
out['count_stdcell'] = g('design__instance__count__stdcell')
out['area_by_class'] = {c: g(f'design__instance__area__class:{c}') for c in CLASSES}
out['count_by_class'] = {c: g(f'design__instance__count__class:{c}') for c in CLASSES}
out['slew'] = {c: g(f'design__max_slew_violation__count__corner:{c}') for c in CORNERS}
out['slew']['overall'] = g('design__max_slew_violation__count')
out['cap'] = {c: g(f'design__max_cap_violation__count__corner:{c}') for c in CORNERS}
out['cap']['overall'] = g('design__max_cap_violation__count')
out['fanout'] = {c: g(f'design__max_fanout_violation__count__corner:{c}') for c in CORNERS}
out['fanout']['overall'] = g('design__max_fanout_violation__count')
su = {c: g(f'timing__setup__ws__corner:{c}') for c in CORNERS}
ho = {c: g(f'timing__hold__ws__corner:{c}') for c in CORNERS}
out['setup_ws'] = su
out['hold_ws'] = ho
nums = lambda d: [v for v in d.values() if isinstance(v, (int, float))]
out['setup_ws_min'] = min(nums(su)) if nums(su) else None
out['hold_ws_min'] = min(nums(ho)) if nums(ho) else None
out['setup_vio'] = g('timing__setup_vio__count')
out['hold_vio'] = g('timing__hold_vio__count')
for k in ['route__drc_errors', 'magic__drc_error__count', 'klayout__drc_error__count', 'magic__illegal_overlap__count',
          'design__lvs_error__count', 'antenna__violating__nets', 'antenna__violating__pins',
          'route__antenna_violation__count', 'route__wirelength', 'design__instance__utilization',
          'flow__warnings__count:RSZ-0065', 'design__disconnected_pin__count', 'design__critical_disconnected_pin__count',
          'design__instance__count__setup_buffer', 'design__instance__count__hold_buffer', 'antenna_diodes_count',
          'power__total']:
    out[k] = g(k)
syn = glob.glob(os.path.join(run, '*-yosys-synthesis', '*.nl.v'))
out['synth_nl_sha256'] = sha(syn[0]) if syn else None
out['final_nl_sha256'] = sha(os.path.join(run, 'final', 'nl', 'tt_um_attention_head_gf.nl.v'))
out['final_def_sha256'] = sha(os.path.join(run, 'final', 'def', 'tt_um_attention_head_gf.def'))
errlog = os.path.join(run, 'error.log')
out['error_log'] = open(errlog).read().strip()[-2000:] if os.path.exists(errlog) else None
print(json.dumps(out, indent=1))
