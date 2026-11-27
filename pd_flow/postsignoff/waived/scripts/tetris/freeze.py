#!/usr/bin/env python3
"""Frozen-placement generator (W1 round 2, tetris method step 7): keep the reference layout's placement for every
instance that does not change, give each resized instance the room its new master needs with the smallest
displacement, place the re-connected (or new) repair buffers in the nearest free sites, and write the placement
for both handoffs after RepairDesignPostGPL:
  manual_global_placements.json  MANUAL_GLOBAL_PLACEMENTS for the stock step Odb.ManualGlobalPlacement (mgp33:
                                 PLACED, no step substituted; the round-2 proposals use this one)
  macro_placement.cfg            the r32 MACRO_PLACEMENT_CFG (substituted step 33, every instance FIRM)

usage: freeze.py <ref_run> <s32_def> <out_dir> [--mode dp|shed] [--ref-step 35] [--free-cts-holes] [--window 60]
                 [--flop-weight 50] [--hop-cost 14] [--heavy a,b,...] [--move inst:row:site ...]
  ref_run   reference run dir (.../runs/wokwi). Positions come from its CTS step DEF (35-*: the shipped
            placement, nothing moves after it); connectivity from its RepairDesignPostGPL DEF (32-*).
  s32_def   the DEF written by RepairDesignPostGPL of the run to be built: its instance set, masters and nets
            are what step 33 sees.
  out_dir   manual_global_placements.json, macro_placement.cfg, placement.json, freeze_report.json,
            freeze_args.json.
  --mode dp (default): per-row order-preserving minimum-displacement legalization across taps, sequential cells
            (and --heavy cells) weighted --flop-weight, single-cell hops to rows r+-1, r+-2 for rows costlier than
            --hop-cost sites; --move puts an unchanged cell at a new row/site first (then legalized with the
            rest, never hopped). --mode shed: the round-1 in-segment shove with eviction (described below).

Classes of the non-FIXED instances of s32_def:
  keep    exists in the reference with the same master, and (repair buffers and ties only) every pin on a net
          with the same connection set as in the reference: reference row, site and orientation.
  resized synthesized cell (or same-connectivity buffer) with another master: a narrower one keeps its origin
          edge (left for N/FS, right for FN/S, the in-place swap convention); a wider one is inserted with the
          minimum total shove (sites) of its row neighbours inside its tap segment, order kept; when the
          segment is full its smallest unchanged neighbour is moved to the nearest free gap (logged).
  added   repair buffer or tie whose connectivity differs from the same-named reference instance, or that the
          reference lacks: nearest free site run to its own step-32 position, mirror flag kept.
Every free-site search keeps the sites of the reference's CTS cells (clock buffers, dummy loads) free, so CTS
finds its reference holes empty (--free-cts-holes turns that off).
validate() asserts: no overlap, no tap/endcap or reserved site used, legal row orientation, inside the core,
every name a plain identifier present in s32_def; a planted overlap must be rejected (self-test).
"""
import sys, os, re, json, glob, argparse, collections, hashlib
REPO = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf'
sys.path.insert(0, os.path.join(REPO, 'pd_flow', 'chip_partition_b', 'tools'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pdlib import read_def, lef_sizes  # noqa: E402  (read-only use of the shared parser)
from defnets import nets, inst_pins  # noqa: E402

MIRRORED = ('FN', 'S')
SYNTH = re.compile(r'^_\d+_$')
PLAIN = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def sha16(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]


def step_def(run, num):
    d = [p for p in glob.glob(os.path.join(run, f'{num}-*')) if os.path.isdir(p)]
    assert len(d) == 1, (run, num, d)
    f = glob.glob(os.path.join(d[0], '*.def'))
    assert len(f) == 1, d[0]
    return f[0]


class Grid:
    def __init__(self, R, L):
        rows = sorted(R['rows'], key=lambda r: r['y'])
        self.X0, self.Y0, self.SITE = rows[0]['x'], rows[0]['y'], rows[0]['step']
        self.ROWH = rows[1]['y'] - rows[0]['y']; self.NROWS = len(rows); self.NSITES = rows[0]['n']
        assert all(abs(r['x'] - self.X0) < 1e-9 and r['n'] == self.NSITES for r in rows)
        self.legal = {i: (('N', 'FN') if r['orient'] == 'N' else ('FS', 'S')) for i, r in enumerate(rows)}
        self.L = L

    def rs(self, c):
        r = round((c['y'] - self.Y0) / self.ROWH); s = round((c['x'] - self.X0) / self.SITE)
        assert abs(self.Y0 + r * self.ROWH - c['y']) < 1e-6 and abs(self.X0 + s * self.SITE - c['x']) < 1e-6, c
        return r, s

    def w(self, m):
        w = self.L[m][0] / self.SITE; assert abs(w - round(w)) < 1e-6, m
        return int(round(w))


def build(a):
    ref_def = step_def(a.ref_run, a.ref_step); ref32_def = step_def(a.ref_run, '32')
    R = read_def(ref_def); S = read_def(a.s32_def); R32 = read_def(ref32_def)
    G = Grid(R, lef_sizes())
    NA = inst_pins(nets(ref32_def)); NB = inst_pins(nets(a.s32_def))

    blocked = collections.defaultdict(set)   # row -> tap/endcap sites
    reserved = collections.defaultdict(set)  # row -> sites of the reference's CTS cells
    for n, c in R['comps'].items():
        if c['status'] == 'FIXED':
            r, s = G.rs(c); blocked[r].update(range(s, s + G.w(c['master'])))
    cts_cells = sorted(n for n in R['comps'] if n not in R32['comps'] and R['comps'][n]['status'] != 'FIXED')
    if not a.free_cts_holes:
        for n in cts_cells:
            c = R['comps'][n]; r, s = G.rs(c); reserved[r].update(range(s, s + G.w(c['master'])))

    todo = sorted(n for n, c in S['comps'].items() if c['status'] != 'FIXED')
    for n in todo:
        assert PLAIN.match(n), f'instance name needs escaping in the cfg: {n}'
    cells, grow, added, cls = {}, [], [], {}
    for n in todo:
        m_new = S['comps'][n]['master']
        rc = R['comps'].get(n)
        same_conn = SYNTH.match(n) is not None or (n in NA and NA[n] == NB.get(n))
        if rc is None or not same_conn:
            added.append(n); cls[n] = 'added'; continue
        r, s = G.rs(rc); m_old = rc['master']; w_old, w_new = G.w(m_old), G.w(m_new)
        assert rc['orient'] in G.legal[r], (n, rc['orient'], r)
        cells[n] = dict(r=r, s=s, w=w_new, o=rc['orient'], m=m_new, m_ref=m_old, s_ref=s, r_ref=r, w_ref=w_old)
        cls[n] = 'keep' if m_new == m_old else 'resized'
        if w_new < w_old and rc['orient'] in MIRRORED:
            cells[n]['s'] = s + w_old - w_new
        elif w_new > w_old:
            grow.append(n)
    pending = set(grow)
    if a.mode == 'dp':
        return build_dp(a, G, R, S, cells, grow, added, cls, blocked, reserved, cts_cells, ref_def, ref32_def)

    def bad_sites(r):
        return blocked[r] | reserved[r]

    def span(q):
        c = cells[q]
        return (c['s_ref'], c['w_ref']) if q in pending else (c['s'], c['w'])

    def occupied(r, exclude=()):
        occ = set(bad_sites(r))
        for q, c in cells.items():
            if c['r'] == r and q not in exclude:
                s, w = span(q); occ.update(range(s, s + w))
        return occ

    def segment(r, site):
        bad = bad_sites(r)
        lo = site
        while lo > 0 and (lo - 1) not in bad: lo -= 1
        hi = site
        while hi < G.NSITES and hi not in bad: hi += 1
        return lo, hi

    def demand(r, lo, hi):
        return sum(cells[q]['w'] - cells[q]['w_ref'] for q in pending if cells[q]['r'] == r and lo <= cells[q]['s_ref'] < hi)

    def free(r, lo, hi):
        occ = occupied(r)
        return sum(1 for k in range(lo, hi) if k not in occ)

    def nearest_gap(w, r0, x0_um, rows_max=4, exclude=()):
        """nearest run of >= w free sites whose segment keeps enough room for its own pending growth"""
        best = None
        for r in range(max(0, r0 - rows_max), min(G.NROWS, r0 + rows_max + 1)):
            occ = occupied(r, exclude=exclude); run = 0
            for k in range(G.NSITES):
                run = run + 1 if k not in occ else 0
                if run >= w:
                    s = k - w + 1
                    cost = abs(G.X0 + s * G.SITE - x0_um) + abs(r - r0) * G.ROWH
                    if best is not None and cost >= best[0]: continue
                    lo, hi = segment(r, s)
                    if free(r, lo, hi) - w < demand(r, lo, hi): continue
                    best = (cost, r, s)
        return best

    def relocate(q, g):
        mir = cells[q]['o'] in MIRRORED
        cells[q]['r'], cells[q]['s'] = g[1], g[2]; cells[q]['o'] = G.legal[g[1]][1 if mir else 0]

    def try_insert(n):
        c = cells[n]; r = c['r']; W = c['w']; d = W - c['w_ref']
        p = c['s_ref'] - (d if c['o'] in MIRRORED else 0)          # the origin edge kept
        lo, hi = segment(r, c['s_ref'])
        if hi - lo < W: return None
        nb = sorted((q for q, cq in cells.items() if q != n and q not in pending and cq['r'] == r
                     and lo <= cq['s'] < hi), key=lambda q: cells[q]['s'])
        left = [q for q in nb if cells[q]['s'] < c['s_ref']]
        right = [q for q in nb if cells[q]['s'] >= c['s_ref']]
        best = None
        for s1 in range(max(lo, p - a.window), min(hi - W, p + a.window) + 1):
            new = {}; ok = True; bound = s1 + W
            for q in right:
                x = max(cells[q]['s'], bound)
                if x + cells[q]['w'] > hi: ok = False; break
                if x != cells[q]['s']: new[q] = x
                bound = x + cells[q]['w']
            if not ok: continue
            bound = s1
            for q in reversed(left):
                x = min(cells[q]['s'], bound - cells[q]['w'])
                if x < lo: ok = False; break
                if x != cells[q]['s']: new[q] = x
                bound = x
            if not ok: continue
            cost = sum(abs(x - cells[q]['s']) for q, x in new.items()) + 0.5 * abs(s1 - p) + 0.25 * len(new)
            if best is None or cost < best[0]: best = (cost, s1, new)
        return best

    # phase 1: every segment whose pending growth exceeds its free sites sheds cells to the nearest gap with room
    # (an unchanged neighbour, or the grown cell itself), fewest moves first, then the least displacement
    evicted, log = [], []
    segs = sorted({(cells[q]['r'],) + segment(cells[q]['r'], cells[q]['s_ref']) for q in grow})
    for (r, lo, hi) in segs:
        while demand(r, lo, hi) > free(r, lo, hi):
            deficit = demand(r, lo, hi) - free(r, lo, hi)
            cand = []
            for q, cq in cells.items():
                if cq['r'] != r or not (lo <= span(q)[0] < hi): continue
                if q in pending:
                    relief = cells[q]['w']                      # its reference span plus its growth
                elif cq['m'] == cq['m_ref'] and cls.get(q) == 'keep':
                    relief = cq['w']
                else:
                    continue
                g = nearest_gap(cells[q]['w'], r, G.X0 + span(q)[0] * G.SITE, exclude=(q,))
                if g is None or (g[1] == r and lo <= g[2] < hi): continue
                cand.append((0 if relief >= deficit else 1, g[0] if relief >= deficit else -relief, g[0], q, g))
            assert cand, f'no way to shed {deficit} sites from row {r} [{lo},{hi})'
            _, _, cost, q, g = min(cand)
            was_pending = q in pending
            if was_pending:
                pending.discard(q); cls[q] = 'resized'
            relocate(q, g)
            if was_pending:
                cells[q]['r_ref_seg'] = (r, lo, hi)
            evicted.append(dict(cell=q, grown=was_pending, for_segment=[r, lo, hi], disp_um=round(cost, 2),
                                to_xy=[round(G.X0 + g[2] * G.SITE, 2), round(G.Y0 + g[1] * G.ROWH, 2)]))

    # phase 2: shove-insert every remaining grown cell inside its own segment (room is guaranteed now)
    for n in sorted([q for q in grow if q in pending], key=lambda q: (-(cells[q]['w'] - cells[q]['w_ref']), q)):
        b = try_insert(n)
        assert b is not None, f'cannot place {n}'
        _, s1, new = b
        sh = 0
        for q, x in new.items():
            sh += abs(x - cells[q]['s']); cells[q]['s'] = x
        cells[n]['s'] = s1; pending.discard(n)
        log.append(dict(cell=n, master=cells[n]['m'], from_master=cells[n]['m_ref'], grow_sites=cells[n]['w'] - cells[n]['w_ref'],
                        start=s1, ref_start=cells[n]['s_ref'], shoved=sorted(new), shove_sites=sh))

    add_log = []
    for n in sorted(added, key=lambda q: (-G.w(S['comps'][q]['master']), q)):
        sc = S['comps'][n]; r0, _ = G.rs(sc); w = G.w(sc['master'])
        g = nearest_gap(w, r0, sc['x'])
        assert g, f'no gap for {n}'
        mir = sc['orient'] in MIRRORED
        rc = R['comps'].get(n)
        cells[n] = dict(r=g[1], s=g[2], w=w, o=G.legal[g[1]][1 if mir else 0], m=sc['master'],
                        m_ref=rc['master'] if rc else None, s_ref=g[2], r_ref=g[1], w_ref=w)
        add_log.append(dict(cell=n, master=sc['master'], s32_xy=[sc['x'], sc['y']],
                            placed_xy=[round(G.X0 + g[2] * G.SITE, 2), round(G.Y0 + g[1] * G.ROWH, 2)],
                            disp_um=round(g[0], 2), ref_xy=[rc['x'], rc['y']] if rc else None))
    return G, R, S, cells, blocked, reserved, cls, log, add_log, evicted, cts_cells, ref_def, ref32_def


def dp_row(G, obst, items):
    """items: [(name, w, d, wt)] in the row's fixed left-to-right order; returns {name: start} minimizing
    sum wt*|start - d| (sites) with no overlap and no obstacle site used; cells may cross taps (order kept)."""
    N = G.NSITES; INF = 10 ** 9
    P = [0] * (N + 1)
    for k in range(N): P[k + 1] = P[k] + (1 if k in obst else 0)
    prev = [0] * (N + 1); takes = []
    for (_, w, d, wt) in items:
        cur = [INF] * (N + 1); take = [False] * (N + 1)
        for e in range(N + 1):
            best = cur[e - 1] if e > 0 else INF; t = False
            if e >= w and P[e] - P[e - w] == 0 and prev[e - w] < INF:
                c = prev[e - w] + wt * abs(e - w - d)
                if c < best: best = c; t = True
            cur[e] = best; take[e] = t
        takes.append(take); prev = cur
    assert prev[N] < INF, 'row over capacity'
    e = N; out = {}
    for i in reversed(range(len(items))):
        while not takes[i][e]: e -= 1
        out[items[i][0]] = e - items[i][1]; e -= items[i][1]
    return out, prev[N]


def build_dp(a, G, R, S, cells, grow, added, cls, blocked, reserved, cts_cells, ref_def, ref32_def):
    """every row that holds a resized or added instance is re-legalized by dp_row: unchanged cells want their
    reference start, a grown cell its origin edge, an added buffer its own step-32 start (in its step-32 row)."""
    add_log = []
    for n in added:
        sc = S['comps'][n]; r0, s0 = G.rs(sc); w = G.w(sc['master']); rc = R['comps'].get(n)
        mir = sc['orient'] in MIRRORED
        cells[n] = dict(r=r0, s=s0, w=w, o=G.legal[r0][1 if mir else 0], m=sc['master'], m_ref=rc['master'] if rc else None,
                        s_ref=s0, r_ref=r0, w_ref=w)
    moved_req = {}
    for spec in (a.move or []):
        # --move inst:row:site  places an unchanged cell at a new reference position (a deliberate placement edit,
        # e.g. a load pulled closer to its driver); the mirror flag is kept, the orientation follows the new row
        n, r, s = spec.split(':'); r, s = int(r), int(s); c = cells[n]
        assert cls[n] != 'added', f'--move {n}: only cells present in the reference can be moved'
        moved_req[n] = dict(from_row=c['r_ref'], from_site=c['s_ref'], to_row=r, to_site=s, from_orient=c['o'])
        mir = c['o'] in MIRRORED
        c['r'] = c['r_ref'] = r; c['s'] = c['s_ref'] = s; c['o'] = G.legal[r][1 if mir else 0]
        moved_req[n]['to_orient'] = c['o']
    want = {}
    for n, c in cells.items():
        if cls[n] == 'added':
            want[n] = c['s']
        elif c['w'] > c['w_ref']:
            want[n] = c['s_ref'] - ((c['w'] - c['w_ref']) if c['o'] in MIRRORED else 0)
        else:
            want[n] = c['s']
    VROW = int(round(G.ROWH / G.SITE))                 # one row of vertical displacement, in sites
    INF = 10 ** 9

    def key(n):
        c = cells[n]
        return (want[n] + c['w'] / 2.0) if cls[n] == 'added' or n in hopped else (c['s_ref'] + c['w_ref'] / 2.0)

    def row_dp(r, members):
        items = [(n, cells[n]['w'], want[n], weight(n)) for n in sorted(members, key=lambda n: (key(n), n))]
        try:
            pos, cost = dp_row(G, blocked[r] | reserved[r], items)
        except AssertionError:
            return None, INF
        return pos, cost + sum(weight(n) * VROW * abs(r - cells[n]['r_ref']) for n in members)

    hopped = set()

    heavy = set(x for h in (a.heavy or []) for x in h.split(',') if x)
    assert heavy <= set(cells), f'--heavy: unknown cells {sorted(heavy - set(cells))}'

    def weight(n):
        # sequential cells, and the cells named by --heavy (drivers/loads of nets near the slew limit), weigh
        # flop_weight: the legalizer shoves other cells first, and never hops them to another row
        return a.flop_weight if (cells[n]['m'].startswith(('dff', 'sdff', 'lat', 'icg')) or n in heavy) else 1
    members = collections.defaultdict(list)
    for n, c in cells.items(): members[c['r']].append(n)
    dirty = sorted({c['r'] for n, c in cells.items() if cls[n] != 'keep'} | {v['to_row'] for v in moved_req.values()})
    res = {r: row_dp(r, members[r]) for r in dirty}
    moves = []

    def best_move(r, near):
        """best single hop of a cell of row r (centre within `near` sites of a resized/added cell) to rows r-2..r+2"""
        pos_r = res[r][0] or {}
        hot = [cells[q]['s_ref'] for q in members[r] if cls[q] != 'keep' or q in hopped
               or (q in pos_r and pos_r[q] != want[q])]
        best = None
        for q in sorted(members[r]):
            if not any(abs(cells[q]['s_ref'] - h) <= near for h in hot): continue
            if weight(q) > 1 or q in moved_req: continue
            rest = [x for x in members[r] if x != q]
            _, c_r = row_dp(r, rest)
            if c_r >= INF: continue
            for r2 in (r - 1, r + 1, r - 2, r + 2):
                if not 0 <= r2 < G.NROWS: continue
                if r2 not in res: res[r2] = row_dp(r2, members[r2])
                old = res[r][1] + res[r2][1]
                saved = cells[q]['r']; cells[q]['r'] = r2; hopped.add(q)
                _, c_r2 = row_dp(r2, members[r2] + [q])
                cells[q]['r'] = saved; hopped.discard(q)
                if c_r2 >= INF: continue
                gain = old - (c_r + c_r2)
                if best is None or gain > best[0]: best = (gain, q, r2)
        return best

    for _ in range(200):
        bad = [r for r in sorted(res) if res[r][1] >= INF]
        if bad:
            r = bad[0]; mv = best_move(r, 200)
            assert mv, f'row {r} cannot be made feasible'
        else:
            cand = [(res[r][1], r) for r in sorted(res) if res[r][1] > a.hop_cost]
            mv = None
            for _, r in sorted(cand, reverse=True):
                m = best_move(r, 40)
                if m and m[0] > 0: mv = m; break
            if mv is None: break
        gain, q, r2 = mv; r = cells[q]['r']
        members[r].remove(q); members[r2].append(q); cells[q]['r'] = r2; hopped.add(q)
        mir = cells[q]['o'] in MIRRORED; cells[q]['o'] = G.legal[r2][1 if mir else 0]
        res[r] = row_dp(r, members[r]); res[r2] = row_dp(r2, members[r2])
        moves.append(dict(cell=q, from_row=r, to_row=r2, gain_sites=gain if gain < INF / 2 else 'feasibility'))
    row_cost = {}
    for r in sorted(res):
        pos, cost = res[r]
        assert pos is not None, f'row {r} infeasible'
        for n, s in pos.items(): cells[n]['s'] = s
        row_cost[r] = cost
    rows = sorted(row_cost)
    log = [dict(cell=n, master=cells[n]['m'], from_master=cells[n]['m_ref'], grow_sites=cells[n]['w'] - cells[n]['w_ref'],
                start=cells[n]['s'], ref_start=cells[n]['s_ref']) for n in sorted(grow)]
    for n in sorted(added):
        c = cells[n]; sc = S['comps'][n]; rc = R['comps'].get(n)
        add_log.append(dict(cell=n, master=c['m'], s32_xy=[sc['x'], sc['y']],
                            placed_xy=[round(G.X0 + c['s'] * G.SITE, 2), round(G.Y0 + c['r'] * G.ROWH, 2)],
                            disp_um=round(abs(c['s'] - c['s_ref']) * G.SITE, 2), ref_xy=[rc['x'], rc['y']] if rc else None))
    evicted = dict(row_cost_sites={r: row_cost[r] for r in rows if row_cost[r]}, hops=moves, moved_on_request=moved_req,
                   moved_on_request_final={n: dict(row=cells[n]['r'], site=cells[n]['s'], orient=cells[n]['o']) for n in moved_req})
    return G, R, S, cells, blocked, reserved, cls, log, add_log, evicted, cts_cells, ref_def, ref32_def


def validate(G, cells, blocked, reserved, names):
    errs = []; occ = collections.defaultdict(dict)
    for n, c in cells.items():
        if n not in names: errs.append(f'{n} not in the step-32 netlist')
        if not PLAIN.match(n): errs.append(f'{n} needs escaping')
        if not 0 <= c['r'] < G.NROWS: errs.append(f'{n} row {c["r"]}'); continue
        if c['o'] not in G.legal[c['r']]: errs.append(f'{n} orient {c["o"]} row {c["r"]}')
        if c['s'] < 0 or c['s'] + c['w'] > G.NSITES: errs.append(f'{n} outside row')
        if c['w'] != G.w(c['m']): errs.append(f'{n} width {c["w"]} != LEF {G.w(c["m"])}')
        for k in range(c['s'], c['s'] + c['w']):
            if k in blocked[c['r']]: errs.append(f'{n} on tap/endcap site {k}'); break
            if k in reserved.get(c['r'], ()): errs.append(f'{n} on reserved CTS site {k}'); break
            if k in occ[c['r']]: errs.append(f'overlap {n} / {occ[c["r"]][k]}'); break
            occ[c['r']][k] = n
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref_run'); ap.add_argument('s32_def'); ap.add_argument('out')
    ap.add_argument('--ref-step', default='35'); ap.add_argument('--free-cts-holes', action='store_true')
    ap.add_argument('--window', type=int, default=60)
    ap.add_argument('--flop-weight', type=int, default=50, help='dp mode: displacement weight of sequential cells (others 1): keeps the CTS sink set')
    ap.add_argument('--hop-cost', type=int, default=14, help='dp mode: rows costlier than this (sites) try single-cell hops to rows r+-1, r+-2')
    ap.add_argument('--heavy', action='append', help='dp mode: comma list of cells weighted like flops (kept in place)')
    ap.add_argument('--move', action='append', help='dp mode: inst:row:site, place an unchanged cell at a new position (repeatable)')
    ap.add_argument('--mode', default='dp', choices=('dp', 'shed'),
                    help='dp: order-preserving minimum-displacement row legalization across taps (default); shed: in-segment shove + eviction')
    a = ap.parse_args()
    G, R, S, cells, blocked, reserved, cls, log, add_log, evicted, cts_cells, ref_def, ref32_def = build(a)
    names = {n for n, c in S['comps'].items() if c['status'] != 'FIXED'}
    errs = validate(G, cells, blocked, reserved, names)
    assert not errs, errs[:10]
    assert set(cells) == names, 'every non-FIXED step-32 instance must be in the cfg'
    # self-test: a planted overlap must be rejected
    probe = dict(cells); q = next(iter(sorted(probe))); c = dict(probe[q])
    other = next(n for n in sorted(probe) if n != q and probe[n]['r'] == c['r'])
    c['s'] = probe[other]['s']; probe[q] = c
    assert validate(G, probe, blocked, reserved, names), 'self-test: planted overlap not caught'
    os.makedirs(a.out, exist_ok=True)
    cfg = os.path.join(a.out, 'macro_placement.cfg')
    with open(cfg, 'w') as f:
        for n in sorted(cells):
            c = cells[n]
            f.write(f"{n} {G.X0 + c['s'] * G.SITE:.2f} {G.Y0 + c['r'] * G.ROWH:.2f} {c['o']}\n")
    # the same placement as MANUAL_GLOBAL_PLACEMENTS (stock step Odb.ManualGlobalPlacement, right after
    # RepairDesignPostGPL: PLACED, no step substituted); coordinates are written as 2-decimal JSON numbers, which
    # the odbpy reader parses as Decimal, so x*2000 is exact
    mgp = {n: {'location': [round(G.X0 + cells[n]['s'] * G.SITE, 2), round(G.Y0 + cells[n]['r'] * G.ROWH, 2)],
               'orientation': cells[n]['o']} for n in sorted(cells)}
    json.dump(mgp, open(os.path.join(a.out, 'manual_global_placements.json'), 'w'), indent=0, sort_keys=True)
    disp = {n: round(abs(c['s'] - c['s_ref']) * G.SITE + abs(c['r'] - c['r_ref']) * G.ROWH, 3)
            for n, c in cells.items() if cls[n] != 'added'}
    moved = {n: d for n, d in disp.items() if d > 0}
    pj = {n: dict(cls=cls[n], row=c['r'], site=c['s'], w_sites=c['w'], orient=c['o'], master=c['m'], ref_master=c['m_ref'],
                  x=round(G.X0 + c['s'] * G.SITE, 2), y=round(G.Y0 + c['r'] * G.ROWH, 2), disp_um=disp.get(n))
          for n, c in sorted(cells.items())}
    json.dump({'cells': pj}, open(os.path.join(a.out, 'placement.json'), 'w'), indent=0, sort_keys=True)
    json.dump(dict(argv=sys.argv[1:], ref_def=ref_def, ref32_def=ref32_def, s32_def=a.s32_def),
              open(os.path.join(a.out, 'freeze_args.json'), 'w'), indent=1)
    rep = dict(mgp_sha16=sha16(os.path.join(a.out, 'manual_global_placements.json')), ref_def=ref_def, ref_def_sha16=sha16(ref_def), ref32_def_sha16=sha16(ref32_def), s32_def=a.s32_def,
               s32_def_sha16=sha16(a.s32_def), cfg_sha16=sha16(cfg), cfg_lines=len(cells),
               classes=dict(collections.Counter(cls.values())),
               resized={n: [c['m_ref'], c['m']] for n, c in sorted(cells.items()) if cls[n] == 'resized'},
               grown=log, added=add_log, evicted=evicted, cts_cells_reserved=None if a.free_cts_holes else cts_cells,
               moved_existing=len(moved), moved_unchanged_master=sum(1 for n in moved if cells[n]['m'] == cells[n]['m_ref']),
               total_disp_um=round(sum(moved.values()), 2), max_disp_um=max(moved.values()) if moved else 0.0,
               self_test='planted overlap rejected')
    json.dump(rep, open(os.path.join(a.out, 'freeze_report.json'), 'w'), indent=1)
    print(f"freeze: cfg {len(cells)} lines {rep['classes']}, grown {len(log)}, moved {len(moved)} existing "
          f"({rep['moved_unchanged_master']} unchanged), total {rep['total_disp_um']} um, max {rep['max_disp_um']} um, "
          f"added {[(x['cell'], x['disp_um']) for x in add_log]}, evicted {len(evicted)}, cfg {rep['cfg_sha16']}")


if __name__ == '__main__':
    main()
