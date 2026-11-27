#!/usr/bin/env python3
"""Compare signoff RCX wire capacitance with the flow's placement estimate, per net.

usage: calib.py <analysis_dir> [min_routed_um]
Reads <dir>/nets_spef_<corner>.tsv, <dir>/nets_estimate_<corner>.tsv (net_report.tcl, NR_ALL=1) and
<dir>/def_wires.json (def_wires.py). For every driven signal net with routed length >= min_routed_um
(default 20) prints the distribution of
  c_um   = RCX wire cap / routed length      (pF/um)
  ratio  = RCX wire cap / estimated wire cap (placement Steiner estimate on the same placement)
  detour = routed length / pin HPWL
and writes <dir>/calib.json.
"""
import csv
import json
import os
import statistics as st
import sys

d = sys.argv[1]
minlen = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
wires = json.load(open(os.path.join(d, 'def_wires.json')))


def load(p):
    with open(p) as f:
        return {r['net']: r for r in csv.DictReader(f, delimiter='\t')}


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


out = {}
for corner in ['max_ss_125C_3v00', 'nom_ss_125C_3v00', 'min_ss_125C_3v00']:
    sp = load(os.path.join(d, f'nets_spef_{corner}.tsv'))
    es = load(os.path.join(d, f'nets_estimate_{corner}.tsv'))
    cum, ratio, det, tot_c, tot_l, tot_e = [], [], [], 0.0, 0.0, 0.0
    for n, r in sp.items():
        if not r['driver'] or r['driver'].startswith('PORT:') or not r['wire_cap']:
            continue
        w = wires.get(n)
        if not w:
            continue
        L = w['routed_um']
        if L < minlen:
            continue
        c = float(r['wire_cap'])
        e = float(es[n]['wire_cap']) if n in es and es[n]['wire_cap'] else None
        cum.append(c / L)
        tot_c += c
        tot_l += L
        if e and e > 0:
            ratio.append(c / e)
            tot_e += e
        h = float(r['hpwl_um'])
        if h > 0:
            det.append(L / h)
    out[corner] = {
        'nets': len(cum), 'min_routed_um': minlen,
        'c_per_um_pF': {'p10': q(cum, .1), 'p50': q(cum, .5), 'p90': q(cum, .9), 'aggregate': tot_c / tot_l},
        'rcx_over_estimate': {'p10': q(ratio, .1), 'p50': q(ratio, .5), 'p90': q(ratio, .9),
                              'aggregate': tot_c / tot_e if tot_e else None},
        'routed_over_hpwl': {'p10': q(det, .1), 'p50': q(det, .5), 'p90': q(det, .9)},
    }
    print(corner, json.dumps(out[corner]))
json.dump(out, open(os.path.join(d, 'calib.json'), 'w'), indent=1)
