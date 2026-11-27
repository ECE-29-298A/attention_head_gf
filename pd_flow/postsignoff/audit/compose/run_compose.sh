#!/bin/bash
# run_compose.sh <src dir> <work dir (space-free)> <evidence dir> [--mutants]
# One machine proof that the RTL core built from <src dir> equals the golden core, with all the changed modules
# in place at once (audit B, finding B1: until now that step was a substitution argument in prose; each module's
# contract proves it against the golden with the golden versions of the other modules around it).
#
# DUT: <src dir>/attention_controller.sv + mac_unit.v + divider.v + ripple_add.v + max_reg.v + exp_lut.v in one
# file, so nothing comes from the frozen snapshot. It runs the tracked controller contract
# (pd_flow/modules/attention_controller/verif/run_all.sh) against the golden snapshot: seq_eq_8/4/2 (golden against
# DUT at the controller's ports, base case from free start states plus k-induction) and fv_top_8, with
# core_lemmas.sv. That file is the tracked controller lemma file (modules/attention_controller/opt/best/
# attention_controller_lemmas.sv) with the two divider relations replaced by the ones of the tracked divider
# lemma file (modules/divider/opt/best/divider_lemmas.sv: l_idle, l_dq) and its two legality lemmas added (l_dgl,
# l_dcl). Every lemma is an assertion that is proven together with the port equality; nothing is assumed
# (lemma_prep.py rejects anything else).
#
# --mutants: also seven single-line mutants of the DUT, one or two per module. None may be proven.
# Writes <evidence dir>/SUMMARY, results.json and console logs. Exit 0 only if the DUT is proven and no mutant is.
set -uo pipefail
SRC="$(cd "${1:?src dir}" && pwd)"; W="${2:?work dir}"; EV="${3:?evidence dir}"; MUT="${4:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/../../../.." && pwd)"
V="$REPO/pd_flow/modules/attention_controller/verif"
case "$W" in *[[:space:]]*) echo "the work dir must be space-free (SBY and EQY do not quote paths)" >&2; exit 2;; esac
rm -rf "$W"; mkdir -p "$W" "$EV"; EV="$(cd "$EV" && pwd)"; S="$EV/SUMMARY"; : > "$S"
FILES="attention_controller.sv mac_unit.v divider.v ripple_add.v max_reg.v exp_lut.v"
for f in $FILES; do cat "$SRC/$f"; done > "$W/core.sv"
cp "$HERE/core_lemmas.sv" "$W/core_lemmas.sv"
{ echo "sources ($SRC):"; ( cd "$SRC" && shasum -a 256 $FILES ); echo "lemmas:"; ( cd "$HERE" && shasum -a 256 core_lemmas.sv ); } | sed "s#$HOME#~#g" > "$EV/inputs.sha256"
bad=0
run() { # <name> <dut file> <expected: proven|not-proven>
  local n="$1" dut="$2" exp="$3"
  bash "$V/run_all.sh" --rtl "$dut" --lemmas "$W/core_lemmas.sv" --out "$W/$n" --jobs 3 > "$W/$n.console.log" 2>&1; local rc=$?
  local total; total="$(grep -h '^TOTAL' "$W/$n.console.log" | tail -1)"
  local eq; eq="$(grep -h -E '^(seq_eq|equiv|fv_top)_' "$W/$n.console.log" | awk '{printf "%s=%s ", $1, $2}')"
  local got=not-proven; [ $rc -eq 0 ] && echo "$total" | grep -q 'all_ok=True' && got=proven
  local v=OK; [ "$got" = "$exp" ] || { v=WRONG; bad=1; }
  echo "$n expected=$exp got=$got run_all_rc=$rc $v :: $total :: $eq" | tee -a "$S"
  sed "s#$HOME#~#g" "$W/$n.console.log" > "$EV/$n.console.log"
  [ -f "$W/$n/results.json" ] && sed "s#$HOME#~#g" "$W/$n/results.json" > "$EV/$n.results.json"
}
run dut "$W/core.sv" proven
if [ "$MUT" = --mutants ]; then
  mut() { # <name> <old text> <new text>: exactly one occurrence
    python3 -I - "$W/core.sv" "$W/mut_$1.sv" "$2" "$3" <<'PY'
import sys
s = open(sys.argv[1]).read(); old, new = sys.argv[3], sys.argv[4]
assert s.count(old) == 1, (old, s.count(old))
open(sys.argv[2], 'w').write(s.replace(old, new))
PY
    [ $? -eq 0 ] || { echo "mut_$1: could not make the mutant" | tee -a "$S"; bad=1; return; }
    run "mut_$1" "$W/mut_$1.sv" not-proven
  }
  mut controller_div_start ".start(state == DIV_START && pos[P-1:0] == token[P-1:0])" ".start(state == DIV_START)"
  mut divider_result_sign "wire [11:0] signed_result = dq[11:0] + {11'b0, subtract ^ negative};" "wire [11:0] signed_result = dq[11:0] + {11'b0, subtract};"
  mut divider_quotient_bit "wire [18:0] next_dq = {dq[17:0], subtract ^ negative};" "wire [18:0] next_dq = {dq[17:0], subtract};"
  mut mac_unit_l_first "assign L_next = first ? {4'b0, W} : L_sum;" "assign L_next = L_sum;"
  mut ripple_add_carry "assign c[i + 1] = (a[i] & b[i]) | (c[i] & (a[i] ^ b[i]));" "assign c[i + 1] = (a[i] & b[i]);"
  mut max_reg_compare "if (en && (first || S_in > M)) begin" "if (en && (first || S_in < M)) begin"
  mut exp_lut_entry "5'd1:  weight = 8'd199;" "5'd1:  weight = 8'd198;"
fi
[ $bad -eq 0 ] && echo "COMPOSE: AS-INTENDED" | tee -a "$S" || echo "COMPOSE: WRONG" | tee -a "$S"
exit $bad
