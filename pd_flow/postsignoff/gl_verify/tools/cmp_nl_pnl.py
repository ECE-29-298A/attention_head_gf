#!/usr/bin/env python3
"""Compare a .nl.v and a .pnl.v netlist: same instances, same types, same non-power pin connections."""
import sys, importlib.util, os
spec = importlib.util.spec_from_file_location("nltool", os.path.join(os.path.dirname(__file__), "nltool.py"))
nt = importlib.util.module_from_spec(spec); spec.loader.exec_module(nt)
PWR = {"VDD", "VSS", "VNW", "VPW"}
def key(path):
    insts, assigns = nt.parse(path)
    d = {}
    for c, n, p in insts:
        d[n] = (c, tuple(sorted((k, v) for k, v in p.items() if k not in PWR)))
    return d, sorted(assigns)
a, aa = key(sys.argv[1]); b, ba = key(sys.argv[2])
fill = lambda d: {k: v for k, v in d.items() if not any(s in v[0] for s in ("__fill", "__endcap", "__filltie"))}
fa, fb = fill(a), fill(b)
print("instances (non-fill): nl", len(fa), "pnl", len(fb))
diff = [k for k in set(fa) | set(fb) if fa.get(k) != fb.get(k)]
print("differing instances:", len(diff), diff[:10])
print("assigns equal:", aa == ba, len(aa), len(ba))
