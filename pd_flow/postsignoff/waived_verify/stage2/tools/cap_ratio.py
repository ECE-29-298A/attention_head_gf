#!/usr/bin/env python3
"""Wire-cap ratio of signoff RCX (SPEF D_NET total) to the flow's PnR estimates (report_net Wire capacitance
from or_estimate.tcl), per net, for a run. usage: cap_ratio.py <run_dir> <rc: max|nom|min> <est nets.rpt> [label]"""
import re, sys, os, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib
run, rc, rpt = sys.argv[1:4]
label = sys.argv[4] if len(sys.argv) > 4 else rpt
tot, _ = wvlib.read_spef(os.path.join(run, 'final', 'spef', rc, f'tt_um_attention_head_gf.{rc}.spef'))
defn = wvlib.read_def_nets(os.path.join(run, 'final', 'def', 'tt_um_attention_head_gf.def'))
est, cur = {}, None
for l in open(rpt):
    m = re.match(r'^Net (\S+)', l)
    if m:
        cur = m.group(1)
    m = re.match(r'^ Wire capacitance: ([0-9.eE+-]+)', l)
    if m and cur:
        est[cur] = float(m.group(1))
rows = [(n, est[n], tot[n], defn.get(n, {}).get('len_um', 0)) for n in est if n in tot and est[n] > 0 and 'clk' not in n]
r = [b / a for _, a, b, _ in rows]
print(f'{label}: nets {len(rows)}  RCX/est wire cap: p10 {statistics.quantiles(r, n=10)[0]:.2f} '
      f'median {statistics.median(r):.2f} p90 {statistics.quantiles(r, n=10)[-1]:.2f} '
      f'sum ratio {sum(b for _, _, b, _ in rows) / sum(a for _, a, _, _ in rows):.2f}')
L = [l for *_, l in rows if l > 0]
cpl = [b / l * 1000 for _, _, b, l in rows if l > 20]
epl = [a / l * 1000 for _, a, _, l in rows if l > 20]
print(f'   per routed um (nets > 20 um): RCX median {statistics.median(cpl):.3f} fF/um, est median {statistics.median(epl):.3f} fF/um')
