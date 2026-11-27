#!/usr/bin/env python3
"""Tiny VCD query tool: vcdq.py file.vcd 'regex' [t1 t2 ...]  (times in ps; value after all changes at t)
With no times, prints every change of the matching signals."""
import re, sys, bisect

def parse(path):
    names = {}   # code -> [fullname]
    width = {}
    scope = []
    changes = {}  # code -> [(t, val)]
    t = 0
    with open(path) as f:
        it = iter(f)
        for line in it:
            s = line.strip()
            if s.startswith('$scope'):
                scope.append(s.split()[2])
            elif s.startswith('$upscope'):
                scope.pop()
            elif s.startswith('$var'):
                p = s.split()
                code, ref = p[3], p[4]
                if len(p) > 6 and p[5].startswith('['):
                    ref += p[5]
                names.setdefault(code, []).append('.'.join(scope + [ref]))
                width[code] = int(p[2])
            elif s.startswith('$enddefinitions'):
                break
        for line in it:
            s = line.strip()
            if not s:
                continue
            c = s[0]
            if c == '#':
                t = int(s[1:])
            elif c in '01xzXZ':
                changes.setdefault(s[1:], []).append((t, c.lower()))
            elif c in 'bB':
                v, code = s[1:].split()
                changes.setdefault(code, []).append((t, v.lower()))
    return names, width, changes

def value_at(ch, t):
    """Value after all changes at time <= t."""
    if not ch:
        return '?'
    i = bisect.bisect_right([c[0] for c in ch], t)
    return ch[i-1][1] if i else 'x(init)'

if __name__ == '__main__':
    names, width, changes = parse(sys.argv[1])
    rx = re.compile(sys.argv[2])
    times = [int(x) for x in sys.argv[3:]]
    sel = sorted(((n, code) for code, ns in names.items() for n in ns if rx.search(n)))
    for n, code in sel:
        ch = changes.get(code, [])
        if times:
            print(f"{n:70s} " + ' '.join(f"{value_at(ch, t):>6s}" for t in times))
        else:
            print(n, ' '.join(f"{t}:{v}" for t, v in ch[:60]))
