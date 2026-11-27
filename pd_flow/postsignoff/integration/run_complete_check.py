#!/usr/bin/env python3
"""A LibreLane run finished, and the checkers that the signoff gate does not read report nothing.

Why: pd_flow/scripts/signoff_gate.py reads the timing, slew, cap, fanout, DRC, LVS and antenna metrics. It
prints whether flow.log has 'Flow complete.' but does not fail without it, and it does not read the metrics
below (audit B, finding G1). The gate script is pinned by the verifier, so this check sits beside it.

PASS only if:
  - <run>/flow.log has a line 'Flow complete.';
  - <run>/error.log exists and is empty;
  - <run>/final/metrics.json holds every metric of ZERO below, and each is 0, and every metric whose name
    starts with design__power_grid_violation__count is 0.

usage: run_complete_check.py <run_dir (.../runs/wokwi)>
Prints one line per check and 'RUN_COMPLETE: PASS' or 'RUN_COMPLETE: FAIL (<failed checks>)'.
Exit status: 0 PASS, 1 FAIL, 2 usage error.
"""
import json
import math
import os
import re
import sys

ZERO = [
    'flow__errors__count',
    'synthesis__check_error__count',
    'design__lint_error__count',
    'design__lint_timing_construct__count',
    'design__inferred_latch__count',
    'design__instance_unmapped__count',
    'design__violations',
    'design__power_grid_violation__count',
    'design__critical_disconnected_pin__count',
    'design__lvs_device_difference__count',
    'design__lvs_net_difference__count',
    'design__lvs_property_fail__count',
    'design__lvs_unmatched_device__count',
    'design__lvs_unmatched_net__count',
    'design__lvs_unmatched_pin__count',
    'timing__unannotated_net_filtered__count',
    'timing__setup_r2r_vio__count',
    'timing__hold_r2r_vio__count',
]


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and not math.isnan(v)


def main():
    if len(sys.argv) != 2:
        print(__doc__.split('usage:')[1].split('\n')[0].strip(), file=sys.stderr)
        return 2
    run = sys.argv[1]
    failed = []

    def report(name, ok, detail):
        print(f"{'PASS' if ok else 'FAIL'}  {name:16s} {detail}")
        if not ok:
            failed.append(name)

    try:
        text = open(os.path.join(run, 'flow.log'), encoding='utf8', errors='replace').read()
        done = bool(re.search(r'^Flow complete\.', text, re.M))
        report('flow-complete', done, "flow.log has 'Flow complete.'" if done else "flow.log has no 'Flow complete.' line")
    except OSError as e:
        report('flow-complete', False, f'cannot read flow.log ({e})')
    try:
        size = os.path.getsize(os.path.join(run, 'error.log'))
        report('error-log', size == 0, 'error.log is empty' if size == 0 else f'error.log has {size} bytes')
    except OSError as e:
        report('error-log', False, f'no error.log ({e})')
    try:
        m = json.load(open(os.path.join(run, 'final', 'metrics.json')))
    except (OSError, ValueError) as e:
        report('metrics', False, f'cannot read final/metrics.json ({e})')
        m = None
    if m is not None:
        keys = ZERO + sorted(k for k in m if k.startswith('design__power_grid_violation__count') and k not in ZERO)
        missing = [k for k in keys if not is_num(m.get(k))]
        nonzero = [f'{k}={m[k]}' for k in keys if is_num(m.get(k)) and m[k] != 0]
        if missing:
            report('metrics', False, f'missing: {", ".join(missing)}')
        elif nonzero:
            report('metrics', False, ', '.join(nonzero))
        else:
            report('metrics', True, f'{len(keys)} metrics are 0 ({len(m)} keys in metrics.json)')
    if failed:
        print(f"RUN_COMPLETE: FAIL ({', '.join(failed)})")
        return 1
    print('RUN_COMPLETE: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
