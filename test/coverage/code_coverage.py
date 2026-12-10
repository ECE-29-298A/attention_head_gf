"""Summarise Verilator coverage.dat files: src/ points only, per source file and point type.

A point is identified by its full key (file, line, column, type, comment, hierarchy), so each
instance counts separately (Verilator's default). Counts of several .dat files are summed
(merged runs). Usage: code_coverage.py [--uncovered] file.dat [file.dat ...]
"""
import re
import sys
from collections import defaultdict

show = "--uncovered" in sys.argv
files = [a for a in sys.argv[1:] if a != "--uncovered"]
points = defaultdict(int)
for path in files:
    for line in open(path, encoding="latin-1"):
        m = re.match(r"C '(.*)' (\d+)$", line.rstrip("\n"))
        if not m:
            continue
        fields = dict(kv.split("\x02", 1) for kv in m.group(1).split("\x01") if "\x02" in kv)
        if "/src/" not in fields.get("f", "") and not fields.get("f", "").startswith("src/"):
            continue
        key = (fields["f"].split("/src/")[-1], int(fields.get("l", 0)), fields.get("n", ""),
               fields.get("t", ""), fields.get("o", ""), fields.get("h", ""))
        points[key] += int(m.group(2))

TYPES = ("line", "branch", "expr", "toggle")
table = defaultdict(lambda: [0, 0])
for (f, l, n, t, o, h), c in points.items():
    for k in ((f, t), ("ALL", t)):
        table[k][1] += 1
        table[k][0] += c > 0
srcs = sorted({f for f, _ in table if f != "ALL"}) + ["ALL"]
print(f"{'file':26}" + "".join(f"{t:>20}" for t in TYPES))
for f in srcs:
    row = ""
    for t in TYPES:
        hit, tot = table.get((f, t), (0, 0))
        row += f"{(f'{hit}/{tot} {100*hit/tot:5.1f}%' if tot else '-'):>20}"
    print(f"{f:26}{row}")
if show:
    for (f, l, n, t, o, h), c in sorted(points.items()):
        if c == 0:
            print(f"UNCOVERED {t:7} {f}:{l} {o}  [{h}]")
