#!/usr/bin/env python3
"""Parse KLayout .lyrdb DRC reports (and their run logs) into per-rule / per-cell / location summaries.
usage: parse_lyrdb.py <out.json> <report.lyrdb>...
For every report: total items, items per rule, per (rule, cell), the bbox of each rule's markers (um),
the number of rule categories defined, and from the sibling .log: rules/decks executed, layer polygon
counts the deck logged, run time, and any error lines."""
import json, re, sys, os
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

NUM = re.compile(r"-?\d+(?:\.\d+)?")

def coords(v):
    xs, ys = [], []
    nums = [float(x) for x in NUM.findall(v.split(":", 1)[-1])]
    for i in range(0, len(nums) - 1, 2):
        xs.append(nums[i]); ys.append(nums[i + 1])
    return xs, ys

def parse(p):
    root = ET.parse(p).getroot()
    ncat = sum(1 for _ in root.iter("category"))  # includes nested
    by_rule, by_rule_cell = Counter(), Counter()
    bbox = defaultdict(lambda: [1e18, 1e18, -1e18, -1e18])
    samples = defaultdict(list)
    items = root.find("items")
    for it in (items if items is not None else []):
        rule = (it.findtext("category") or "?").strip("'")
        cell = (it.findtext("cell") or "?").strip("'")
        by_rule[rule] += 1; by_rule_cell[(rule, cell)] += 1
        for v in it.iter("value"):
            xs, ys = coords(v.text or "")
            if xs:
                b = bbox[rule]
                b[0] = min(b[0], *xs); b[1] = min(b[1], *ys); b[2] = max(b[2], *xs); b[3] = max(b[3], *ys)
                if len(samples[rule]) < 5:
                    samples[rule].append((v.text or "")[:160])
    log = os.path.splitext(p)[0] + ".log"
    info = {}
    if os.path.exists(log):
        L = open(log, errors="replace").read()
        info["rules_executed"] = len(re.findall(r"Executing (?:rule|deck) ", L))
        lay = {}
        for m in re.finditer(r"(?:Memory Usage \([^)]*\) : )?(\w+) has (\d+) polygons", L):
            lay[m.group(1)] = int(m.group(2))
        info["layers_logged"] = len(lay)
        info["layers_nonzero"] = {k: v for k, v in lay.items() if v > 0}
        t = re.findall(r"DRC Total Run time ([\d.]+) seconds", L)
        info["run_time_s"] = float(t[-1]) if t else None
        info["error_lines"] = [l for l in L.splitlines() if re.search(r"\bERROR\b|Error|Exception", l) and not re.search(r"\[ERROR\] \S+ : ", l)][:10]
    return {
        "report": os.path.basename(p), "total": sum(by_rule.values()), "categories_defined": ncat,
        "by_rule": dict(sorted(by_rule.items())),
        "by_rule_cell": {f"{r} @ {c}": n for (r, c), n in sorted(by_rule_cell.items())},
        "bbox_um": {r: [round(x, 3) for x in b] for r, b in bbox.items()},
        "samples": dict(samples), "log": info,
    }

out = sys.argv[1]
res = [parse(p) for p in sys.argv[2:]]
json.dump(res, open(out, "w"), indent=1)
for r in res:
    lg = r["log"]
    print(f"{r['report']}: total={r['total']} rules_exec={lg.get('rules_executed')} "
          f"layers_nonzero={len(lg.get('layers_nonzero', {}))}/{lg.get('layers_logged')} t={lg.get('run_time_s')}s "
          f"errs={len(lg.get('error_lines', []))}  {r['by_rule']}")
