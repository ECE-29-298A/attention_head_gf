#!/usr/bin/env python3
"""A6 of acceptance.txt: instance-level comparison of two hardens' final netlists, with the area accounted for.

  - the synthesized netlists (06-yosys-synthesis) are compared byte for byte (same synthesis => same yosys names);
  - yosys instances (_NNNN_) are matched by name: resized (other master), removed, added;
  - every other instance is grouped by origin (repair buffers fanout*/load_slew*/wire*/max_length*/split*/rebuffer*,
    hold*, clock tree clkbuf_*/clkload*, ties, tap/endcap, fill/decap) and reported by class and master;
  - area = liberty area; the per-class sums are reconciled with final/metrics.json design__instance__area__stdcell
    (stdcell = everything except the fill class fill_*/fillcap_*), for each run and for the difference.
usage: netlist_diff.py <ref_run_dir> <cand_run_dir> [--json out.json]
Exit 0 = the area reconciliation holds for both runs (the diff itself is information, not a verdict), 1 = it does not.
"""
import argparse, collections, hashlib, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib

PFX = 'gf180mcu_fd_sc_mcu7t5v0__'
TOOLS = os.path.dirname(os.path.abspath(__file__))


def origin(name, cell):
    short = cell.replace(PFX, '')
    base = re.sub(r'_\d+$', '', short)
    if base in ('fill', 'fillcap'):
        return 'fill/decap (not stdcell area)'
    if base == 'filltie':
        return 'tap'
    if base == 'endcap':
        return 'endcap'
    if re.match(r'^_\d+_$', name):
        return 'yosys'
    for p, o in (('fanout', 'repair:fanout'), ('load_slew', 'repair:load_slew'), ('wire', 'repair:wire'),
                 ('max_length', 'repair:max_length'), ('split', 'repair:split'), ('rebuffer', 'repair:rebuffer'),
                 ('hold', 'hold'), ('clkbuf_', 'clock tree'), ('clkload', 'clock tree'), ('delaybuf', 'clock tree')):
        if name.startswith(p):
            return o
    if base in ('tieh', 'tiel'):
        return 'tie'
    return 'other'


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest() if os.path.exists(p) else None


def load(run):
    r = json.load(open(os.path.join(run, 'resolved.json')))
    top = r['DESIGN_NAME']
    insts, _, _ = wvlib.read_netlist(os.path.join(run, 'final', 'nl', f'{top}.nl.v'))
    lib = wvlib.read_liberty(next(iter(r['LIB'].values()))[0], cache_dir=os.path.join(TOOLS, '.cache'))
    m = json.load(open(os.path.join(run, 'final', 'metrics.json')))
    syn = sha(os.path.join(run, '06-yosys-synthesis', f'{top}.nl.v'))
    return dict(insts={k: v[0] for k, v in insts.items()}, lib=lib, metrics=m, synth_sha=syn)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('ref'); ap.add_argument('cand'); ap.add_argument('--json')
    a = ap.parse_args()
    A, B = load(os.path.abspath(a.ref)), load(os.path.abspath(a.cand))
    lib = A['lib']
    out = {'synth_identical': A['synth_sha'] == B['synth_sha'] and A['synth_sha'] is not None}
    ok = True
    for tag, X in (('ref', A), ('cand', B)):
        by = collections.defaultdict(lambda: [0, 0.0])
        for n, c in X['insts'].items():
            o = origin(n, c); by[o][0] += 1; by[o][1] += lib[c]['area']
        std = sum(v[1] for k, v in by.items() if not k.startswith('fill'))
        met = X['metrics']['design__instance__area__stdcell']
        out[f'{tag}_by_origin'] = {k: [v[0], round(v[1], 4)] for k, v in sorted(by.items())}
        out[f'{tag}_stdcell_area_from_netlist'] = round(std, 4)
        out[f'{tag}_stdcell_area_metric'] = met
        if abs(std - met) > 0.1:
            ok = False
        print(f'{tag}: stdcell area from the netlist {std:.4f} um2, metrics {met}  '
              f'{"(reconciled)" if abs(std - met) <= 0.1 else "(MISMATCH)"}')
    ya = {n: c for n, c in A['insts'].items() if origin(n, c) == 'yosys'}
    yb = {n: c for n, c in B['insts'].items() if origin(n, c) == 'yosys'}
    resized = sorted((n, ya[n], yb[n], lib[yb[n]]['area'] - lib[ya[n]]['area']) for n in set(ya) & set(yb) if ya[n] != yb[n])
    removed = sorted((n, ya[n], -lib[ya[n]]['area']) for n in set(ya) - set(yb))
    added = sorted((n, yb[n], lib[yb[n]]['area']) for n in set(yb) - set(ya))
    print(f'synthesized netlists identical: {out["synth_identical"]}')
    print(f'yosys instances: {len(ya)} ref, {len(yb)} cand; resized {len(resized)} (net {sum(r[3] for r in resized):+.4f} um2), '
          f'removed {len(removed)} ({sum(r[2] for r in removed):+.4f}), added {len(added)} ({sum(r[2] for r in added):+.4f})')
    for n, c0, c1, d in resized:
        print(f'   resized {n}: {c0.replace(PFX, "")} -> {c1.replace(PFX, "")} {d:+.4f}')
    for n, c, d in removed[:20]:
        print(f'   removed {n}: {c.replace(PFX, "")} {d:+.4f}')
    for n, c, d in added[:20]:
        print(f'   added {n}: {c.replace(PFX, "")} {d:+.4f}')
    # non-yosys instances by origin and master
    def group(X):
        g = collections.Counter()
        for n, c in X['insts'].items():
            o = origin(n, c)
            if o != 'yosys':
                g[(o, c.replace(PFX, ''))] += 1
        return g
    ga, gb = group(A), group(B)
    rows = []
    for k in sorted(set(ga) | set(gb)):
        if ga[k] != gb[k]:
            d = (gb[k] - ga[k]) * lib[PFX + k[1]]['area']
            rows.append((k[0], k[1], ga[k], gb[k], d))
    print('non-yosys instances that changed (origin, master, ref count, cand count, area delta):')
    for o, c, x, y, d in rows:
        print(f'   {o:30s} {c:14s} {x:4d} -> {y:4d}  {d:+.4f}')
    std_delta = out['cand_stdcell_area_from_netlist'] - out['ref_stdcell_area_from_netlist']
    parts = sum(r[3] for r in resized) + sum(r[2] for r in removed) + sum(r[2] for r in added) + \
        sum(d for o, c, x, y, d in rows if not o.startswith('fill'))
    met_delta = B['metrics']['design__instance__area__stdcell'] - A['metrics']['design__instance__area__stdcell']
    print(f'stdcell area delta: metrics {met_delta:+.4f} um2; netlist {std_delta:+.4f}; sum of the listed changes {parts:+.4f}')
    if abs(parts - std_delta) > 0.01 or abs(std_delta - met_delta) > 0.1:
        ok = False
    out.update(resized=resized, removed=removed, added=added, other_changes=rows, area_delta_metric=met_delta,
               area_delta_netlist=std_delta, area_delta_listed=parts, reconciled=ok)
    if a.json:
        json.dump(out, open(a.json, 'w'), indent=1)
    print('RECONCILED' if ok else 'NOT RECONCILED')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
