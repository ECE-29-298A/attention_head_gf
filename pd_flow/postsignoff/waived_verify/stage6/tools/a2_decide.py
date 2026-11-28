#!/usr/bin/env python3
"""Verifier stage 6, A.2: sort every hit of a2_refs.py by fixed rules; anything a rule does not cover is UNDECIDED.

usage: a2_decide.py <repo> <old> <new> <a2_refs.txt>
Rules (each one states why the hit is not a read of a deleted file):
  WORD     the token is the bare word "pdk" or "scripts" (an action input, a variable, a dictionary key, licence
           text) and the line has no "pdk/" or "scripts/" path;
  OUTPUT   the basename is a file the tool or test writes itself at run time (results.xml, metrics.csv, ...), and
           every deleted file of that name was a tracked copy under pd_flow/ or codex-reference/;
  COMMENT  the line is a comment ("//" key of src/config.json, or a # comment) or log text;
  SHUTTLE  TT-tools code that only the shuttle build runs (shuttle.py), never a project's CI.
"""
import os
import re
import subprocess
import sys

repo, old, new, refs = sys.argv[1:5]
deleted = subprocess.run(['git', '-C', repo, 'diff', '--name-only', '--no-renames', '--diff-filter=D', old, new],
                         capture_output=True, check=True).stdout.decode().splitlines()
by_base = {}
for p in deleted:
    by_base.setdefault(os.path.basename(p), []).append(p)
RUNTIME = {'results.xml', 'results.md', 'doc.typ', 'datasheet.pdf', 'metrics.csv', 'resolved.json',
           'drc_gf180mcuD.xml', 'drc_antenna.xml', 'drc_zero_area.xml', 'drc_pin_label_purposes_overlapping_drawing.xml',
           'magic_drc.tcl', 'RESULT', 'docker', 'README.txt'}
for b in sorted(RUNTIME):
    locs = by_base.get(b, [])
    outside = [p for p in locs if not p.startswith(('pd_flow/', 'codex-reference/'))]
    print(f'RUNTIME NAME {b}: {len(locs)} deleted copies, {len(outside)} outside pd_flow/ and codex-reference/ {outside}')
    if outside:
        RUNTIME.discard(b)
counts, undecided = {}, []
for line in open(refs):
    if not line.startswith('HIT '):
        continue
    m = re.match(r'HIT (.+?):(\d+): \[(.+?)\] (.*)$', line.rstrip('\n'))
    f, n, why, text = m.groups()
    cat = None
    if why in ('gone directory pdk', 'gone directory scripts') and not re.search(r'\b(pdk|scripts)/', text):
        cat = 'WORD'
    elif why.startswith('basename of a deleted file') and why[28:-1] in RUNTIME:
        cat = 'OUTPUT'
    elif f == 'src/config.json' and text.startswith('"//"'):
        cat = 'COMMENT'
    elif text.startswith('#') or 'logger.' in text:
        cat = 'COMMENT'
    elif f == 'shuttle.py':
        cat = 'SHUTTLE'
    if cat is None:
        undecided.append(line.rstrip('\n'))
    else:
        counts[cat] = counts.get(cat, 0) + 1
for k in sorted(counts):
    print(f'{k:8s} {counts[k]}')
for u in undecided:
    print('UNDECIDED ' + u)
print(f'A2_DECIDE: {sum(counts.values())} hits sorted by rule, {len(undecided)} undecided')
