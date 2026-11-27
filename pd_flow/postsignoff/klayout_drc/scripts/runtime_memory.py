#!/usr/bin/env python3
"""Runtime and memory of the in-flow KLayout DRC.
usage: runtime_memory.py <shipped run> <patched run> <memcur.log> <harden console log>
  runtime: sum of step runtime.txt with and without the check, and the KLayout.DRC / Checker.KLayoutDRC steps
  memory:  container cgroup memory.current (includes page cache), sampled at 10 Hz inside the container,
           attributed to the step running at that time (step starts from the console log)"""
import datetime, glob, os, re, sys

shipped, patched, memlog, console = sys.argv[1:5]

def runtimes(run):
    out = {}
    for f in glob.glob(f'{run}/*/runtime.txt'):
        h, m, s = open(f).read().strip().split(':')
        name = re.sub(r'^\d+-', '', os.path.basename(os.path.dirname(f)))  # step numbers shift
        out[name] = out.get(name, 0) + int(h) * 3600 + int(m) * 60 + float(s)
    return out

a, b = runtimes(shipped), runtimes(patched)
print(f'runtime: shipped {len(a)} steps {sum(a.values()):.1f} s; patched {len(b)} steps {sum(b.values()):.1f} s; '
      f'added {sum(b.values()) - sum(a.values()):+.1f} s')
for k in sorted(set(b) - set(a)):
    print(f'  new step {k}: {b[k]:.1f} s')

samples = []
for line in open(memlog):
    p = line.split()
    if len(p) == 2 and p[1].isdigit():
        samples.append((float(p[0]), int(p[1]) / 1048576))
day = datetime.datetime.fromtimestamp(samples[0][0], datetime.timezone.utc).date()
starts, last = [], None
for line in open(console):
    m = re.match(r'\[(\d\d):(\d\d):(\d\d)\]', line)
    if m:
        last = datetime.datetime(day.year, day.month, day.day, *map(int, m.groups()),
                                 tzinfo=datetime.timezone.utc).timestamp()
    s = re.search(r"Running '([^']+)'", line)
    if s and last is not None:
        starts.append((last, s.group(1)))

def step(t):
    cur = '(start-up)'
    for st, n in starts:
        if st <= t + 0.5:
            cur = n
        else:
            break
    return cur

peak = {}
for t, mem in samples:
    n = step(t)
    peak[n] = max(peak.get(n, 0), mem)
print(f'memory: {len(samples)} samples over {samples[-1][0] - samples[0][0]:.1f} s; '
      f'max sampled {max(m for _, m in samples):.0f} MiB')
for n, mem in sorted(peak.items(), key=lambda x: -x[1])[:8]:
    print(f'  {mem:6.0f} MiB  {n}')
print(f'  KLayout.DRC step: {peak.get("KLayout.DRC", 0):.0f} MiB')
m = re.search(r'cgroup memory.peak (\d+)', open(console).read())
if m:
    print(f'cgroup memory.peak of the whole harden: {int(m.group(1)) / 1048576:.0f} MiB')
