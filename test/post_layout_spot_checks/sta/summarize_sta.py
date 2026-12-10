"""Summarize run_sta.sh's logs; exit 1 if a gated check fails.

Gated (coupling factor 1, the flow's setting): check_setup and the violator report are empty, there are no
recovery/removal paths, and min-pulse-width, setup and hold slack are >= 0 at all 9 corners. With coupling
0 and 2, setup and hold slack must stay >= 0; slew/cap violators there are reported but not gated.
"""
import collections
import glob
import os
import re
import sys

out = sys.argv[1]
fail = []
rows = []
for f in sorted(glob.glob(os.path.join(out, '*.crf*.log'))):
    name = os.path.basename(f)
    corner, crf = re.match(r'(.*)\.crf(\d)\.log', name).groups()
    text = open(f).read()
    def num(pattern):
        m = re.search(pattern, text)
        return float(m.group(1)) if m else None
    setup = num(r'worst slack max (\S+)')
    hold = num(r'worst slack min (\S+)')
    m = re.search(r'--- worst min pulse width check(.*?)--- worst setup', text, re.S)
    mm = re.search(r'(-?[\d.]+)\s+slack \((MET|VIOLATED)\)', m.group(1)) if m else None
    mpw = float(mm.group(1)) if mm else None
    sect = re.search(r'--- check_setup.*?\n(.*?)--- recovery', text, re.S).group(1)
    extra = [l for l in sect.splitlines() if l.strip() and not l.startswith('---')]
    violated = sum('VIOLATED' in l for l in extra)
    recrem = re.search(r'--- recovery/removal paths\n(.*?)---', text, re.S).group(1).strip()
    errors = [l for l in text.splitlines() if l.startswith('Error')]
    rows.append((corner, crf, setup, hold, mpw, violated, len(extra), recrem))
    if errors or setup is None or hold is None:
        fail.append(f'{name}: STA did not finish ({errors[:1]})')
        continue
    if setup < 0 or hold < 0:
        fail.append(f'{name}: setup {setup} hold {hold}')
    if crf == '1':
        if extra:
            fail.append(f'{name}: check_setup/violators not empty ({len(extra)} lines)')
        if recrem != 'No paths found.':
            fail.append(f'{name}: recovery/removal paths found')
        if mpw is None or mpw < 0:
            fail.append(f'{name}: min pulse width slack {mpw}')
print(f"{'corner':18s} {'coupling':>8s} {'setup ns':>9s} {'hold ns':>8s} {'MPW ns':>7s} {'slew/cap violators':>18s}")
for corner, crf, setup, hold, mpw, violated, nextra, recrem in sorted(rows):
    print(f'{corner:18s} {crf + "x":>8s} {setup:9.2f} {hold:8.3f} {mpw:7.2f} {violated:18d}')
print('recovery/removal:', ', '.join(sorted({r[7] for r in rows})))
print('== glitch window at the decoded output pins (latest minus earliest arrival from the state flops)')
for f in sorted(glob.glob(os.path.join(out, 'glitch_*.log'))):
    paths = collections.defaultdict(list)
    cur = None
    for line in open(f):
        if line.startswith('Q '):
            cur = line.split()[1:]
        m = re.match(r'^(uo_out\[1\]|uio_oe\[1\])\s+\(output\)\s+([-\d.]+)\s+([-\d.]+)', line)
        if m and cur:
            paths[cur[0]].append(float(m.group(3)))
    corner = os.path.basename(f)[7:-4]
    for pin, v in paths.items():
        print(f'  {corner:14s} {pin:10s} {len(v)} paths, arrivals {min(v):.2f} to {max(v):.2f} ns: '
              f'widest possible glitch {max(v) - min(v):.2f} ns')
    if len(paths) != 2:
        fail.append(f'{f}: arrivals missing')
for x in fail:
    print('FAIL', x)
print('== STA', 'FAIL' if fail else 'PASS')
sys.exit(1 if fail else 0)
