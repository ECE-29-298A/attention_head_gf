#!/usr/bin/env python3
"""Count max slew / cap / fanout violators per corner from report_check_types -violators files.
usage: count_checks.py <prefix>   (reads <prefix>.<corner>.violators.rpt for the 9 corners present)"""
import sys, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib
pre = sys.argv[1]
for c in wvlib.CORNERS:
    p = f'{pre}.{c}.violators.rpt'
    if not os.path.exists(p):
        continue
    r = wvlib.read_checks_rpt(p, whole_file=True)
    print(f'{c} slew {len(r["slew"])} cap {len(r["cap"])} fanout {len(r["fanout"])}')
