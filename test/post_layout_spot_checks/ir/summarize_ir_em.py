"""Summarize run_ir_em.sh: worst IR drop per run and worst EM current against the tech LEF's DC limits.

usage: summarize_ir_em.py <out_dir> <tech.lef>
EM is bounded pessimistically: each segment's current is divided by the layer's MINIMUM width (the power
rails and straps are wider), and each via segment is taken as a single cut. Gated: worst IR drop < 1% of
VDD and worst EM use < 100% of the limit.
"""
import csv
import glob
import os
import re
import sys

out, tlef = sys.argv[1], sys.argv[2]
tl = open(tlef).read()
minw = {m.group(1): float(m.group(2)) for m in re.finditer(r'LAYER (Metal\d)\s.*?\n\s+WIDTH ([\d.]+)', tl, re.S)}
metal_dc = float(re.search(r'LAYER Metal1\b.*?DCCURRENTDENSITY AVERAGE ([\d.]+)', tl, re.S).group(1))
via_dc = float(re.search(r'LAYER Via1\b.*?DCCURRENTDENSITY AVERAGE ([\d.]+)', tl, re.S).group(1))
fail = []
print(f"{'run':26s} {'power mW':>9s} {'VPWR drop uV':>13s} {'VGND drop uV':>13s} {'% of VDD':>9s}")
for f in sorted(glob.glob(os.path.join(out, '*.log'))):
    text = open(f).read()
    name = os.path.basename(f)[:-4]
    vdd = {'ss': 3.0, 'tt': 3.3, 'ff': 3.6}[name[:2]]
    drops = [float(x) for x in re.findall(r'Worstcase IR drop:\s*(\S+)', text)]
    power = re.search(r'^Total\s+\S+\s+\S+\s+\S+\s+(\S+)', text, re.M)
    if len(drops) != 2 or not power:
        fail.append(f'{name}: analysis incomplete')
        continue
    pct = 100 * max(drops) / vdd
    print(f'{name:26s} {float(power.group(1)) * 1e3:9.2f} {drops[0] * 1e6:13.1f} {drops[1] * 1e6:13.1f} {pct:9.4f}')
    if pct >= 1:
        fail.append(f'{name}: IR drop {pct:.3f}% of VDD')
worst = {}
for f in glob.glob(os.path.join(out, '*_em.csv')):
    for r in csv.DictReader(open(f)):
        i = abs(float(r['Current']))
        a, b = r['Node0 Layer'], r['Node1 Layer']
        key = a if a == b else f'via {a}-{b}'
        if i > worst.get(key, (0, ''))[0]:
            worst[key] = (i, os.path.basename(f))
print(f'== EM (DC limits from the tech LEF: metal {metal_dc} mA/um, via {via_dc} mA/cut)')
if not worst:
    fail.append('no EM output')
for key, (i, f) in sorted(worst.items()):
    ma = i * 1e3
    use = 100 * (ma / via_dc if key.startswith('via') else ma / minw[key] / metal_dc)
    print(f'  {key:20s} worst {ma:.4f} mA -> {use:5.2f}% of the limit  ({f})')
    if use >= 100:
        fail.append(f'{key}: EM {use:.1f}%')
for x in fail:
    print('FAIL', x)
print('== IR/EM', 'FAIL' if fail else 'PASS')
sys.exit(1 if fail else 0)
