#!/usr/bin/env python3
"""HPWL (cell-centre bounding box, um) of named nets in frozen placements, for checking that a placement edit does
not lengthen nets near the slew limit.  usage: hpwl_cmp.py <s32_def> <net_list_file|-> <placement_dir> [...]
The net list holds one net per line (first column); '-' reads the 40 worst max_ss nets of a net report TSV
given as NR=<tsv>."""
import sys, os, json, csv
REPO = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(REPO, 'pd_flow', 'chip_partition_b', 'tools'))
from defnets import nets  # noqa: E402
from pdlib import lef_sizes  # noqa: E402
s32, lst, pdirs = sys.argv[1], sys.argv[2], sys.argv[3:]
L = lef_sizes(); N = nets(s32)
if lst == '-':
    rows = list(csv.DictReader(open(os.environ['NR']), delimiter='\t'))
    names = [r['net'] for r in sorted(rows, key=lambda r: -float(r['worst_slew']))[:40]]
else:
    names = [l.split()[0] for l in open(lst) if l.strip() and not l.startswith('#')]
P = [json.load(open(os.path.join(d, 'placement.json')))['cells'] for d in pdirs]
def hp(Pc, net):
    pts = [(Pc[i]['x'] + L[Pc[i]['master']][0] / 2, Pc[i]['y']) for i, _ in N.get(net, []) if i in Pc]
    if len(pts) < 2: return 0.0
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return round(max(xs) - min(xs) + max(ys) - min(ys), 1)
print('net'.ljust(28) + ''.join(os.path.basename(d.rstrip('/')).rjust(12) for d in pdirs))
for n in names:
    v = [hp(Pc, n) for Pc in P]
    flag = ' <' if any(x > v[0] + 2 for x in v[1:]) else ''
    print(n.ljust(28) + ''.join(f'{x:12.1f}' for x in v) + flag)
