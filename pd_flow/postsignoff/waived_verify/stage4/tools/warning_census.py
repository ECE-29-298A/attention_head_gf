#!/usr/bin/env python3
"""Stage 3 (item 7): every warning of a candidate harden against the reference's, from three sources:
  (1) final/metrics.json flow__warnings__count* and flow__errors__count* keys;
  (2) the run's warning.log (LibreLane's collected warnings), lines classified by message text with numbers masked;
  (3) every *.log file of every step: tool message ids "[WARNING XXX-NNNN]" / "[ERROR XXX-NNNN]" (OpenROAD/OpenSTA
      style), "Warning:" lines (Yosys/Magic/KLayout style), counted per (step name, id) as lines.
Prints what was added, removed or changed in count. Exit 0 always (a census, judged in the review).
usage: warning_census.py <ref_run> <cand_run>
"""
import collections, glob, json, os, re, sys

ID = re.compile(r'\[(WARNING|ERROR|CRITICAL)\s+([A-Z]+-\d+)\]')
GEN = re.compile(r'^\s*(?:\[[\d:]+\]\s+)?(Warning|WARNING|warning)\b[: ]')


def mask(s):
    s = re.sub(r'/[^\s\'",;:)]+', '<path>', s)
    s = re.sub(r'\b\d+(\.\d+)?(e-?\d+)?\b', '<n>', s)
    return re.sub(r'\s+', ' ', s).strip()[:160]


def census(run):
    m = json.load(open(os.path.join(run, 'final', 'metrics.json')))
    met = {k: v for k, v in m.items() if k.startswith('flow__warnings__count') or k.startswith('flow__errors__count')}
    wl = collections.Counter()
    p = os.path.join(run, 'warning.log')
    if os.path.exists(p):
        for l in open(p, errors='replace'):
            if l.strip():
                wl[mask(l)] += 1
    steps = collections.Counter()
    for d in glob.glob(os.path.join(run, '[0-9]*-*')):
        name = re.sub(r'^\d+-', '', os.path.basename(d))
        for lp in glob.glob(os.path.join(d, '**', '*.log'), recursive=True):
            for l in open(lp, errors='replace'):
                mm = ID.search(l)
                if mm:
                    steps[(name, mm.group(1) + ' ' + mm.group(2))] += 1
                elif GEN.search(l):
                    steps[(name, 'generic ' + mask(l)[:90])] += 1
    return met, wl, steps


def cmp(label, a, b):
    keys = sorted(set(a) | set(b), key=str)
    ch = [(k, a.get(k, 0), b.get(k, 0)) for k in keys if a.get(k, 0) != b.get(k, 0)]
    print(f'{label}: {len(keys)} classes; {len(ch)} differ')
    for k, x, y in ch:
        tag = 'ADDED' if x == 0 else 'REMOVED' if y == 0 else 'COUNT'
        print(f'   {tag:7s} {x:>5} -> {y:<5} {k}')
    return ch


def main():
    ref, cand = sys.argv[1], sys.argv[2]
    mr, wr, sr = census(ref)
    mc, wc, sc = census(cand)
    print(f'reference {ref}\ncandidate {cand}')
    cmp('(1) metrics flow__warnings/errors__count*', mr, mc)
    cmp('(2) warning.log lines (numbers and paths masked)', wr, wc)
    cmp('(3) step-log message lines per (step, id)', sr, sc)
    tr = collections.Counter(); tc = collections.Counter()
    for (s, i), n in sr.items():
        tr[i] += n
    for (s, i), n in sc.items():
        tc[i] += n
    cmp('(3b) step-log message lines per id (all steps)', tr, tc)


if __name__ == '__main__':
    main()
