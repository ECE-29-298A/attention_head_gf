"""Functional coverage from Verilator user-coverage points (cover statements in the fcov monitors).

Groups points by monitor module and instance path; merges several .dat files (summed counts).
Usage: functional_coverage.py [--misses] file.dat [...]
"""
import re
import sys
from collections import defaultdict

misses = "--misses" in sys.argv
pts = defaultdict(int)
for path in [a for a in sys.argv[1:] if not a.startswith("--")]:
    for line in open(path, encoding="latin-1"):
        m = re.match(r"C '(.*)' (\d+)$", line.rstrip("\n"))
        if not m:
            continue
        f = dict(kv.split("\x02", 1) for kv in m.group(1).split("\x01") if "\x02" in kv)
        if f.get("t") != "user":
            continue
        mod = f.get("page", "").split("/")[-1]
        hier = f.get("h", "")
        inst = hier.rsplit(".fcov.", 1)[0] if ".fcov." in hier else hier
        pts[(mod, inst, hier.split(".fcov.")[-1])] += int(m.group(2))
groups = defaultdict(lambda: [0, 0, []])
for (mod, inst, name), c in pts.items():
    sub = "cross" if name.startswith("x_cross") else ("chip" if name in ("x_cmd", "x_cont") else "base")
    g = groups[(mod, inst, sub)]
    g[1] += 1
    g[0] += c > 0
    if c == 0:
        g[2].append(name)
for (mod, inst, sub), (hit, tot, miss) in sorted(groups.items()):
    print(f"{mod:16} {sub:5} {inst:45} {hit:4}/{tot:<4} {100 * hit / tot:6.1f}%")
    if misses and miss:
        print("      missed:", ", ".join(sorted(miss)))
