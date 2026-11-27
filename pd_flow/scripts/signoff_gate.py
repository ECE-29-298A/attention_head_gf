#!/usr/bin/env python3
"""Signoff gate for one finished LibreLane run: PASS/FAIL per hard constraint, non-zero exit on any failure.

usage: signoff_gate.py <run_dir (.../runs/wokwi)> [--precheck DIR] [--precheck-tests N]
                       [--slew-band N] [--fanout-band N]

Reads <run_dir>/final/metrics.json (the metric names of pd_flow/final_assembly/signoff_metrics.py) and checks:
  max-cap      design__max_cap_violation__count = 0 at all 9 corners and overall        (D13)
  setup        timing__setup__ws >= 0 and timing__setup_vio__count = 0 at all 9 corners  (D6)
  hold         timing__hold__ws  >= 0 and timing__hold_vio__count  = 0 at all 9 corners  (D6)
  route-drc, magic-drc, illegal-overlap, lvs, antenna (nets, pins, route)   all 0       (D6)
  klayout-drc  klayout__drc_error__count = 0: the in-flow KLayout DRC with Tiny Tapeout's precheck deck
               (src/klayout_drc, KLAYOUT_DRC_RUNSET)                                     (D14)
  slew-band    design__max_slew_violation__count   = 0 at every corner and overall      (D15)
  fanout-band  design__max_fanout_violation__count = 0 at every corner and overall
  tt-precheck  only with --precheck DIR (a tt_precheck.sh out_dir): results.xml has N testcases (default 12),
               none failed, errored or skipped; results.md has no failure mark; gds.sha256 matches this run's
               final GDS, so the precheck belongs to this layout.
A metric that is missing counts as a failure. Slew and fanout default to zero since the slew fix (the shipped
layout has none at any corner). --slew-band N and --fanout-band N allow up to N; they exist to judge runs made
before the fix, which were accepted inside the D2 band (381 slew, 11 fanout).
A run made before the in-flow KLayout DRC was enabled has no klayout__drc_error__count and fails klayout-drc.

Exit status: 0 = every check passed, 1 = at least one check failed, 2 = usage error or unreadable run.
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

CORNERS = ['nom_tt_025C_3v30', 'nom_ss_125C_3v00', 'nom_ff_n40C_3v60', 'min_tt_025C_3v30', 'min_ss_125C_3v00',
           'min_ff_n40C_3v60', 'max_tt_025C_3v30', 'max_ss_125C_3v00', 'max_ff_n40C_3v60']
ZERO_METRICS = [  # (check name, [metric names that must all be 0])
    ('route-drc', ['route__drc_errors']),
    ('magic-drc', ['magic__drc_error__count']),
    ('illegal-overlap', ['magic__illegal_overlap__count']),
    ('lvs', ['design__lvs_error__count']),
    ('antenna', ['antenna__violating__nets', 'antenna__violating__pins', 'route__antenna_violation__count']),
    ('klayout-drc', ['klayout__drc_error__count']),
]
SLEW_BAND, FANOUT_BAND, PRECHECK_TESTS = 0, 0, 12  # zero slew and fanout (PROGRESS.md D15); TT precheck gf180mcuD


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and not math.isnan(v)


class Gate:
    def __init__(self):
        self.results = []  # (name, ok)

    def report(self, name, ok, detail):
        self.results.append((name, ok))
        print(f"{'PASS' if ok else 'FAIL'}  {name:16s} {detail}")


def per_corner(m, base):
    """{corner: value} for the 9 corners plus 'overall' (the un-suffixed aggregate)."""
    vals = {c: m.get(f'{base}__corner:{c}') for c in CORNERS}
    vals['overall'] = m.get(base)
    return vals


def fmt_bad(bad):
    return ', '.join(f'{c}={v}' for c, v in bad)


def check_count_at_most(gate, m, name, base, limit, label):
    vals = per_corner(m, base)
    missing = [c for c, v in vals.items() if not is_num(v)]
    bad = [(c, v) for c, v in vals.items() if is_num(v) and v > limit]
    worst = max((v for v in vals.values() if is_num(v)), default=None)
    bound = '= 0' if limit == 0 else f'<= {limit}'
    if missing:
        gate.report(name, False, f'{base} missing at: {", ".join(missing)}')
    elif bad:
        gate.report(name, False, f'{label} > {limit} at {fmt_bad(bad)}')
    else:
        gate.report(name, True, f'{label} {bound} at all 9 corners and overall (worst {worst})')


def check_timing(gate, m, kind):
    ws, vio = per_corner(m, f'timing__{kind}__ws'), per_corner(m, f'timing__{kind}_vio__count')
    missing = [f'ws:{c}' for c, v in ws.items() if not is_num(v)] + [f'vio:{c}' for c, v in vio.items() if not is_num(v)]
    bad_ws = [(c, round(v, 4)) for c, v in ws.items() if is_num(v) and v < 0]
    bad_vio = [(c, v) for c, v in vio.items() if is_num(v) and v > 0]
    if missing:
        gate.report(kind, False, f'metrics missing: {", ".join(missing)}')
    elif bad_ws or bad_vio:
        gate.report(kind, False, '; '.join(x for x in (
            f'worst slack < 0 at {fmt_bad(bad_ws)}' if bad_ws else '',
            f'violating endpoints at {fmt_bad(bad_vio)}' if bad_vio else '') if x))
    else:
        worst = min(ws, key=lambda c: ws[c] if c != 'overall' else math.inf)
        gate.report(kind, True, f'worst slack >= 0 and 0 violations at all 9 corners '
                                f'(worst {ws[worst]:.4f} ns at {worst})')


def check_zero(gate, m, name, metrics):
    vals = {k: m.get(k) for k in metrics}
    missing = [k for k, v in vals.items() if not is_num(v)]
    bad = [(k, v) for k, v in vals.items() if is_num(v) and v != 0]
    if missing:
        gate.report(name, False, f'metric missing: {", ".join(missing)}')
    elif bad:
        gate.report(name, False, fmt_bad(bad))
    else:
        gate.report(name, True, ', '.join(f'{k}=0' for k in metrics))


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def check_precheck(gate, pdir, expected, gds):
    problems = []
    xml_path, md_path, sha_path = (os.path.join(pdir, f) for f in ('results.xml', 'results.md', 'gds.sha256'))
    passed = total = 0
    try:
        cases = ET.parse(xml_path).getroot().iter('testcase')
        for case in cases:
            total += 1
            if any(child.tag in ('failure', 'error', 'skipped') for child in case):
                problems.append(f'failed: {case.get("name")}')
            else:
                passed += 1
    except (OSError, ET.ParseError) as e:
        problems.append(f'cannot read results.xml ({e})')
    if total != expected:
        problems.append(f'{total} testcases, expected {expected}')
    try:
        if '❌' in open(md_path, encoding='utf8').read():
            problems.append('results.md has a failure mark')
    except OSError as e:
        problems.append(f'cannot read results.md ({e})')
    try:
        want = open(sha_path).read().split()[0]
        have = sha256(gds) if os.path.exists(gds) else None
        if have is None:
            problems.append(f'run GDS missing: {gds}')
        elif want != have:
            problems.append(f'precheck GDS {want[:12]} != run GDS {have[:12]}')
    except (OSError, IndexError) as e:
        problems.append(f'cannot tie the precheck to this run: gds.sha256 unreadable ({e})')
    gate.report('tt-precheck', not problems,
                f'{passed}/{total} passed' + (f'; {"; ".join(problems)}' if problems else
                                              f', GDS sha256 matches the run ({want[:12]})'))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('run_dir')
    ap.add_argument('--precheck', metavar='DIR', help='TT precheck evidence dir (tt_precheck.sh out_dir)')
    ap.add_argument('--precheck-tests', type=int, default=PRECHECK_TESTS)
    ap.add_argument('--slew-band', type=int, default=SLEW_BAND)
    ap.add_argument('--fanout-band', type=int, default=FANOUT_BAND)
    a = ap.parse_args()

    metrics_path = os.path.join(a.run_dir, 'final', 'metrics.json')
    try:
        m = json.load(open(metrics_path))
    except (OSError, ValueError) as e:
        print(f'ERROR cannot read {metrics_path}: {e}', file=sys.stderr)
        return 2
    design = None
    try:
        resolved = json.load(open(os.path.join(a.run_dir, 'resolved.json')))
        design = resolved.get('DESIGN_NAME')
        if resolved.get('STA_CORNERS') and sorted(resolved['STA_CORNERS']) != sorted(CORNERS):
            print(f'NOTE  STA_CORNERS of the run differ from the 9 gated corners: {resolved["STA_CORNERS"]}')
    except (OSError, ValueError):
        pass

    print(f'== signoff gate: {os.path.abspath(a.run_dir)}')
    flow_log = os.path.join(a.run_dir, 'flow.log')
    if os.path.exists(flow_log):
        text = open(flow_log, encoding='utf8', errors='replace').read()
        state = ("'Flow complete.'" if re.search(r'^Flow complete\.', text, re.M) else
                 "no 'Flow complete.' line: the flow stopped or a checker failed (see the harden console)")
        print(f'INFO  flow.log: {state} (informational; the checks below read final/metrics.json)')

    gate = Gate()
    check_count_at_most(gate, m, 'max-cap', 'design__max_cap_violation__count', 0, 'max-cap violations')
    check_timing(gate, m, 'setup')
    check_timing(gate, m, 'hold')
    for name, keys in ZERO_METRICS:
        check_zero(gate, m, name, keys)
    check_count_at_most(gate, m, 'slew-band', 'design__max_slew_violation__count', a.slew_band,
                        'max-slew violations')
    check_count_at_most(gate, m, 'fanout-band', 'design__max_fanout_violation__count', a.fanout_band,
                        'max-fanout violations')
    if a.precheck:
        gds = os.path.join(a.run_dir, 'final', 'gds', f'{design}.gds') if design else ''
        check_precheck(gate, a.precheck, a.precheck_tests, gds)

    failed = [n for n, ok in gate.results if not ok]
    print(f"SIGNOFF GATE: {'FAIL' if failed else 'PASS'} "
          f"({len(gate.results) - len(failed)}/{len(gate.results)} checks passed"
          f"{'; failed: ' + ', '.join(failed) if failed else ''})")
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
