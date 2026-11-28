"""Own legality check of a_sdff v2 (not using gen_placement/validate_placement):
netlist connectivity and fanout from the .v; chip_anchor.cfg against the BASELINE DEF taps/endcaps/rows;
LEF widths; overlaps; row-parity orientation; inside rows 1..37; anchor enumeration; well-tie distance;
M2-track pin access per pin; block.cfg against the block core."""
import re, json, math, sys, os
P = "/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/"
LP = P + "modules/max_reg/layout_plan/"
PDKV = "/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee"
LEF = PDKV + "/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lef/gf180mcu_fd_sc_mcu7t5v0.lef"
res = {}
# ---- LEF: widths and M1 pin rects
lef = open(LEF).read(); W = {}; PINS = {}
for m in re.finditer(r'MACRO (\S+)(.*?)END \1\b', lef, re.S):
    n = m.group(1).split('__')[-1]; body = m.group(2)
    W[n] = float(re.search(r'SIZE ([\d.]+) BY', body).group(1))
    PINS[n] = {}
    for pm in re.finditer(r'PIN (\S+)(.*?)END \1\b', body, re.S):
        if re.search(r'USE (POWER|GROUND)', pm.group(2)): continue
        rects = []; layer = None
        for ln in pm.group(2).splitlines():
            lm = re.search(r'LAYER (\S+)', ln)
            if lm: layer = lm.group(1)
            rm = re.search(r'RECT ([\d.-]+) ([\d.-]+) ([\d.-]+) ([\d.-]+)', ln)
            if rm and layer == 'Metal1': rects.append(tuple(float(x) for x in rm.groups()))
            pg = re.search(r'POLYGON (.*);', ln)
            if pg and layer == 'Metal1':
                v = [float(x) for x in pg.group(1).split()]; xs, ys = v[0::2], v[1::2]
                rects.append((min(xs), min(ys), max(xs), max(ys)))   # bbox (coarse for polygons)
        PINS[n][pm.group(1)] = rects
# ---- netlist
nl = open(LP + "out/max_reg_a_sdff.v").read()
cells = {}
for m in re.finditer(r'gf180mcu_fd_sc_mcu7t5v0__(\w+)\s+(\S+)\s*\((.*?)\);', nl, re.S):
    cells[m.group(2)] = (m.group(1), dict(re.findall(r'\.(\w+)\(([^)]*)\)', m.group(3))))
OUTP = {"Z", "ZN", "Q"}
drv, loads = {}, {}
for n, (t, p) in cells.items():
    for pin, net in p.items():
        net = net.strip()
        if pin in OUTP: drv.setdefault(net, []).append(n)
        else: loads.setdefault(net, []).append((n, pin))
multi = {k: v for k, v in drv.items() if len(v) > 1}
fan = sorted(((len(loads.get(k, [])), k, v[0]) for k, v in drv.items()), reverse=True)
area_lib = {}
lib = open(PDKV + "/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib").read()
for t in {t for t, _ in cells.values()}:
    i = lib.index("cell(gf180mcu_fd_sc_mcu7t5v0__%s)" % t); area_lib[t] = float(re.search(r'area\s*:\s*([\d.]+)', lib[i:i + 3000]).group(1))
from collections import Counter
cnt = Counter(t for t, _ in cells.values())
res["netlist"] = {"cells": len(cells), "masters": dict(cnt), "area_um2": round(sum(area_lib[t] for t, _ in cells.values()), 2),
                  "sites": sum(round(W[t] / 0.56) for t, _ in cells.values()),
                  "multi_driver_nets": multi, "max_fanout_nets": fan[:5],
                  "SE_nets": {k: len([1 for c, pin in loads.get(k, []) if pin == "SE"]) for k in ("ld_lo", "ld_hi")},
                  "undriven_internal": sorted(k for k in loads if k not in drv and not re.match(r'(S_in|M)\[|clk|en|first', k))}
# ---- baseline DEF rows/taps
d = open(P + "baseline/harden/def/tt_um_attention_head_gf.def").read()
u = int(re.search(r'UNITS DISTANCE MICRONS (\d+)', d).group(1))
cs = d[d.index('\nCOMPONENTS'):d.index('END COMPONENTS')]
ties = {}
for m in re.finditer(r'-\s+(\S+)\s+(\S+)[^;]*?\+\s+(FIXED|PLACED)\s+\(\s*(\d+)\s+(\d+)\s*\)\s*(\S+)', cs):
    mm = m.group(2).split('__')[-1]
    if mm.startswith(('filltie', 'endcap')) and m.group(3) == 'FIXED':
        r = round((int(m.group(5)) / u - 3.92) / 3.92); s = round((int(m.group(4)) / u - 3.36) / 0.56)
        ties.setdefault(r, []).append((s, s + round(W[mm] / 0.56)))
# ---- cfg placement
cfg = [l.split() for l in open(LP + "out/a_sdff/chip_anchor.cfg") if l.strip()]
place = []
errs = []
for n, x, y, o in cfg:
    inst = n.replace("core.max_unit.", ""); t = cells[inst][0]
    s = (float(x) - 3.36) / 0.56; r = (float(y) - 3.92) / 3.92
    if abs(s - round(s)) > 1e-6 or abs(r - round(r)) > 1e-6: errs.append(("offgrid", n))
    s, r = round(s), round(r); w = round(W[t] / 0.56)
    if not (1 <= r <= 37 and 0 <= s and s + w <= 607): errs.append(("outside", n))
    native = "N" if r % 2 == 0 else "FS"
    if o not in (native, {"N": "FN", "FS": "S"}[native]): errs.append(("orient", n, o, r))
    for a, b in ties.get(r, []):
        if s < b and a < s + w: errs.append(("tap", n, r, a))
    place.append((inst, t, r, s, w, o))
