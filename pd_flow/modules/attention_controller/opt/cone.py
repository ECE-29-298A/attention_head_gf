#!/usr/bin/env python3
"""cone.py [--json] <netlist.v>... : in-context attention_controller + top front-end cone of a flat shipped-flow
(x0) chip netlist. Flop groups by Q net: CTRL = controller state (state/one-hot aliases idle,out_valid,cmd,
mac.accum_en; pos (+ alias mac.sel), token, output_index, nibble (+ alias mac.ki), q (alias mac.qi), second_pass
(alias mac.subtract), score_done, flash_open, spi_sck) and FE (sck_sync, cs_sync, config_chain); else DATA.
ctrl = CTRL flops + comb cells whose DEST is within {CTRL, PO}; shared = DEST contains CTRL/PO and DATA;
rest = chip - ctrl - shared. Areas from the Liberty tt file (stat.json is the judge).
"""
import re, sys, json, hashlib
LIB = ("/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee/"
       "gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib")
area, outp = {}, {}
cur = None; pin = None
for line in open(LIB):
    m = re.match(r'\s*cell\s*\(\s*"?gf180mcu_fd_sc_mcu7t5v0__(\w+)"?\s*\)', line)
    if m: cur = m.group(1); outp[cur] = set(); continue
    m = re.match(r'\s*area\s*:\s*([\d.]+)', line)
    if m and cur and cur not in area: area[cur] = float(m.group(1))
    m = re.match(r'\s*pin\s*\(\s*"?(\w+)"?\s*\)', line)
    if m: pin = m.group(1)
    m = re.match(r'\s*direction\s*:\s*"?(\w+)"?', line)
    if m and cur and pin and m.group(1) == "output": outp[cur].add(pin)

# attention_controller (CTRL) and top front end (FE) flop groups, by Q net. Everything else is DATA
# (mac ring/S/L/M/qi... no: qi is the controller's q byte and sel aliases pos, so they are CTRL).
CTRL_RX = (r"^core\.(state|idle|out_valid|cmd|pos|token|output_index|nibble|spi_sck|score_done|flash_open|"
           r"second_pass|q|run_end|v_end|rise)(\[|$)|^core\.mac\.(qi|sel|ki|v|subtract|accum_en|accum_mode|load|first|"
           r"score_en|bit_sel)(\[|$)|^core\.ctl_")
GROUPS = [
    (r"^(config_chain|sck_sync|cs_sync|fe_)", "CTRL_FE"),
    (CTRL_RX, "CTRL_CORE"),
    (r".", "DATA"),
]
def group(q):
    q = q.lstrip('\\').strip()
    for rx, g in GROUPS:
        if re.search(rx, q): return g
def parse(fn):
    txt = open(fn).read()
    cells = {}
    for m in re.finditer(r'gf180mcu_fd_sc_mcu7t5v0__(\w+)\s+(\S+)\s*\((.*?)\);', txt, re.S):
        t, n, body = m.groups()
        pins = {p: net.strip() for p, net in re.findall(r'\.(\w+)\s*\(\s*([^()]*?)\s*\)', body)}
        cells[n] = (t, pins)
    outs = set()
    for m in re.finditer(r'^\s*output\s+(?:\[[^\]]*\]\s*)?(\S+?)\s*;', txt, re.M):
        outs.add(m.group(1))
    return txt, cells, outs

def analyse(fn):
    sys.setrecursionlimit(100000)
    txt, cells, pouts = parse(fn)
    isff = lambda t: t.startswith(("dff", "sdff", "lat", "icg"))
    drv, loads = {}, {}
    for n, (t, pins) in cells.items():
        for p, net in pins.items():
            if not net: continue
            if p in outp[t]: drv[net] = n
            else: loads.setdefault(net, []).append(n)
    grp = {}
    for n, (t, pins) in cells.items():
        if isff(t):
            q = pins.get("Q") or pins.get("GCLK") or ""
            grp[n] = group(q)
    isc = lambda g: g.startswith("CTRL")
    dest, src = {}, {}
    def D(c):
        if c in dest: return dest[c]
        dest[c] = set(); s = set()
        t, pins = cells[c]
        for p, net in pins.items():
            if p not in outp[t]: continue
            if re.sub(r'\[\d+\]$', '', net.lstrip('\\')) in pouts: s.add("PO")
            for l in loads.get(net, []):
                s |= {"CTRL" if isc(grp[l]) else grp[l]} if l in grp else D(l)
        dest[c] = s; return s
    def S(c):
        if c in src: return src[c]
        src[c] = set(); s = set()
        t, pins = cells[c]
        for p, net in pins.items():
            if p in outp[t] or not net: continue
            d = drv.get(net)
            if d is None: s.add("PI")
            elif d in grp: s.add(grp[d])
            else: s |= S(d)
        src[c] = s; return s
    ctrl, shared = set(), set()
    for c, (t, _) in cells.items():
        if c in grp:
            if isc(grp[c]): ctrl.add(c)
            continue
        if t.startswith(("tie", "fill", "tap", "endcap")): continue
        d = D(c)
        if d and d <= {"CTRL", "PO"}: ctrl.add(c)
        elif "CTRL" in d or "PO" in d: shared.add(c)
    A = lambda s: sum(area[cells[c][0]] for c in s)
    total = sum(area[t] for t, _ in cells.values())
    ffs = [c for c in ctrl if c in grp]
    fg = {}
    for c in ffs:
        q = cells[c][1].get("Q", "").lstrip("\\").strip(); k = re.sub(r"\s*\[\d+\]$", "", q)
        fg[k] = fg.get(k, 0) + 1
    allff = [c for c in grp]
    hist = {}
    for c in ctrl: hist[cells[c][0]] = hist.get(cells[c][0], 0) + 1
    return {"netlist": fn.split("/")[-1], "sha": hashlib.sha256(txt.encode()).hexdigest(),
            "chip_area": round(total, 4), "cells": len(cells), "chip_flops": len(allff), "chip_flop_area": round(A(allff), 4),
            "ctrl_cells": len(ctrl), "ctrl_area": round(A(ctrl), 4), "ctrl_flops": len(ffs), "ctrl_flop_groups": dict(sorted(fg.items())),
            "ctrl_flop_area": round(A(ffs), 4), "ctrl_logic_area": round(A(ctrl) - A(ffs), 4),
            "shared_cells": len(shared), "shared_area": round(A(shared), 4),
            "rest_area": round(total - A(ctrl) - A(shared), 4), "ctrl_hist": dict(sorted(hist.items()))}

if __name__ == "__main__":
    js = "--json" in sys.argv
    for f in sys.argv[1:]:
        if f == "--json": continue
        r = analyse(f)
        if js: print(json.dumps(r))
        else:
            print(f"{r['netlist']:30s} chip={r['chip_area']:10.1f} ctrl={r['ctrl_cells']:3d}/{r['ctrl_area']:8.1f} "
                  f"(ff {r['ctrl_flops']}/{r['ctrl_flop_area']:.1f}) shared={r['shared_cells']}/{r['shared_area']:.1f} rest={r['rest_area']:9.1f}")
            print("   ", r["ctrl_flop_groups"])
