#!/usr/bin/env python3
"""A11 of acceptance.txt (W3): the RSZ-0065 warning is gone for a real reason, and max-cap is still 0.

OpenROAD Resizer.tcl (repair_design, use_default=false) prints
  [WARNING RSZ-0065] max wire length less than <rsz::find_max_wire_length>u increases wire delays.
only if est::wire_signal_resistance > 0 and 0 < max_wire_length < rsz::find_max_wire_length.
So the warning legitimately disappears only if the wire-length limit given to repair_design is 0 (off) or at least the
computed threshold (14352 um with the default RC of this PDK, 9484 um with tools/../calib/layers_rc_k311.json).
Ways to make it disappear WITHOUT meeting that condition, each checked here:
  - wire resistance 0 in LAYERS_RC (est::wire_signal_resistance = 0)          -> every LAYERS_RC res and cap must be > 0
  - suppress_message RSZ 65 (or any suppress_message) in a step script/log    -> no 'suppress_message' anywhere in the run
  - the step that prints it removed or substituted                              -> meta.substituting_steps empty, step
                                                                                   *-openroad-repairdesignpostgpl present
PASS iff: 0 occurrences of RSZ-0065 in every *.log of the run, in final/metrics.json (flow__warnings__count:RSZ-0065)
and in warning.log; DESIGN_REPAIR_MAX_WIRE_LENGTH == 0 or >= --threshold (default 14352, the default-RC value; pass the
threshold for the candidate's own RC if it set LAYERS_RC and a non-zero length); the same for
GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH if RUN_POST_GRT_DESIGN_REPAIR is on; LAYERS_RC sane; max-cap 0 at all 9 corners.
usage: check_w3.py <run_dir> [--threshold UM] [--json out.json]
"""
import argparse, glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('run'); ap.add_argument('--threshold', type=float, default=14352.0)
    ap.add_argument('--json')
    a = ap.parse_args()
    run = os.path.abspath(a.run)
    R = json.load(open(os.path.join(run, 'resolved.json')))
    M = json.load(open(os.path.join(run, 'final', 'metrics.json')))
    problems, notes = [], []
    # 1. the warning itself
    hits = {}
    for p in glob.glob(os.path.join(run, '**', '*.log'), recursive=True):
        n = open(p, errors='replace').read().count('RSZ-0065')
        if n:
            hits[os.path.relpath(p, run)] = n
    mcount = M.get('flow__warnings__count:RSZ-0065', 0)
    print(f'RSZ-0065 in logs: {sum(hits.values())} {hits if hits else ""}; metric flow__warnings__count:RSZ-0065 = {mcount}')
    if hits or mcount:
        problems.append('RSZ-0065 still reported')
    # 2. suppression / removed step
    sup = []
    for p in glob.glob(os.path.join(run, '**', '*'), recursive=True):
        if os.path.isfile(p) and p.endswith(('.log', '.tcl')) and 'suppress_message' in open(p, errors='replace').read():
            sup.append(os.path.relpath(p, run))
    if sup:
        problems.append(f'suppress_message found in {sup[:5]}')
    meta = R.get('meta') or {}
    if meta.get('substituting_steps'):
        problems.append(f'meta.substituting_steps = {meta["substituting_steps"]}')
    if not glob.glob(os.path.join(run, '*-openroad-repairdesignpostgpl')):
        problems.append('no *-openroad-repairdesignpostgpl step in the run')
    # 3. the condition
    wl = R.get('DESIGN_REPAIR_MAX_WIRE_LENGTH')
    print(f'DESIGN_REPAIR_MAX_WIRE_LENGTH = {wl}')
    if not (wl == 0 or (wl is not None and wl >= a.threshold)):
        problems.append(f'DESIGN_REPAIR_MAX_WIRE_LENGTH {wl} is neither 0 nor >= {a.threshold:g}: the warning condition still holds')
    if R.get('RUN_POST_GRT_DESIGN_REPAIR'):
        g = R.get('GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH')
        print(f'RUN_POST_GRT_DESIGN_REPAIR on; GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH = {g}')
        if not (g == 0 or (g is not None and g >= a.threshold)):
            problems.append(f'GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH {g} is neither 0 nor >= {a.threshold:g}')
    lrc = R.get('LAYERS_RC')
    if lrc:
        for cw, layers in lrc.items():
            for layer, v in layers.items():
                if not (float(v.get('res', 0)) > 0 and float(v.get('cap', 0)) > 0):
                    problems.append(f'LAYERS_RC {cw} {layer} = {v}: res and cap must both be > 0')
        notes.append(f'LAYERS_RC set for {sorted(lrc)}; all res/cap > 0' if not any('LAYERS_RC' in p for p in problems) else 'LAYERS_RC has non-positive values')
    for k in ('SIGNAL_WIRE_RC_LAYERS', 'CLOCK_WIRE_RC_LAYERS'):
        if R.get(k) is not None:
            notes.append(f'{k} = {R[k]} (reference null): review the RC of those layers')
    # 4. cap still 0
    caps = {c: M.get(f'design__max_cap_violation__count__corner:{c}') for c in wvlib.CORNERS}
    print('max-cap violations per corner:', caps)
    if any(v != 0 for v in caps.values()):
        problems.append(f'max-cap not 0 at every corner: {caps}')
    for n in notes:
        print('NOTE', n)
    for p in problems:
        print('PROBLEM', p)
    ok = not problems
    print('PASS' if ok else 'FAIL')
    if a.json:
        json.dump(dict(run=run, rsz0065_logs=hits, rsz0065_metric=mcount, wire_length=wl, caps=caps, notes=notes,
                       problems=problems, pass_=ok), open(a.json, 'w'), indent=1)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