occ = {}
for inst, t, r, s, w, o in place:
    for k in range(s, s + w):
        if (r, k) in occ: errs.append(("overlap", inst, occ[(r, k)]))
        occ[(r, k)] = inst
rows = sorted({p[2] for p in place}); s0 = min(p[3] for p in place); s1 = max(p[3] + p[4] for p in place)
tapsites = sum(b - a for r in rows for a, b in ties.get(r, []) if s0 <= a and b <= s1)
res["placement"] = {"cfg_lines": len(cfg), "cells_in_netlist": len(cells), "errors": errs,
                    "rows": [rows[0], rows[-1], len(rows)], "sites": [s0, s1, s1 - s0],
                    "cell_site_rows": sum(p[4] for p in place), "tap_site_rows_inside": tapsites,
                    "box_site_rows": (s1 - s0) * len(rows),
                    "free_site_rows": (s1 - s0) * len(rows) - sum(p[4] for p in place) - tapsites,
                    "cell_area_box_fraction": round(sum(p[4] for p in place) / ((s1 - s0) * len(rows)), 4)}
# per-row fill
fill = {r: sum(p[4] for p in place if p[2] == r) + sum(b - a for a, b in ties.get(r, []) if s0 <= a and b <= s1) for r in rows}
res["placement"]["row_fill_min_max"] = [min(fill.values()), max(fill.values())]
# ---- anchor enumeration: shift the whole relative placement; legal if inside, no tap/endcap overlap, and the
# relative orientation pattern stays row-native (i.e. anchor-row parity preserved) -> count
r0, a0 = rows[0], s0
legal = []
for R in range(1, 38):
    for S in range(0, 608):
        ok = True
        for inst, t, r, s, w, o in place:
            rr, ss = r - r0 + R, s - a0 + S
            if not (1 <= rr <= 37 and ss >= 0 and ss + w <= 607): ok = False; break
            if any(ss < b and a < ss + w for a, b in ties.get(rr, [])): ok = False; break
        if ok: legal.append((R, S))
res["anchors"] = {"legal_count_any_parity": len(legal), "even_row_17mod70": len([1 for R, S in legal if R % 2 == 0 and S % 70 == 17]),
                  "residues": sorted({(R % 2, S % 70) for R, S in legal}), "chosen": [r0, a0], "chosen_legal": (r0, a0) in legal}
# ---- well tie (same row or well-sharing neighbour, 3.92 um vertical), per cell, every 0.056 um
worst = (0, None)
for inst, t, r, s, w, o in place:
    for well, nb in (("N", r + 1 if r % 2 == 0 else r - 1), ("P", r - 1 if r % 2 == 0 else r + 1)):
        far = 0
        for k in range(0, w * 10 + 1):
            px = s + k / 10
            dmin = min(math.hypot(0 if a <= px <= b else min(abs(px - a), abs(px - b)) * 0.56, dy)
                       for rr, dy in ((r, 0), (nb, 3.92)) for a, b in ties.get(rr, []))
            far = max(far, dmin)
        if far > worst[0]: worst = (far, (inst, r, well))
same_row = max(min((0 if a <= px <= b else min(abs(px - a), abs(px - b)) * 0.56) for a, b in ties.get(r, []))
               for inst, t, r, s, w, o in place for px in (s, s + w))
res["welltie"] = {"worst_um": round(worst[0], 2), "at": worst[1], "same_row_only_worst_um": round(same_row, 2), "limit_um": 15}
# ---- pin access: M2 vertical tracks at cell-local x = 0.28 + 0.56 j; a track must cross an M1 rect of the pin
# with >= 0.13 um on both sides (via1 half-width ~0.13) and lie >= 0.28 um inside the cell outline
pa = {}
for t in sorted(set(c[0] for c in cells.values())):
    for pin, rects in PINS[t].items():
        xs = [0.28 + 0.56 * j for j in range(int(W[t] / 0.56) + 1)]
        hits = [x for x in xs if 0.28 - 1e-9 <= x <= W[t] - 0.28 + 1e-9 and any(r[0] + 0.13 - 1e-9 <= x <= r[2] - 0.13 + 1e-9 for r in rects)]
        pa[f"{t}.{pin}"] = len(hits)
res["pin_access"] = {"pins_without_access": [k for k, v in pa.items() if v == 0], "min": min(pa.values()), "per_pin": pa}
# ---- block.cfg against block core
bj = json.load(open(LP + "out/a_sdff/block_librelane.json"))
cx0, cy0, cx1, cy1 = bj["CORE_AREA"]
berr = []
for l in open(LP + "out/a_sdff/block.cfg"):
    if not l.strip(): continue
    n, x, y, o = l.split(); t = cells[n][0]; x, y = float(x), float(y)
    if not (cx0 - 1e-6 <= x and x + W[t] <= cx1 + 1e-6 and cy0 - 1e-6 <= y and y + 3.92 <= cy1 + 1e-6): berr.append(n)
    if abs((x - cx0) / 0.56 - round((x - cx0) / 0.56)) > 1e-6: berr.append(("offgrid", n))
res["block_cfg"] = {"lines": sum(1 for l in open(LP + "out/a_sdff/block.cfg") if l.strip()), "errors": berr,
                    "core_sites": round((cx1 - cx0) / 0.56), "core_rows": round((cy1 - cy0) / 3.92)}
json.dump(res, open("check_v2.json", "w"), indent=1)
for k, v in res.items():
    if k == "pin_access": print(k, {"pins_without_access": v["pins_without_access"], "min": v["min"]})
    else: print(k, v)
