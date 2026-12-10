"""Summarize run_ir_em.sh: worst IR drop and worst EM current.

Worst IR drop per run, and worst EM current against the tech LEF's DC
limits.

usage: summarize_ir_em.py <out_dir> <tech.lef>
EM is bounded pessimistically: each segment's current is divided by the
layer's MINIMUM width (the power rails and straps are wider), and each via
segment is taken as a single cut. Gated: worst IR drop < 1% of VDD and
worst EM use < 100% of the limit.
"""
import csv
import glob
import os
import re
import sys

output_directory, tech_lef_path = sys.argv[1], sys.argv[2]
tech_lef = open(tech_lef_path).read()
# Minimum width of each metal layer, in um.
minimum_width = {}
for layer in re.finditer(r'LAYER (Metal\d)\s.*?\n\s+WIDTH ([\d.]+)', tech_lef,
                         re.S):
    minimum_width[layer.group(1)] = float(layer.group(2))
metal_dc_limit = float(re.search(
    r'LAYER Metal1\b.*?DCCURRENTDENSITY AVERAGE ([\d.]+)', tech_lef,
    re.S).group(1))
via_dc_limit = float(re.search(
    r'LAYER Via1\b.*?DCCURRENTDENSITY AVERAGE ([\d.]+)', tech_lef,
    re.S).group(1))
failures = []
print(f"{'run':26s} {'power mW':>9s} {'VPWR drop uV':>13s} "
      f"{'VGND drop uV':>13s} {'% of VDD':>9s}")
for log_path in sorted(glob.glob(os.path.join(output_directory, '*.log'))):
    text = open(log_path).read()
    run_name = os.path.basename(log_path)[:-4]
    # The supply voltage of the run's corner (ss/tt/ff).
    supply_voltage = {'ss': 3.0, 'tt': 3.3, 'ff': 3.6}[run_name[:2]]
    drops = []
    for drop in re.findall(r'Worstcase IR drop:\s*(\S+)', text):
        drops.append(float(drop))
    power = re.search(r'^Total\s+\S+\s+\S+\s+\S+\s+(\S+)', text, re.M)
    if len(drops) != 2 or not power:
        failures.append(f'{run_name}: analysis incomplete')
        continue
    drop_percent = 100 * max(drops) / supply_voltage
    print(f'{run_name:26s} {float(power.group(1)) * 1e3:9.2f} '
          f'{drops[0] * 1e6:13.1f} {drops[1] * 1e6:13.1f} '
          f'{drop_percent:9.4f}')
    if drop_percent >= 1:
        failures.append(f'{run_name}: IR drop {drop_percent:.3f}% of VDD')
# Layer (or via) -> (worst current in A, file it came from).
worst_current = {}
for csv_path in glob.glob(os.path.join(output_directory, '*_em.csv')):
    for row in csv.DictReader(open(csv_path)):
        current = abs(float(row['Current']))
        layer_0, layer_1 = row['Node0 Layer'], row['Node1 Layer']
        key = layer_0 if layer_0 == layer_1 else f'via {layer_0}-{layer_1}'
        if current > worst_current.get(key, (0, ''))[0]:
            worst_current[key] = (current, os.path.basename(csv_path))
print(f'== EM (DC limits from the tech LEF: metal {metal_dc_limit} mA/um, '
      f'via {via_dc_limit} mA/cut)')
if not worst_current:
    failures.append('no EM output')
for key, (current, csv_name) in sorted(worst_current.items()):
    milliamps = current * 1e3
    if key.startswith('via'):
        use_percent = 100 * (milliamps / via_dc_limit)
    else:
        use_percent = 100 * (milliamps / minimum_width[key] / metal_dc_limit)
    print(f'  {key:20s} worst {milliamps:.4f} mA -> {use_percent:5.2f}% of '
          f'the limit  ({csv_name})')
    if use_percent >= 100:
        failures.append(f'{key}: EM {use_percent:.1f}%')
for failure in failures:
    print('FAIL', failure)
print('== IR/EM', 'FAIL' if failures else 'PASS')
sys.exit(1 if failures else 0)
