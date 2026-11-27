#!/usr/bin/env python3
"""collect.py: attempts.json from shipped_flow/*.cone.json + stat.json, descriptions.json, verify results
(runs/verify_main.txt). Δ against the golden shipped text g00_golden (39,632.1408 um2, netlist f2e8ad43)."""
import json, os, glob, re
H = os.path.dirname(os.path.abspath(__file__))
desc = json.load(open(os.path.join(H, "descriptions.json")))
ver = {}
vf = os.path.join(H, "runs", "verify_main.txt")
if os.path.exists(vf):
    for l in open(vf):
        if l.strip(): ver[l.split()[0]] = l.strip()
g = json.load(open(os.path.join(H, "shipped_flow", "g00_golden.cone.json")))
gs = json.load(open(os.path.join(H, "shipped_flow", "g00_golden.stat.json")))
top = lambda d: d.get("design") or next(iter(d["modules"].values()))
GA = top(gs)["area"]
rows = []
for f in sorted(glob.glob(os.path.join(H, "shipped_flow", "*.cone.json"))):
    n = os.path.basename(f)[:-len(".cone.json")]
    try:
        c = json.load(open(f)); st = top(json.load(open(f.replace(".cone.json", ".stat.json"))))
    except Exception:
        continue
    base, _, var = n.partition("~")
    seq = sum(v for k, v in st.get("num_cells_by_type", {}).items() if "dff" in k)
    rows.append({"name": n, "base": base, "variant": var or "base",
                 "description": desc.get(base, "") + (f" + cosmetic {var} ({desc.get('~' + var, '')})" if var else ""),
                 "context": "wc_ref2 (x0 + divider c06 + mac_unit c09), shipped-flow Yosys.Synthesis",
                 "chip_area_um2": top(json.load(open(f.replace(".cone.json", ".stat.json"))))["area"],
                 "chip_delta_um2": round(st["area"] - GA, 4), "cells": st["num_cells"], "chip_dff": seq,
                 "ctrl_cone_um2": c["ctrl_area"], "ctrl_delta_um2": round(c["ctrl_area"] - g["ctrl_area"], 4),
                 "ctrl_flops": c["ctrl_flops"], "ctrl_logic_um2": c["ctrl_logic_area"], "shared_um2": c["shared_area"],
                 "rest_um2": c["rest_area"], "netlist_sha256": c["sha"],
                 "verification": ver.get(base, "") if not var else "cosmetic variant (noise band only)"})
json.dump(rows, open(os.path.join(H, "attempts.json"), "w"), indent=1)
print(len(rows), "rows")
