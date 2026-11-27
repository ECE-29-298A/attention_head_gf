#!/usr/bin/env python3
"""Print the nets that violate max slew in a trial (net_report TSVs), with their reference slew and spec status.
usage: residuals.py <analysis dir> [spec.json]"""
import csv, json, sys
W = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived'
ad = sys.argv[1]
spec = set(json.load(open(sys.argv[2]))['nets']) if len(sys.argv) > 2 else set()
ref = {r['net']: r for r in csv.DictReader(open(W + '/analysis/ref_17808ff/nets_spef_max_ss_125C_3v00.tsv'), delimiter='\t')}
sh = lambda c: c.replace('gf180mcu_fd_sc_mcu7t5v0__', '')
for c in ['max', 'nom', 'min']:
    rows = [r for r in csv.DictReader(open(f'{ad}/nets_spef_{c}_ss_125C_3v00.tsv'), delimiter='\t') if int(r['n_vio_pins']) > 0]
    print(c, len(rows), 'nets', sum(int(r['n_vio_pins']) for r in rows), 'pins')
    for r in sorted(rows, key=lambda r: -float(r['worst_slew'])):
        rr = ref.get(r['net'], {})
        print('  %-24s %-7s %-10s n=%-2s worst=%.3f drv=%.3f Cw=%.4f Ct=%.4f in=%.2f | ref %-9s %s Cw=%s %s' % (
            r['net'], r['driver'], sh(r['driver_cell']), r['n_loads'], float(r['worst_slew']), float(r['drv_slew']),
            float(r['wire_cap']), float(r['total_cap']), float(r['drv_max_in_slew']), sh(rr.get('driver_cell', '')),
            rr.get('worst_slew'), rr.get('wire_cap'), 'IN-SPEC' if r['net'] in spec else ''))
