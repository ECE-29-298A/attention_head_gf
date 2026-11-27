#!/bin/bash
# usage: r3_checks.sh <run_tag> <cand> <out_dir>
#   The round-3 acceptance checks on ~/ttharden/wv_<run_tag>/runs/wokwi, with the verifier's stage-3 tools (copies in
#   scripts/vtools_r3/; only the scratch-dir and container prefixes changed, scripts/vtools_r3/CHANGES.diff).
#   <cand> names plan/proposed_r3/<cand>/: the dbu-canonical dictionary pin and the step-32 DEF sha256 are read
#   from its MANIFEST.txt. Reference: ~/ttharden/orch_head_17808ff. HEAD baseline for test/: ~/ttharden/wv_head_r3
#   (mirror_sync of HEAD, no patch).
#   Python-only checks first; the container checks (A2 STA with the cap probe, A7 EQY, A9 GL test, A4/A5 precheck and
#   gate) run one after another inside ONE of this agent's two container slots (scripts/with_slot.sh).
set -uo pipefail
TAG="$1"; CAND="$2"; OUT="$3"
WV="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived"
VT="$WV/scripts/vtools_r3"
RUN="/Users/samuelzhang/ttharden/wv_$TAG/runs/wokwi"
REF="/Users/samuelzhang/ttharden/orch_head_17808ff/runs/wokwi"
HEADM="/Users/samuelzhang/ttharden/wv_head_r3"
P="$WV/plan/proposed_r3/$CAND"
PIN=$(awk '/dbu-canonical sha256/ {print $3}' "$P/MANIFEST.txt")
S32PIN=$(awk '/^step32_def sha256/ {print $3}' "$P/MANIFEST.txt")
PLACE=$(awk '/placement file/ {print $4}' "$P/MANIFEST.txt")
mkdir -p "$OUT"
{ echo "run $RUN"; echo "candidate $CAND pin $PIN step32 $S32PIN placement $PLACE"; date -u +%FT%TZ; } > "$OUT/INPUTS.txt"

# check 0: input pins (the mirror's three files against MANIFEST)
M="$(dirname "$(dirname "$RUN")")"
python3 - "$M" "$P/MANIFEST.txt" > "$OUT/check0_input_pins.txt" 2>&1 <<'PY'
import sys, hashlib, re
m, man = sys.argv[1], open(sys.argv[2]).read()
ok = True
for f in ('src/config.json', 'src/w1_pnr.sdc', 'src/w1_signoff.sdc'):
    want = re.search(r'^' + re.escape(f) + r'\s+([0-9a-f]{64})', man, re.M).group(1)
    got = hashlib.sha256(open(f'{m}/{f}', 'rb').read()).hexdigest()
    print(f, got, 'OK' if got == want else 'DIFFERS from ' + want); ok &= got == want
print('PASS' if ok else 'FAIL')
PY
# step-32 DEF full sha256 against the pin
s=$(shasum -a 256 "$RUN"/32-openroad-repairdesignpostgpl/tt_um_attention_head_gf.def | cut -d' ' -f1)
{ echo "step32 $s"; [ "$s" = "$S32PIN" ] && echo PASS || echo "FAIL (pinned $S32PIN)"; } > "$OUT/step32_pin.txt"
python3 "$VT/check_drv_reports.py" "$RUN" --json "$OUT/A1.json" > "$OUT/A1.txt" 2>&1; echo "exit=$?" >> "$OUT/A1.txt"
python3 "$VT/diff_signoff_config.py" "$REF" "$RUN" --test-baseline "$HEADM" --json "$OUT/A3_v2.json" > "$OUT/A3_v2.txt" 2>&1; echo "exit=$?" >> "$OUT/A3_v2.txt"
python3 "$VT/diff_signoff_config.py" "$REF" "$RUN" --test-baseline "$HEADM" --allow-mgp-handoff "$PIN" --json "$OUT/A3_v3.json" > "$OUT/A3_v3.txt" 2>&1; echo "exit=$?" >> "$OUT/A3_v3.txt"
python3 "$VT/diff_signoff_config.py" "$REF" "$RUN" --test-baseline "$HEADM" --allow-mgp-handoff 0000000000000000000000000000000000000000000000000000000000000000 > "$OUT/A3_v3_control_wrong_pin.txt" 2>&1; echo "exit=$?" >> "$OUT/A3_v3_control_wrong_pin.txt"
python3 "$VT/check_mgp_handoff.py" "$RUN" --pin "$PIN" --source "$WV/$PLACE" --source "$P/config.json" --json "$OUT/A13.json" > "$OUT/A13.txt" 2>&1; echo "exit=$?" >> "$OUT/A13.txt"
python3 "$VT/step_parity.py" "$REF" "$RUN" --expect DESIGN_REPAIR_MAX_WIRE_LENGTH,MAX_SLEW_VIOLATION_CORNERS,PNR_SDC_FILE,SIGNOFF_SDC_FILE,MANUAL_GLOBAL_PLACEMENTS --ran-only-in-cand odb-manualglobalplacement > "$OUT/step_parity.txt" 2>&1; echo "exit=$?" >> "$OUT/step_parity.txt"
python3 "$VT/netlist_diff.py" "$REF" "$RUN" --json "$OUT/A6.json" > "$OUT/A6.txt" 2>&1; echo "exit=$?" >> "$OUT/A6.txt"
python3 "$VT/check_w3.py" "$RUN" --json "$OUT/A11.json" > "$OUT/A11.txt" 2>&1; echo "exit=$?" >> "$OUT/A11.txt"
python3 "$VT/warning_census.py" "$REF" "$RUN" > "$OUT/warning_census.txt" 2>&1; echo "exit=$?" >> "$OUT/warning_census.txt"

# container checks, sequential, one slot
bash "$WV/scripts/with_slot.sh" "chk_$TAG" bash -c '
  VT="$1"; RUN="$2"; OUT="$3"; HEADM="$4"; REFSIG="$5"
  python3 "$VT/check_independent_sta.py" "$RUN" "$OUT/A2" > "$OUT/A2.txt" 2>&1; echo "exit=$?" >> "$OUT/A2.txt"
  python3 "$VT/cap_margin.py" "$OUT/A2" "$RUN" --top 3 > "$OUT/cap_margin.txt" 2>&1
  bash "$VT/eqy_check.sh" "$RUN" "$OUT/A7" > "$OUT/A7.txt" 2>&1; echo "exit=$?" >> "$OUT/A7.txt"
  TEST_FROM="$HEADM" bash "$VT/gl_test.sh" "$RUN" "$OUT/A9" "$REFSIG" > "$OUT/A9.txt" 2>&1; echo "exit=$?" >> "$OUT/A9.txt"
  bash "$VT/gate_physical.sh" "$RUN" "$OUT/A45" > "$OUT/A45.txt" 2>&1; echo "exit=$?" >> "$OUT/A45.txt"
' _ "$VT" "$RUN" "$OUT" "$HEADM" "$WV/../waived_verify/stage2/A9/ref_headtest/gl_signature.json"
date -u +%FT%TZ > "$OUT/DONE"
