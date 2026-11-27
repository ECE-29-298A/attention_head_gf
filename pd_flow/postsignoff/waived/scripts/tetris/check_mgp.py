#!/usr/bin/env python3
"""Checks of one frozen-placement harden handed off through the stock Odb.ManualGlobalPlacement step.

usage: check_mgp.py <placement_dir> <run_dir> <out.json>

  1. handoff input: the run's RepairDesignPostGPL DEF has the hash the placement was generated from (a stale
     placement fails); every placement name resolves in that DEF (the step itself exits 1 otherwise);
  2. landed: in the ManualGlobalPlacement output DEF every placed instance is at its position and orientation,
     PLACED, with its step-32 master (the input took effect);
  3. what the tool did afterwards, per later placement-changing step (DPL, CTS, post-CTS and post-GRT repair):
     instances moved (count, max and total displacement), flipped, resized, added;
  4. legality of the final DEF: no overlap (LEF widths), every instance on the site grid of its row.
Exit status 0 only if 1, 2 and 4 hold. (3 is reported: the tool may legalize after the handoff, as it does in
the reference flow.)"""
import sys, os, json, glob, hashlib, collections
REPO = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf'
sys.path.insert(0, os.path.join(REPO, 'pd_flow', 'chip_partition_b', 'tools'))
from pdlib import read_def, lef_sizes  # noqa: E402

pdir, run, outp = sys.argv[1:4]
P = json.load(open(os.path.join(pdir, 'placement.json')))['cells']
MGP = json.load(open(os.path.join(pdir, 'manual_global_placements.json')))
rep = json.load(open(os.path.join(pdir, 'freeze_report.json')))
L = lef_sizes()
out = {'placement_dir': os.path.abspath(pdir), 'run': run, 'placed': len(MGP)}
steps = sorted((d for d in glob.glob(os.path.join(run, '[0-9]*-*')) if os.path.isdir(d)),
               key=lambda p: int(os.path.basename(p).split('-')[0]))
num = lambda d: int(os.path.basename(d).split('-')[0])
s32 = [d for d in steps if d.endswith('-openroad-repairdesignpostgpl')]
assert len(s32) == 1, s32
s32def = glob.glob(os.path.join(s32[0], '*.def'))[0]
h = hashlib.sha256(open(s32def, 'rb').read()).hexdigest()[:16]
out.update(s32_sha16=h, s32_expected=rep['s32_def_sha16'], s32_match=h == rep['s32_def_sha16'])
S = read_def(s32def)['comps']
out['unresolved'] = sorted(n for n in MGP if n not in S)
out['s32_not_placed'] = sorted(n for n, c in S.items() if c['status'] != 'FIXED' and n not in MGP)
mg = [d for d in steps if d.endswith('-odb-manualglobalplacement')]
assert len(mg) == 1, mg
mgdef = glob.glob(os.path.join(mg[0], '*.def'))
assert mgdef, 'ManualGlobalPlacement wrote no DEF (skipped?)'
M = read_def(mgdef[0])['comps']
bad = []
for n, v in MGP.items():
    c = M.get(n)
    if (c is None or c['status'] != 'PLACED' or c['orient'] != v['orientation'] or abs(c['x'] - v['location'][0]) > 1e-4
            or abs(c['y'] - v['location'][1]) > 1e-4 or c['master'] != P[n]['master']):
        bad.append((n, None if c is None else [c['status'], c['x'], c['y'], c['orient'], c['master']]))
out['landed'] = not bad; out['not_landed'] = bad[:10]; out['not_landed_count'] = len(bad)

