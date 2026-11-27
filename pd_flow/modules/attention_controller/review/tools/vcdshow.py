#!/usr/bin/env python3
"""Print selected signals of a VCD per timestep. usage: vcdshow.py file.vcd pat1 pat2 ..."""
import sys, re
f = open(sys.argv[1]); pats = sys.argv[2:]
ids = {}; scope = []; vals = {}; times = []; rows = []
cur = {}
for line in f:
    t = line.split()
    if not t: continue
    if t[0] == '$scope': scope.append(t[2])
    elif t[0] == '$upscope': scope.pop()
    elif t[0] == '$var':
        name = '.'.join(scope[1:] + [t[4]])
        if any(re.search(p, name) for p in pats): ids.setdefault(t[3], []).append(name)
    elif t[0].startswith('#'):
        if cur: rows.append(dict(cur))
        cur['#'] = t[0]
    elif t[0][0] in 'bB':
        if t[1] in ids:
            for n in ids[t[1]]: cur[n] = t[0][1:]
    elif t[0][0] in '01xz' and len(t) == 1:
        if t[0][1:] in ids:
            for n in ids[t[0][1:]]: cur[n] = t[0][0]
rows.append(dict(cur))
names = sorted({n for v in ids.values() for n in v})
for n in names:
    print(f"{n:40s} " + " ".join(str(int(r[n], 2)) if n in r and set(r[n]) <= {'0','1'} else (r.get(n, '-')) for r in rows))
