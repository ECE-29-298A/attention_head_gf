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
     'antenna_nets', 'antenna_pins', 'wirelength_um', 'rsz0065_warnings', 'run_dir', 'final_nl_sha256_16',
     'est0026_warnings', 'step32_delta_um2']
# round 2: EST-0026 count (final/metrics.json) and the RepairDesignPostGPL (step 32) std-cell area against the
# reference's step 32 (pdlib LEF areas, fill/endcap/tap excluded); step-32 probes (trials/p_*, no summary.json) are
# listed with their step-32 delta only, every other column 'not run'.
import glob
sys.path.insert(0, '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/chip_partition_b/tools')
from pdlib import read_def, lef_sizes  # noqa: E402
_L = lef_sizes()


def s32_area(defp):
    C = read_def(defp)['comps']
    return sum(_L[c['master']][0] * _L[c['master']][1] for c in C.values() if not c['master'].startswith(('fill', 'endcap', 'tap')))


def s32_def(run):
    f = glob.glob(os.path.join(run, '32-*repairdesignpostgpl', '*.def'))
    return f[0] if f else None


REF_S32 = s32_area(s32_def('/Users/samuelzhang/ttharden/orch_head_17808ff/runs/wokwi'))
if not sys.argv[1:]:
    tags += sorted(t for t in os.listdir(f'{W}/trials') if t.startswith('p') and os.path.exists(f'{W}/trials/{t}/s32_def')
                   and not os.path.exists(f'{W}/trials/{t}/summary.json'))
rows = []
for t in tags:
    p = f'{W}/trials/{t}/summary.json'
    if not os.path.exists(p):
        sp = f'{W}/trials/{t}/s32_def'
        if os.path.exists(sp):
            dp = open(sp).read().strip()
            row = {k: 'not run' for k in F}
            row.update({'trial': t, 'change_vs_HEAD': desc.get(t, ['', ''])[0], 'purpose': desc.get(t, ['', ''])[1],
                        'harden_rc': 'probe to step 32 (rc %s)' % open(f'{W}/trials/{t}/rc').read().strip(),
                        'metrics_source': 'step-32 DEF ' + dp, 'run_dir': os.path.dirname(os.path.dirname(dp)),
                        'step32_delta_um2': round(s32_area(dp) - REF_S32, 2)})
            rows.append(row)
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
    _m = os.path.join(d['run_dir'], 'final', 'metrics.json') if d.get('run_dir') else ''
    rows[-1]['est0026_warnings'] = (json.load(open(_m)).get('flow__warnings__count:EST-0026', 0)
                                    if _m and os.path.exists(_m) else 'not run')
    if rows[-1]['rsz0065_warnings'] in ('', None) and _m and os.path.exists(_m):
        rows[-1]['rsz0065_warnings'] = json.load(open(_m)).get('flow__warnings__count:RSZ-0065', 0)  # absent = 0
    _s = s32_def(d['run_dir']) if d.get('run_dir') else None
    rows[-1]['step32_delta_um2'] = round(s32_area(_s) - REF_S32, 2) if _s else 'not run'
with open(f'{W}/plan/experiments.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=F); w.writeheader(); w.writerows(rows)
for r in rows:
    print('%-14s rc=%-3s %9s %+8s  slew %s/%s/%s cap %s fo %s setup %s hold %s drc %s/%s/%s lvs %s ant %s' % (
        r['trial'], str(r['harden_rc'])[:3], r['area_stdcell_um2'], r['delta_area_um2'], r['slew_vio_max_ss'], r['slew_vio_nom_ss'],
        r['slew_vio_min_ss'], r['cap_vio'], r['fanout_vio'], r['setup_ws_min_ns'], r['hold_ws_min_ns'], r['route_drc'],
        r['magic_drc'], r['klayout_drc'], r['lvs_errors'], r['antenna_nets']))