prev = M; per = []
for d in steps:
    if num(d) <= num(mg[0]): continue
    f = glob.glob(os.path.join(d, '*.def'))
    if not f: continue
    D = read_def(f[0])['comps']
    mv = [(n, abs(D[n]['x'] - prev[n]['x']) + abs(D[n]['y'] - prev[n]['y'])) for n in prev if n in D and prev[n]['x'] is not None
          and (abs(D[n]['x'] - prev[n]['x']) > 1e-4 or abs(D[n]['y'] - prev[n]['y']) > 1e-4)]
    fl = [n for n in prev if n in D and D[n]['orient'] != prev[n]['orient']]
    rs = {n: [prev[n]['master'], D[n]['master']] for n in prev if n in D and D[n]['master'] != prev[n]['master']}
    ad = {n: D[n]['master'] for n in D if n not in prev and not D[n]['master'].startswith(('fill', 'endcap'))}
    if mv or fl or rs or ad:
        per.append(dict(step=os.path.basename(d), moved=len(mv), max_um=round(max((x for _, x in mv), default=0), 2),
                        total_um=round(sum(x for _, x in mv), 2), flipped=len(fl), resized=rs, added=dict(collections.Counter(ad.values()))))
    prev = D
out['after_handoff'] = per
fin = glob.glob(os.path.join(run, 'final', 'def', '*.def'))
F = read_def(fin[0]) if fin else None
if F:
    Fc = F['comps']
    drift = [(n, round(abs(Fc[n]['x'] - v['location'][0]) + abs(Fc[n]['y'] - v['location'][1]), 2)) for n, v in MGP.items()
             if n in Fc and (abs(Fc[n]['x'] - v['location'][0]) > 1e-4 or abs(Fc[n]['y'] - v['location'][1]) > 1e-4)]
    out['final_vs_handoff'] = dict(moved=len(drift), max_um=max((x for _, x in drift), default=0),
                                   total_um=round(sum(x for _, x in drift), 2),
                                   flipped=sum(1 for n, v in MGP.items() if n in Fc and Fc[n]['orient'] != v['orientation']),
                                   resized={n: [P[n]['master'], Fc[n]['master']] for n in MGP if n in Fc and Fc[n]['master'] != P[n]['master']})
    rows = sorted(F['rows'], key=lambda r: r['y']); X0, Y0, SITE = rows[0]['x'], rows[0]['y'], rows[0]['step']
    ROWH = rows[1]['y'] - rows[0]['y']; occ = collections.defaultdict(dict); ov = []; og = []
    for n, c in Fc.items():
        if c['x'] is None: continue
        r = round((c['y'] - Y0) / ROWH); s = (c['x'] - X0) / SITE
        if abs(s - round(s)) > 1e-6 or abs(Y0 + r * ROWH - c['y']) > 1e-6: og.append(n); continue
        s = int(round(s))
        for k in range(s, s + int(round(L[c['master']][0] / SITE))):
            if k in occ[r]: ov.append((n, occ[r][k])); break
            occ[r][k] = n
    out['final_overlaps'] = ov[:20]; out['final_overlap_count'] = len(ov); out['final_offgrid'] = og[:20]
else:
    out['final_overlap_count'] = None; out['final_offgrid'] = None
out['PASS'] = bool(out['s32_match'] and not out['unresolved'] and not out['s32_not_placed'] and out['landed']
                   and F is not None and not out['final_overlap_count'] and not out['final_offgrid'])
json.dump(out, open(outp, 'w'), indent=1)
fv = out.get('final_vs_handoff', {})
print(f"check_mgp: s32 match {out['s32_match']}, unresolved {len(out['unresolved'])}, unplaced {len(out['s32_not_placed'])}, "
      f"landed {out['landed']} ({out['not_landed_count']} off), after handoff: "
      + '; '.join(f"{p['step']} mv {p['moved']} (max {p['max_um']}) fl {p['flipped']} rs {len(p['resized'])} add {p['added']}" for p in per)
      + f" | final vs handoff moved {fv.get('moved')} max {fv.get('max_um')} flipped {fv.get('flipped')} resized {len(fv.get('resized', {}))}"
      f", overlaps {out['final_overlap_count']} -> {'PASS' if out['PASS'] else 'FAIL'}")
sys.exit(0 if out['PASS'] else 1)
