#!/usr/bin/env python3
"""A13 (stage 3): the MANUAL_GLOBAL_PLACEMENTS handoff (stock step Odb.ManualGlobalPlacement), checked fail-closed
on a finished run. My own tool; it reads only the run directory, its mirror and the files named on the command line.

usage: check_mgp_handoff.py <run_dir> --pin <sha256 of the canonical dict> [--source FILE ...] [--json out.json]
       check_mgp_handoff.py --probe <input DEF> <output DEF> <dict or config json>   (D2, P1-P3, L1 only)

Canonical dict: one line per entry, sorted by name: "<name> <x_dbu> <y_dbu> <orientation>", with x_dbu = x * 2000
computed exactly in Decimal (the dict must hold no position finer than 1 dbu), joined with "\n"; sha256 of that.

FAIL unless every item below holds:
  D1 the dict in resolved.json, in the step's own config.json and in the mirror's src/config.json (raw text, parsed
     with duplicate-key detection) are identical (canonical form), equal every --source file, and hash to --pin;
  D2 no position is finer than 1 dbu (x * 2000 integral), so the step's int(x * dbu) truncation is exact;
  S1 MANUAL_GLOBAL_PLACEMENTS is non-null in exactly one step config, *-odb-manualglobalplacement, and resolved
     meta has flow = substituting_steps = null;
  S2 that step ran (log present, rc file or state_out present, no "[ERROR]", no "not found");
  P1 the step changes nothing but placement: the instance set and every master are equal in its input DEF (the
     previous step's) and its output DEF; every FIXED instance keeps status, position and orientation;
  P2 completeness both ways: dict names == the set of non-FIXED instances of the input DEF; no dict name is FIXED;
  P3 exactness: every dict instance is PLACED in the output DEF at exactly (x_dbu, y_dbu) and the listed orientation;
  L1 legality of the output DEF: every non-FIXED instance on a row (y = row y), on the site grid of that row, inside
     it, with an orientation the row allows (row N: N/FN; row FS: FS/S), and no two instances overlapping (LEF sizes);
  H1 the next step that writes a DEF is *-openroad-detailedplacement and it moves 0 instances (flips allowed);
Reported (not pass/fail; the review judges them): what every later step does to the handed-off cells (moved,
flipped, resized, added, removed per step), and the final DEF against the dict.
"""
import argparse, glob, hashlib, json, os, re, sys
from decimal import Decimal

DBU = 2000
LEF = ('/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee/gf180mcuD/'
       'libs.ref/gf180mcu_fd_sc_mcu7t5v0/lef/gf180mcu_fd_sc_mcu7t5v0.lef')
TOP = 'tt_um_attention_head_gf'
KEY = 'MANUAL_GLOBAL_PLACEMENTS'


def no_dupes(pairs):
    d = {}
    for k, v in pairs:
        if k in d and k != '//':
            raise ValueError(f'duplicate key {k!r}')
        d[k] = v
    return d


def canon(d):
    lines, bad = [], []
    for n in sorted(d):
        v = d[n]
        x, y = (Decimal(str(c)) for c in v['location'])
        xd, yd = x * DBU, y * DBU
        if xd != xd.to_integral_value() or yd != yd.to_integral_value():
            bad.append(n)
        lines.append(f'{n} {int(xd)} {int(yd)} {v["orientation"]}')
    return '\n'.join(lines), bad


def load_json(p):
    return json.load(open(p), parse_float=Decimal, object_pairs_hook=no_dupes)


def comps(p):
    t = open(p).read()
    units = int(re.search(r'UNITS DISTANCE MICRONS (\d+)', t).group(1))
    assert units == DBU, units
    rows = [(m.group(1), int(m.group(2)), int(m.group(3)), m.group(4), int(m.group(5)), int(m.group(6)), int(m.group(7)))
            for m in re.finditer(r'^ROW (\S+) \S+ (-?\d+) (-?\d+) (\w+) DO (\d+) BY (\d+) STEP (\d+) \d+ ;', t, re.M)]
    sec = t.split('\nCOMPONENTS', 1)[1].split('END COMPONENTS', 1)[0]
    out = {}
    for m in re.finditer(r'^\s+- (\S+) (\S+)(.*?);', sec, re.M | re.S):
        st = re.search(r'\+ (PLACED|FIXED|FIRM|COVER|UNPLACED)(?: \( (-?\d+) (-?\d+) \) (\w+))?', m.group(3))
        out[m.group(1).replace('\\', '')] = (m.group(2), st.group(1) if st else None,
                                              (int(st.group(2)), int(st.group(3))) if st and st.group(2) else None,
                                              st.group(4) if st else None)
    return out, rows


