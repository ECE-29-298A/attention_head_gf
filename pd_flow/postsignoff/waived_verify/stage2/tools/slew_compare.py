#!/usr/bin/env python3
"""Per-net worst slew under several parasitic models, from full report_check_types dumps (probe limit ~0).
usage: slew_compare.py <run_dir> <csv_out> label=probe.rpt [label=probe.rpt ...]
The first label is the reference column for ratios (use the signoff RCX dump). Nets are those of the run's final
netlist; a pin missing from a dump (cell not present at that step) leaves the cell empty. Clock nets are tagged."""
import sys, os, csv, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib, extract_violations as ev
run, out = sys.argv[1], sys.argv[2]
cols = [a.split('=', 1) for a in sys.argv[3:]]
R = ev.load_run(run, 'max_ss_125C_3v00', cache=os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache'))
nets = ev.build_nets(R); p2n = ev.pin_to_net(R)
per = {}
for lab, path in cols:
    chk = wvlib.read_checks_rpt(path, whole_file=True)
    d = {}
    for pin, lim, s, sl in chk['slew']:
        n = p2n.get(wvlib.unescape_report_name(pin))
        if n is None:
            continue
        d[n] = max(d.get(n, 0.0), s)
    per[lab] = d
labs = [l for l, _ in cols]
rows = []
for n, e in nets.items():
    if not e['drivers']:
        continue
    di, dp, dc = e['drivers'][0]
    vals = [per[l].get(n) for l in labs]
    if all(v is None for v in vals):
        continue
    rows.append([n, di, dc.replace('gf180mcu_fd_sc_mcu7t5v0__', ''), len(e['loads']), 'clk' in n] + vals)
rows.sort(key=lambda r: -(r[5] or 0))
with open(out, 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['net', 'driver', 'cell', 'fanout', 'clock'] + [f'slew_{l}' for l in labs])
    for r in rows:
        w.writerow(r[:5] + ['' if v is None else f'{v:.6f}' for v in r[5:]])
ref = labs[0]
sig = [r for r in rows if not r[4] and r[5] is not None]
print(f'{len(sig)} signal nets with a driver slew in {ref}')
for j, l in enumerate(labs[1:], start=6):
    rat = [r[5] / r[j] for r in sig if r[j]]
    viol = [r for r in sig if r[5] > 3.0]
    vr = [r[5] / r[j] for r in viol if r[j]]
    print(f'  {ref}/{l} slew ratio over all signal nets: median {statistics.median(rat):.3f} p90 {statistics.quantiles(rat, n=10)[-1]:.3f} max {max(rat):.3f}')
    if vr:
        print(f'     over the {len(viol)} nets above 3.0 ns in {ref}: min {min(vr):.3f} median {statistics.median(vr):.3f} max {max(vr):.3f};'
              f' their {l} slew: min {min(r[j] for r in viol if r[j]):.3f} max {max(r[j] for r in viol if r[j]):.3f}')
