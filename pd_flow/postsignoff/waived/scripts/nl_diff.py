#!/usr/bin/env python3
"""Instance-level difference of two gate-level netlists (same flow, two steps or two runs).

usage: nl_diff.py <before.nl.v> <after.nl.v> [--json out.json]
Prints resized instances (master change), added and removed instances with LEF area deltas (um2),
grouped by master change. Area source: the PDK standard-cell LEF (SIZE x BY y).
"""
import json, re, sys
PDKV = '/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee'
LEF = PDKV + '/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lef/gf180mcu_fd_sc_mcu7t5v0.lef'
area = {}
cur = None
for line in open(LEF):
    m = re.match(r'\s*MACRO\s+(\S+)', line)
    if m:
        cur = m.group(1)
    m = re.match(r'\s*SIZE\s+([\d.]+)\s+BY\s+([\d.]+)', line)
    if m and cur:
        area[cur] = float(m.group(1)) * float(m.group(2))


def insts(path):
    txt = open(path).read()
    res = {}
    for m in re.finditer(r'^\s*(gf180mcu_\S+)\s+(\\?\S+)\s*\(', txt, re.M):
        res[m.group(2).lstrip('\\')] = m.group(1)
    return res


a, b = insts(sys.argv[1]), insts(sys.argv[2])
short = lambda c: c.replace('gf180mcu_fd_sc_mcu7t5v0__', '')
resized = {k: (a[k], b[k]) for k in a if k in b and a[k] != b[k]}
added = {k: b[k] for k in b if k not in a}
removed = {k: a[k] for k in a if k not in b}
groups = {}
for k, (x, y) in resized.items():
    groups.setdefault((short(x), short(y)), []).append(k)
tot_r = sum(area[y] - area[x] for x, y in resized.values())
tot_a = sum(area[v] for v in added.values())
tot_d = sum(area[v] for v in removed.values())
print(f'resized {len(resized)} (+{tot_r:.2f} um2), added {len(added)} (+{tot_a:.2f}), removed {len(removed)} (-{tot_d:.2f}); net {tot_r + tot_a - tot_d:+.2f} um2')
for (x, y), ks in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    print(f'  {x:>10} -> {y:<10} x{len(ks):3d}  each {area["gf180mcu_fd_sc_mcu7t5v0__" + y] - area["gf180mcu_fd_sc_mcu7t5v0__" + x]:+7.2f}  e.g. {" ".join(sorted(ks)[:6])}')
ac = {}
for v in added.values():
    ac[short(v)] = ac.get(short(v), 0) + 1
print('  added masters:', ac)
if '--json' in sys.argv:
    json.dump({'resized': resized, 'added': added, 'removed': removed,
               'area': {'resized': tot_r, 'added': tot_a, 'removed': tot_d}}, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=0)
