#!/usr/bin/env python3
"""Area reconciliation of a harden against the reference, by the step that made each change.
usage: area_recon.py <ref_run> <cand_run> [set_load_sdc]
Std-cell area = sum of LEF areas (pdlib), fill/endcap/tap excluded, at: step 32 (RepairDesignPostGPL), step 35 (CTS),
the post-GRT repair step if present, and final. For final it lists: drivers resized (split into drivers of set_load
nets and others), instances added and removed (by master), and the sum, which must equal final/metrics.json's
design__instance__area__stdcell difference to 0.1 um2 (the metric is rounded to 0.1)."""
import sys, os, glob, json, re, collections
sys.path.insert(0, '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/chip_partition_b/tools')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pdlib import read_def, lef_sizes  # noqa
from defnets import nets  # noqa
L = lef_sizes(); ar = lambda m: L[m][0] * L[m][1]
skip = lambda m: m.startswith(('fill', 'endcap', 'tap'))
ref, cand = sys.argv[1], sys.argv[2]
sdc = sys.argv[3] if len(sys.argv) > 3 else None
def step(run, pat):
    f = glob.glob(os.path.join(run, pat, '*.def')); return f[0] if f else None
def tot(C): return sum(ar(c['master']) for c in C.values() if not skip(c['master']))
out = {}
for lab, pat in (('step32', '32-*repairdesignpostgpl'), ('cts', '*-openroad-cts'), ('postgrt', '*-openroad-repairdesignpostgrt'), ('final', '../final/def')):
    a = step(ref, pat) if lab != 'final' else glob.glob(os.path.join(ref, 'final/def/*.def'))[0]
    b = step(cand, pat) if lab != 'final' else glob.glob(os.path.join(cand, 'final/def/*.def'))[0]
    if b is None: out[lab] = None; continue
    if a is None: a = out_prev_a
    out[lab] = round(tot(read_def(b)['comps']) - tot(read_def(a)['comps']), 2); out_prev_a = a
print('std-cell area delta at each step (cumulative):', out)
fa = glob.glob(os.path.join(ref, 'final/def/*.def'))[0]; fb = glob.glob(os.path.join(cand, 'final/def/*.def'))[0]
A = read_def(fa)['comps']; B = read_def(fb)['comps']
sl_nets = set()
if sdc:
    for l in open(sdc):
        m = re.match(r'set_load [0-9.]+ \[get_nets \{(.+)\}\]', l.strip())
        if m: sl_nets.add(m.group(1).replace('\\', ''))
NB = nets(fb); drv = {}
for n, pins in NB.items():
    for i, p in pins:
        if p in ('Z', 'ZN', 'Q', 'X', 'Y', 'CO', 'S') and i != 'PIN': drv.setdefault(i, set()).add(n)
res_sl, res_other, added, removed = [], [], collections.Counter(), collections.Counter()
for n, c in B.items():
    if skip(c['master']): continue
    if n in A and not skip(A[n]['master']):
        if A[n]['master'] != c['master']:
            d = ar(c['master']) - ar(A[n]['master'])
            (res_sl if drv.get(n, set()) & sl_nets else res_other).append((n, A[n]['master'], c['master'], round(d, 2)))
    else:
        added[c['master']] += 1
for n, c in A.items():
    if skip(c['master']): continue
    if n not in B: removed[c['master']] += 1
s = lambda lst: round(sum(x[3] for x in lst), 2)
add_a = round(sum(ar(m) * k for m, k in added.items()), 2); rem_a = round(sum(ar(m) * k for m, k in removed.items()), 2)
print(f'resized drivers of set_load nets: {len(res_sl)}, {s(res_sl):+.2f} um2 (up {sum(1 for x in res_sl if x[3] > 0)}, down {sum(1 for x in res_sl if x[3] < 0)})')
print(f'resized other cells: {len(res_other)}, {s(res_other):+.2f} um2: ' + ', '.join(f'{x[0]} {x[1]}->{x[2]}' for x in res_other))
print(f'added {sum(added.values())} instances {add_a:+.2f} um2: {dict(added)}')
print(f'removed {sum(removed.values())} instances {-rem_a:+.2f} um2: {dict(removed)}')
total = round(s(res_sl) + s(res_other) + add_a - rem_a, 2)
mA = json.load(open(os.path.join(ref, 'final/metrics.json')))['design__instance__area__stdcell']
mB = json.load(open(os.path.join(cand, 'final/metrics.json')))['design__instance__area__stdcell']
print(f'sum {total:+.2f} um2; metrics design__instance__area__stdcell {mB - mA:+.2f} um2 -> {"reconciled" if abs(total - (mB - mA)) <= 0.1 else "NOT reconciled"}')
