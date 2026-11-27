#!/usr/bin/env python3
"""Checks of one frozen-placement (r32) harden against the placement that generated its cfg.

usage: check_frozen.py <placement_dir> <run_dir> <out.json>

  1. handoff input: the run's own RepairDesignPostGPL DEF has the hash the cfg was generated from (a stale cfg
     fails), and every cfg instance name resolves in that DEF (the ManualMacroPlacement name check, offline);
  2. held: in every DEF from the substituted ManualMacroPlacement step to final, every cfg instance is present,
     FIXED, at its cfg position and orientation, with its cfg master (a resize after 32 is reported by name);
  3. legality of the final DEF: no two instances overlap (LEF widths), every instance on a row's site grid;
  4. what the flow added after the handoff (CTS, hold, post-GRT buffers): name, master, position, and whether
     each reference CTS hole was reused.
Exit status 0 only if 1-3 hold."""
import sys, os, json, glob, hashlib, collections
REPO = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf'
sys.path.insert(0, os.path.join(REPO, 'pd_flow', 'chip_partition_b', 'tools'))
from pdlib import read_def, lef_sizes  # noqa: E402

pdir, run, outp = sys.argv[1:4]
P = json.load(open(os.path.join(pdir, 'placement.json')))['cells']
rep = json.load(open(os.path.join(pdir, 'freeze_report.json')))
L = lef_sizes()
out = {'placement_dir': os.path.abspath(pdir), 'run': run, 'cfg_lines': len(P)}

steps = sorted((d for d in glob.glob(os.path.join(run, '[0-9]*-*')) if os.path.isdir(d)),
               key=lambda p: int(os.path.basename(p).split('-')[0]))
s32 = [d for d in steps if d.endswith('-openroad-repairdesignpostgpl')]
assert len(s32) == 1, s32
s32def = glob.glob(os.path.join(s32[0], '*.def'))[0]
h = hashlib.sha256(open(s32def, 'rb').read()).hexdigest()[:16]
out['s32_sha16'] = h; out['s32_expected'] = rep['s32_def_sha16']; out['s32_match'] = h == rep['s32_def_sha16']
S = read_def(s32def)['comps']
unres = sorted(n for n in P if n not in S)
out['cfg_names_unresolved'] = unres
cfgpath = os.path.join(pdir, 'macro_placement.cfg')
cfg_names = [l.split()[0] for l in open(cfgpath) if l.strip()]
out['cfg_file_names'] = len(cfg_names); out['cfg_file_unresolved'] = sorted(n for n in cfg_names if n not in S)
mm = [d for d in steps if d.endswith('-odb-manualmacroplacement')]
assert len(mm) == 1, mm
k0 = int(os.path.basename(mm[0]).split('-')[0])
out['handoff_step'] = os.path.basename(mm[0])
out['steps_before_handoff'] = [os.path.basename(d) for d in steps if int(os.path.basename(d).split('-')[0]) < k0][-3:]


def held(defpath):
    F = read_def(defpath)['comps']; bad = collections.Counter(); ex = []; resized = {}
    for n, p in P.items():
        c = F.get(n); why = None
        if c is None: why = 'missing'
        elif c['status'] != 'FIXED': why = 'status ' + str(c['status'])
        elif c['orient'] != p['orient']: why = 'orient'
        elif abs(c['x'] - p['x']) > 1e-3 or abs(c['y'] - p['y']) > 1e-3:
            why = 'moved'
        elif c['master'] != p['master']:
            resized[n] = [p['master'], c['master']]; why = 'resized'
        if why:
            bad[why] += 1
            if len(ex) < 8: ex.append((n, why))
    return {'ok': not bad, 'violations': dict(bad), 'examples': ex, 'resized': resized, 'instances': len(F)}, F


defs = []
for d in steps:
    if int(os.path.basename(d).split('-')[0]) >= k0:
        defs += sorted(glob.glob(os.path.join(d, '*.def')))
fin = glob.glob(os.path.join(run, 'final', 'def', '*.def'))
defs += fin
res = {}; F = None
for p in defs:
    res[os.path.relpath(p, run)], F = held(p)
out['defs_checked'] = len(res)
out['ALL_HELD'] = bool(res) and all(v['ok'] for v in res.values())
out['first_not_held'] = next(({'def': k, **v} for k, v in res.items() if not v['ok']), None)
out['held_by_step'] = {k: v['ok'] for k, v in res.items()}

# legality of the final DEF
D = read_def(fin[0]) if fin else read_def(defs[-1])
rows = sorted(D['rows'], key=lambda r: r['y']); X0, Y0, SITE = rows[0]['x'], rows[0]['y'], rows[0]['step']
ROWH = rows[1]['y'] - rows[0]['y']
occ = collections.defaultdict(dict); overlaps = []; offgrid = []
for n, c in D['comps'].items():
    if c['x'] is None: continue
    r = round((c['y'] - Y0) / ROWH); s = (c['x'] - X0) / SITE
    if abs(s - round(s)) > 1e-6 or abs(Y0 + r * ROWH - c['y']) > 1e-6:
        offgrid.append(n); continue
    s = int(round(s)); w = int(round(L[c['master']][0] / SITE))
    for k in range(s, s + w):
        if k in occ[r]:
            overlaps.append((n, occ[r][k])); break
        occ[r][k] = n
out['final_overlaps'] = overlaps[:20]; out['final_overlap_count'] = len(overlaps); out['final_offgrid'] = offgrid[:20]

# instances added after the handoff, and the reference CTS holes
added = {n: c for n, c in D['comps'].items() if n not in S and not c['master'].startswith(('fill', 'endcap'))}
ref_holes = rep.get('cts_cells_reserved') or []
R = read_def(glob.glob(os.path.join(os.path.dirname(rep['ref_def']), '*.def'))[0])['comps']
reused = {n: (n in D['comps'] and abs(D['comps'][n]['x'] - R[n]['x']) < 1e-3 and abs(D['comps'][n]['y'] - R[n]['y']) < 1e-3
              and D['comps'][n]['master'] == R[n]['master']) for n in ref_holes}
out['added_after_handoff'] = {n: [c['master'], c['x'], c['y']] for n, c in sorted(added.items())}
out['added_masters'] = dict(collections.Counter(c['master'] for c in added.values()))
out['cts_holes_reused_same_master'] = sum(reused.values()); out['cts_holes'] = len(ref_holes)
out['cts_holes_not_reused'] = sorted(n for n, v in reused.items() if not v)
out['PASS'] = out['s32_match'] and not unres and not out['cfg_file_unresolved'] and out['ALL_HELD'] and not overlaps and not offgrid
json.dump(out, open(outp, 'w'), indent=1)
print(f"check_frozen: s32 match {out['s32_match']}, unresolved {len(unres)}, held {out['ALL_HELD']} over {len(res)} DEFs"
      f"{'' if out['ALL_HELD'] else ' first ' + str(out['first_not_held']['def']) + ' ' + str(out['first_not_held']['violations'])}, "
      f"overlaps {len(overlaps)}, offgrid {len(offgrid)}, added {out['added_masters']}, CTS holes reused "
      f"{out['cts_holes_reused_same_master']}/{len(ref_holes)} -> {'PASS' if out['PASS'] else 'FAIL'}")
sys.exit(0 if out['PASS'] else 1)
