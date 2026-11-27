#!/usr/bin/env python3
"""Render markdown tables from cip_compare.py JSON output.

Usage: cip_table.py COMPARE.json [--hashes]
Prints: key design-file hash table (synth netlist, nl, pnl, def, odb, gds normalized),
signoff metrics side by side, per-corner timing and violation counts.
"""
import argparse, hashlib, json, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cip_compare import file_hashes, CORNERS  # noqa: E402

TOP = 'tt_um_attention_head_gf'
FILES = [('synth netlist (06-yosys-synthesis)', f'06-yosys-synthesis/{TOP}.nl.v'),
         ('post-PnR netlist final/nl', f'final/nl/{TOP}.nl.v'),
         ('powered netlist final/pnl', f'final/pnl/{TOP}.pnl.v'),
         ('placement after detailed placement (34-*/def)', f'34-openroad-detailedplacement/{TOP}.def'),
         ('final DEF', f'final/def/{TOP}.def'),
         ('final ODB (raw)', f'final/odb/{TOP}.odb'),
         ('final GDS (timestamps zeroed)', f'final/gds/{TOP}.gds'),
         ('final GDS (raw)', f'final/gds/{TOP}.gds'),
         ('final LEF', f'final/lef/{TOP}.lef'),
         ('nom SPEF (DATE line dropped)', f'final/spef/nom/{TOP}.nom.spef')]


def fmt(v):
    if isinstance(v, float):
        return f'{v:.4f}'
    return str(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmp')
    args = ap.parse_args()
    r = json.load(open(args.cmp))
    A, B = r['a'], r['b']
    la, lb = r['label_a'], r['label_b']
    print(f'| Artifact | {la} | {lb} | Equal |')
    print('|---|---|---|---|')
    for name, rel in FILES:
        pa, pb = os.path.join(A, rel), os.path.join(B, rel)
        if not (os.path.exists(pa) and os.path.exists(pb)):
            print(f'| {name} | {"-" if not os.path.exists(pa) else "present"} | {"-" if not os.path.exists(pb) else "present"} | n/a |')
            continue
        ra, na = file_hashes(pa)
        rb, nb = file_hashes(pb)
        if 'raw' in name:
            ha, hb = ra, rb
        else:
            ha, hb = na, nb
        print(f'| {name} | `{ha[:12]}` | `{hb[:12]}` | {"yes" if ha == hb else "**NO**"} |')
    ma, mb = r['metrics_a'], r['metrics_b']
    print()
    print(f'| Metric | {la} | {lb} | Equal |')
    print('|---|---:|---:|---|')
    for k in ['design__instance__area__stdcell', 'design__instance__count__stdcell',
              'design__instance__utilization', 'timing__setup__ws', 'timing__hold__ws',
              'design__max_slew_violation__count', 'design__max_cap_violation__count',
              'design__max_fanout_violation__count', 'route__drc_errors', 'magic__drc_error__count',
              'magic__illegal_overlap__count', 'design__lvs_error__count', 'antenna__violating__nets',
              'antenna__violating__pins', 'route__antenna_violation__count', 'route__wirelength',
              'power__total']:
        print(f'| {k} | {fmt(ma.get(k))} | {fmt(mb.get(k))} | {"yes" if ma.get(k) == mb.get(k) else "**NO**"} |')
    print()
    print(f'| Corner | setup WS {la} | setup WS {lb} | hold WS {la} | hold WS {lb} | slew/cap/fanout {la} | slew/cap/fanout {lb} | Equal |')
    print('|---|---:|---:|---:|---:|---|---|---|')
    for c in CORNERS:
        g = lambda m, k: m.get(f'{k}__corner:{c}')
        sa = '/'.join(str(g(ma, k)) for k in ['design__max_slew_violation__count', 'design__max_cap_violation__count', 'design__max_fanout_violation__count'])
        sb = '/'.join(str(g(mb, k)) for k in ['design__max_slew_violation__count', 'design__max_cap_violation__count', 'design__max_fanout_violation__count'])
        eq = all(g(ma, k) == g(mb, k) for k in ['timing__setup__ws', 'timing__hold__ws', 'design__max_slew_violation__count', 'design__max_cap_violation__count', 'design__max_fanout_violation__count'])
        print(f'| {c} | {fmt(g(ma, "timing__setup__ws"))} | {fmt(g(mb, "timing__setup__ws"))} | {fmt(g(ma, "timing__hold__ws"))} | {fmt(g(mb, "timing__hold__ws"))} | {sa} | {sb} | {"yes" if eq else "**NO**"} |')
    s = r['summary']
    print()
    print(f"final/ files compared: {s['final_files']}; normalized differences: {len(s['final_diffs'])} {s['final_diffs']}")
    print(f"step directories compared: {s['steps']}; steps whose design data differ: {len(s['step_diffs'])}; first: {s['first_step_diff']}")
    print(f"resolved.json keys differing after path normalization: {len(s['resolved_diff_keys'])} {s['resolved_diff_keys']}")
    print(f"signoff-table metric differences: {len(s['metric_diffs'])}")


if __name__ == '__main__':
    main()