def lef_sizes():
    s = {}
    for m in re.finditer(r'MACRO (\S+).*?SIZE ([\d.]+) BY ([\d.]+)', open(LEF).read(), re.S):
        s[m.group(1)] = (int(round(float(m.group(2)) * DBU)), int(round(float(m.group(3)) * DBU)))
    return s


def step_checks(cin, cout, rows, d):
    """P1-P3 and L1 on the handoff step's input and output DEF components and the dict."""
    fails, info = [], []
    if set(cin) != set(cout):
        fails.append(f'P1 instance sets differ: only in input {sorted(set(cin) - set(cout))[:5]}, only in output {sorted(set(cout) - set(cin))[:5]}')
    mm = [n for n in cin if n in cout and cin[n][0] != cout[n][0]]
    if mm:
        fails.append(f'P1 {len(mm)} masters changed: {mm[:5]}')
    fixed = {n for n, v in cin.items() if v[1] == 'FIXED'}
    fch = [n for n in fixed if cout.get(n) != cin[n]]
    if fch:
        fails.append(f'P1 {len(fch)} FIXED instances changed: {fch[:5]}')
    movable = {n for n, v in cin.items() if v[1] != 'FIXED'}
    miss = sorted(movable - set(d)); extra = sorted(set(d) - set(cin)); dfix = sorted(set(d) & fixed)
    info.append(f'P2 input: {len(movable)} non-FIXED, {len(fixed)} FIXED; dict {len(d)}')
    if miss:
        fails.append(f'P2 {len(miss)} non-FIXED instances of the input are not in the dict (left where the previous step put them): {miss[:8]}')
    if extra:
        fails.append(f'P2 {len(extra)} dict names are not instances of the input: {extra[:8]}')
    if dfix:
        fails.append(f'P2 {len(dfix)} dict names are FIXED instances: {dfix[:8]}')
    off = []
    for n, v in d.items():
        if n not in cout:
            continue
        x, y = (Decimal(str(c)) * DBU for c in v['location'])
        got = cout[n]
        if got[1] != 'PLACED' or got[2] != (int(x), int(y)) or got[3] != v['orientation']:
            off.append((n, got[1:], (int(x), int(y), v['orientation'])))
    if off:
        fails.append(f'P3 {len(off)} dict instances not PLACED exactly as listed: {off[:4]}')
    else:
        info.append(f'P3 all {len(d)} dict instances PLACED at exactly the listed dbu position and orientation')
    moved_by_step = sum(1 for n in d if n in cin and cin[n][2:] != cout[n][2:])
    info.append(f'P  the step moved or re-oriented {moved_by_step} of {len(d)} instances (the rest were already there)')

    # L1
    sizes = lef_sizes()
    rowy = {}
    for name, x, y, o, nx, ny, step in rows:
        rowy[y] = (x, o, nx, step)
    bad_row, boxes = [], []
    allowed = {'N': {'N', 'FN'}, 'FS': {'FS', 'S'}}
    for n, (m, st, xy, o) in cout.items():
        w, hgt = sizes[m]
        if st != 'FIXED':
            r = rowy.get(xy[1])
            if r is None or (xy[0] - r[0]) % r[3] or xy[0] < r[0] or xy[0] + w > r[0] + r[2] * r[3] or o not in allowed.get(r[1], set()):
                bad_row.append((n, m, xy, o))
        boxes.append((xy[1], xy[0], xy[0] + w, xy[1] + hgt, n))
    boxes.sort()
    ov = []
    byrow = {}
    for y0, x0, x1, y1, n in boxes:
        byrow.setdefault(y0, []).append((x0, x1, n, y1))
    for y0, lst in byrow.items():
        lst.sort()
        for i in range(1, len(lst)):
            if lst[i][0] < lst[i - 1][1]:
                ov.append((lst[i - 1][2], lst[i][2]))
    if bad_row:
        fails.append(f'L1 {len(bad_row)} instances off-row, off-site or wrongly oriented: {bad_row[:4]}')
    if ov:
        fails.append(f'L1 {len(ov)} overlapping pairs: {ov[:4]}')
    if not bad_row and not ov:
        info.append('L1 output DEF legal: every non-FIXED instance on a row, on its site grid, row-compatible orientation; no overlaps')

    return fails, info


