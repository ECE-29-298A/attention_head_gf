#!/bin/bash
# Controls for the signoff gate after the slew fix: slew and fanout default to zero.
# usage: gate_zero_controls.sh <new run (.../runs/wokwi)> <its precheck dir> <old run (.../runs/wokwi)> <out_dir>
#   <new run>  the slew-fixed signoff run (must pass with the default bands)
#   <old run>  a run of the layout signed off before the fix (124 slew pins at max_ss; must fail by default)
# Real runs are read only. Synthetic runs are copies of the new run's final/metrics.json with one metric changed
# each, written to a temporary directory outside the repo. Writes <out_dir>/gate_zero_controls.txt (every
# command, its output, its exit status); exits non-zero if any control behaves other than intended.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
G="$ROOT/pd_flow/scripts/signoff_gate.py"
NEW="$1"; PRE="$2"; OLD="$3"; OUTD="$4"
mkdir -p "$OUTD"; OUT="$OUTD/gate_zero_controls.txt"; : > "$OUT"
SYN="$(mktemp -d)"; trap 'rm -rf "$SYN"' EXIT
bad=0
run() {  # run <expected rc> <label> <args...>
    local want=$1 label=$2; shift 2
    { echo "### $label"; echo "\$ python3 pd_flow/scripts/signoff_gate.py $*"; } >> "$OUT"
    python3 -I "$G" "$@" >> "$OUT" 2>&1; local rc=$?
    local verdict; if [ $rc -eq "$want" ]; then verdict=AS-INTENDED; else verdict=UNEXPECTED; bad=1; fi
    echo "exit $rc (expected $want): $verdict" >> "$OUT"; echo >> "$OUT"
    printf '%-58s exit %d (expected %d) %s\n' "$label" $rc "$want" $verdict
}
python3 -I - "$NEW" "$SYN" <<'PY' >> "$OUT"
import json, os, sys
new, syn = sys.argv[1:]
base = json.load(open(os.path.join(new, 'final', 'metrics.json')))
S, F, C = 'design__max_slew_violation__count', 'design__max_fanout_violation__count', 'design__max_cap_violation__count'
cases = {
    'slew_1_one_corner': {f'{S}__corner:max_ss_125C_3v00': 1},
    'slew_1_overall':    {S: 1},
    'slew_missing':      {f'{S}__corner:nom_ss_125C_3v00': None},
    'fanout_1_one_corner': {f'{F}__corner:nom_tt_025C_3v30': 1},
    'fanout_missing':    {F: None},
    'cap_1_one_corner':  {f'{C}__corner:max_ss_125C_3v00': 1},
}
print('### synthetic single-fault copies of the new run\'s metrics')
for name, change in cases.items():
    m = dict(base)
    for k, v in change.items():
        assert k in m, k
        assert m[k] == 0, (k, m[k])
        if v is None: del m[k]
        else: m[k] = v
    d = os.path.join(syn, name, 'final'); os.makedirs(d)
    json.dump(m, open(os.path.join(d, 'metrics.json'), 'w'), indent=1)
    print(name, change)
print()
PY
run 0 "new run, default bands, with its precheck" "$NEW" --precheck "$PRE"
run 0 "new run, default bands, no precheck" "$NEW"
run 1 "old signed-off run, default bands (124 slew pins)" "$OLD"
run 0 "old signed-off run, --slew-band 381 --fanout-band 11" "$OLD" --slew-band 381 --fanout-band 11
run 1 "old signed-off run + the new run's precheck (other GDS)" "$OLD" --slew-band 381 --fanout-band 11 --precheck "$PRE"
for d in "$SYN"/*/; do run 1 "synthetic $(basename "$d")" "$d"; done
echo "controls: $([ $bad -eq 0 ] && echo ALL-AS-INTENDED || echo SOME-UNEXPECTED)" | tee -a "$OUT"
exit $bad
