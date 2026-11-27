#!/bin/bash
# Controls for pd_flow/scripts/signoff_gate.py. Real runs are read only; synthetic runs are copies of the
# shipped final/metrics.json with one metric changed each, written under $SYN (scratch, outside the repo).
# usage: script_controls.sh <out_dir>     writes <out_dir>/script_controls.txt (every command, output, exit status)
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
G="$ROOT/pd_flow/scripts/signoff_gate.py"
T=/Users/samuelzhang/ttharden
SHIP=$T/attention_head_gf/runs/wokwi
PRE_OK="$ROOT/pd_flow/final_assembly/signoff/tt_precheck"
PRE_BAD="$ROOT/pd_flow/clusters/datapath/signoff/tt_precheck_negctl"
SYN=$T/gate_work/synth
OUT="$1/script_controls.txt"; : > "$OUT"
run() {  # run <expected rc> <label> <args...>
    local want=$1 label=$2; shift 2
    { echo "### $label"; echo "\$ python3 pd_flow/scripts/signoff_gate.py $*"; } >> "$OUT"
    python3 "$G" "$@" >> "$OUT" 2>&1; local rc=$?
    local verdict=$([ $rc -eq $want ] && echo AS-INTENDED || echo UNEXPECTED)
    echo "exit $rc (expected $want): $verdict" >> "$OUT"; echo >> "$OUT"
    printf '%-44s exit %d (expected %d) %s\n' "$label" $rc $want $verdict
}
# synthetic single-fault runs
rm -rf "$SYN"; mkdir -p "$SYN"
python3 - "$SHIP" "$SYN" <<'PY'
import json, os, sys
ship, syn = sys.argv[1:]
base = json.load(open(os.path.join(ship, 'final', 'metrics.json')))
C = 'max_ss_125C_3v00'
cases = {
    'setup_ss_neg':  {f'timing__setup__ws__corner:{C}': -0.01, f'timing__setup_vio__count__corner:{C}': 1},
    'hold_ff_neg':   {'timing__hold__ws__corner:min_ff_n40C_3v60': -0.001},
    'cap_one_corner': {'design__max_cap_violation__count__corner:nom_ff_n40C_3v60': 1},
    'cap_missing':   {'design__max_cap_violation__count__corner:min_tt_025C_3v30': None},
    'slew_382':      {f'design__max_slew_violation__count__corner:{C}': 382, 'design__max_slew_violation__count': 382},
    'fanout_12':     {'design__max_fanout_violation__count__corner:nom_tt_025C_3v30': 12},
    'route_drc_1':   {'route__drc_errors': 1},
    'magic_drc_1':   {'magic__drc_error__count': 1},
    'overlap_1':     {'magic__illegal_overlap__count': 1},
    'lvs_1':         {'design__lvs_error__count': 1},
    'antenna_pin_1': {'antenna__violating__pins': 1},
}
for name, change in cases.items():
    m = dict(base)
    for k, v in change.items():
        assert k in m, k
        if v is None: del m[k]
        else: m[k] = v
    d = os.path.join(syn, name, 'final'); os.makedirs(d)
    json.dump(m, open(os.path.join(d, 'metrics.json'), 'w'), indent=1)
    print(name, change)
PY
run 0 "shipped run + shipped precheck" "$SHIP" --precheck "$PRE_OK"
run 1 "wc_ref4 (2 cap at max corners)" "$T/wc_ref4/runs/wokwi"
run 1 "baseline_h0 (1 cap)" "$T/baseline_h0/runs/wokwi"
run 1 "shipped run + negctl precheck (11/12)" "$SHIP" --precheck "$PRE_BAD"
run 1 "fa_ref run + shipped precheck (other GDS)" "$T/fa_ref/runs/wokwi" --precheck "$PRE_OK"
run 2 "missing run dir (usage error)" "$T/gate_work/does_not_exist"
for d in "$SYN"/*/; do run 1 "synthetic $(basename "$d")" "$d"; done