def steps(run):
    return sorted(glob.glob(os.path.join(run, '[0-9]*-*')), key=lambda p: int(os.path.basename(p).split('-')[0]))


def probe(in_def, out_def, dict_json):
    """--probe: D2, P1-P3 and L1 only, on one step-33 re-run (negative controls)."""
    d = load_json(dict_json)
    d = d.get(KEY, d)
    _, finer = canon(d)
    cin, _ = comps(in_def)
    cout, rows = comps(out_def)
    fails, info = step_checks(cin, cout, rows, d)
    if finer:
        fails.insert(0, f'D2 {len(finer)} positions finer than 1 dbu (truncated by int(x * dbu)): {finer[:5]}')
    for l in info:
        print(l)
    for f in fails:
        print('FAIL', f)
    print('PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


def main():
    if len(sys.argv) == 5 and sys.argv[1] == '--probe':
        return probe(*sys.argv[2:5])
    ap = argparse.ArgumentParser()
    ap.add_argument('run'); ap.add_argument('--pin', required=True); ap.add_argument('--source', action='append', default=[])
    ap.add_argument('--json')
    a = ap.parse_args()
    run = os.path.abspath(a.run)
    mirror = os.path.dirname(os.path.dirname(run))
    fails, info = [], []

    # D1/D2
    res = load_json(os.path.join(run, 'resolved.json'))
    d = res.get(KEY)
    if not d:
        print('FAIL: no MANUAL_GLOBAL_PLACEMENTS in resolved.json'); return 1
    c_res, finer = canon(d)
    h = hashlib.sha256(c_res.encode()).hexdigest()
    info.append(f'D1 dict: {len(d)} entries, canonical sha256 {h}')
    if h != a.pin:
        fails.append(f'D1 canonical sha256 {h} differs from the pinned {a.pin}')
    mgp_steps = [s for s in steps(run) if s.endswith('-odb-manualglobalplacement')]
    srcs = {'step config': os.path.join(mgp_steps[0], 'config.json') if mgp_steps else None,
            'mirror src/config.json': os.path.join(mirror, 'src', 'config.json')}
    for i, p in enumerate(a.source):
        srcs[f'source {i + 1} ({os.path.basename(p)})'] = p
    for label, p in srcs.items():
        if not p or not os.path.exists(p):
            fails.append(f'D1 {label}: missing'); continue
        try:
            j = load_json(p)
        except ValueError as e:
            fails.append(f'D1 {label}: {e}'); continue
        dd = j.get(KEY, j) if isinstance(j, dict) else None
        cc, _ = canon(dd)
        same = cc == c_res
        info.append(f'D1 {label}: {len(dd)} entries, {"identical" if same else "DIFFERENT"}')
        if not same:
            fails.append(f'D1 {label} differs from resolved.json')
    if finer:
        fails.append(f'D2 {len(finer)} positions finer than 1 dbu (truncated by int(x * dbu)): {finer[:5]}')
    else:
        info.append('D2 every position is a whole number of dbu: int(x * 2000) is exact (Decimal input)')

    # S1
    meta = res.get('meta', {}) or {}
    if meta.get('flow') or meta.get('substituting_steps'):
        fails.append(f'S1 meta {meta}')
    holders = []
    for s in steps(run):
        cp = os.path.join(s, 'config.json')
        if os.path.exists(cp):
            j = json.load(open(cp))
            if j.get(KEY) is not None:
                holders.append(os.path.basename(s))
    info.append(f'S1 step configs holding a non-null {KEY}: {holders}')
    if len(holders) != 1 or not holders[0].endswith('-odb-manualglobalplacement'):
        fails.append(f'S1 {KEY} non-null in {holders}, expected exactly one *-odb-manualglobalplacement')
    if len(mgp_steps) != 1:
        fails.append(f'S1 {len(mgp_steps)} odb-manualglobalplacement steps'); print('FAIL'); return 1
    sd = mgp_steps[0]

    # S2
    logs = glob.glob(os.path.join(sd, '*.log'))
    lt = ''.join(open(l, errors='replace').read() for l in logs)
    if not logs or '[ERROR]' in lt or 'not found' in lt:
        fails.append(f'S2 step log missing or reports an error ({len(logs)} logs)')
    if not os.path.exists(os.path.join(sd, f'{TOP}.def')):
        fails.append('S2 the step wrote no DEF (it was skipped)')

    # P1-P3
    idx = [os.path.basename(s) for s in steps(run)].index(os.path.basename(sd))
    prev = [s for s in steps(run)[:idx] if os.path.exists(os.path.join(s, f'{TOP}.def'))][-1]
    cin, _ = comps(os.path.join(prev, f'{TOP}.def'))
    cout, rows = comps(os.path.join(sd, f'{TOP}.def'))
    info.append(f'P input DEF {os.path.basename(prev)}: {len(cin)} instances; output DEF {os.path.basename(sd)}: {len(cout)}')
    f2, i2 = step_checks(cin, cout, rows, d)
    fails += f2; info += i2
    # downstream report
    later = [s for s in steps(run)[idx + 1:] if os.path.exists(os.path.join(s, f'{TOP}.def'))]
    cur = cout
    down = []
    for s in later:
        nxt, _ = comps(os.path.join(s, f'{TOP}.def'))
        common = set(cur) & set(nxt)
        mv = sum(1 for n in common if cur[n][2] != nxt[n][2])
        fl = sum(1 for n in common if cur[n][2] == nxt[n][2] and cur[n][3] != nxt[n][3])
        rs = sum(1 for n in common if cur[n][0] != nxt[n][0])
        ad = len(set(nxt) - set(cur)); rm = len(set(cur) - set(nxt))
        if mv or fl or rs or ad or rm:
            down.append(f'{os.path.basename(s)}: moved {mv}, flipped {fl}, resized {rs}, added {ad}, removed {rm}')
        cur = nxt
    # H1: the step right after the handoff (detailed placement) must move nothing: the handoff was legal as given.
    # Mirroring flips (PL_OPTIMIZE_MIRRORING, as in the reference flow) are allowed and reported.
    if later:
        first, _ = comps(os.path.join(later[0], f'{TOP}.def'))
        mv1 = [n for n in cout if n in first and cout[n][2] != first[n][2]]
        if not os.path.basename(later[0]).endswith('-openroad-detailedplacement'):
            fails.append(f'H1 the step after the handoff is {os.path.basename(later[0])}, not detailed placement')
        elif mv1:
            fails.append(f'H1 detailed placement moved {len(mv1)} handed-off instances: {mv1[:5]}')
        else:
            info.append(f'H1 {os.path.basename(later[0])} moved 0 instances')
    fin, _ = comps(os.path.join(run, 'final', 'def', f'{TOP}.def'))
    at = sum(1 for n, v in d.items() if n in fin and fin[n][2] == tuple(int(Decimal(str(c)) * DBU) for c in v['location']))
    fo = sum(1 for n, v in d.items() if n in fin and fin[n][2] == tuple(int(Decimal(str(c)) * DBU) for c in v['location']) and fin[n][3] == v['orientation'])
    gone = [n for n in d if n not in fin]
    rsz = [n for n in d if n in fin and fin[n][0] != cout[n][0]]
    info.append(f'final DEF: {at} of {len(d)} dict instances at their listed position ({fo} also with the listed orientation); '
                f'{len(gone)} no longer present; {len(rsz)} with another master')
    for l in info:
        print(l)
    print('later steps that change instances:')
    for l in down:
        print('   ', l)
    for f in fails:
        print('FAIL', f)
    print('PASS' if not fails else 'FAIL')
    if a.json:
        json.dump(dict(run=run, info=info, downstream=down, fails=fails, pass_=not fails), open(a.json, 'w'), indent=1)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
