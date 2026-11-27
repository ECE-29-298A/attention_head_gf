#!/usr/bin/env python3
"""Grow a set_load spec with the nets of a finished trial that violate (or come close to) the slew limit.

usage: grow_spec.py <base spec.json> <analysis dir of the trial> <out spec.json> [band_ns] [note]
  Every net of <analysis dir>/nets_spef_<corner>.tsv (net_report.tcl NR_ALL=1, signoff RCX) whose worst pin slew is
  > band_ns (default: the limit itself, i.e. only violators) at any of the three ss corners is added with load =
  its RCX wire cap at max_ss in that trial. Nets already in the base spec keep their value unless the trial's
  max_ss wire cap is larger (then the larger value is used: the net still needs at least that).
Prints what was added or raised.
"""
import csv
import json
import os
import sys

base = json.load(open(sys.argv[1]))
ad, out = sys.argv[2], sys.argv[3]
band = float(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] else None
note = sys.argv[5] if len(sys.argv) > 5 else ''
nets = dict(base['nets'])
rows = {c: {r['net']: r for r in csv.DictReader(open(os.path.join(ad, f'nets_spef_{c}_ss_125C_3v00.tsv')), delimiter='\t')}
        for c in ('max', 'nom', 'min')}
lim = float(next(iter(rows['max'].values()))['limit'])
thr = band if band is not None else lim
cand = set()
for c in rows:
    for n, r in rows[c].items():
        if (float(r['worst_slew']) > thr) or int(r['n_vio_pins']) > 0:
            cand.add(n)
added, raised = [], []
for n in sorted(cand):
    r = rows['max'][n]
    if not r['wire_cap'] or not r['driver'] or r['driver'].startswith('PORT:'):
        continue
    w = float(r['wire_cap'])
    if n not in nets:
        nets[n] = w
        added.append((n, r['driver_cell'].replace('gf180mcu_fd_sc_mcu7t5v0__', ''), float(r['worst_slew']), w))
    elif w > nets[n]:
        raised.append((n, nets[n], w))
        nets[n] = w
json.dump({'nets': nets, 'note': note or base.get('note', '')}, open(out, 'w'), indent=1)
print(f'threshold {thr} ns: {len(added)} added, {len(raised)} raised, total {len(nets)} nets')
for a in added:
    print('  + %-24s %-10s worst %.3f  load %.6f' % a)
for a in raised:
    print('  ^ %-24s %.6f -> %.6f' % a)
