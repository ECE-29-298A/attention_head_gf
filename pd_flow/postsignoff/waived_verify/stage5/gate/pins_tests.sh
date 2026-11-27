#!/usr/bin/env bash
# Tests of stage5/gate/pins_check.sh (and the stage-4 copy as the control), on the two 7026faf builds, with the
# working tree's signoff_gate.py (c72bff6a...). Outputs: stage5/gate/pins_<test>_<build>.txt.
# usage: pins_tests.sh <new scratch dir ~/ttharden/wvv_*>
set -u
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
G5="$REPO/pd_flow/postsignoff/waived_verify/stage5/gate"; G4="$REPO/pd_flow/postsignoff/waived_verify/stage4/gate"
W="${1:-}"
case "$W" in "$HOME"/ttharden/wvv_*) ;; *) echo "usage: $0 <new scratch dir ~/ttharden/wvv_*>"; exit 2;; esac
[ -e "$W" ] && { echo "scratch $W exists: use a fresh name"; exit 2; }
mkdir -p "$W"
T=$HOME/ttharden; fail=0
# t <name> <expected rc> <expected FAIL lines, joined by |, or -> <expected PASS count> <expected INFO count> <script> <args...>
t() {
  local name="$1" erc="$2" efail="$3" epass="$4" einfo="$5"; shift 5
  local o="$G5/pins_$name.txt"
  bash "$@" > "$o" 2>&1; local rc=$?
  local f; f=$(grep '^FAIL' "$o" | sed 's/  */ /g' | tr '\n' '|' | sed 's/|$//'); [ -z "$f" ] && f=-
  local p i; p=$(grep -c '^PASS' "$o"); i=$(grep -c '^INFO' "$o")
  if [ "$rc" = "$erc" ] && [ "$f" = "$efail" ] && [ "$p" = "$epass" ] && [ "$i" = "$einfo" ]; then r=OK; else r=UNEXPECTED; fail=1; fi
  echo "$r  $name: rc $rc, $p PASS, $i INFO, FAIL [$f]; last: $(tail -1 "$o")"
}
GATE_FAIL_C='FAIL committed pd_flow/scripts/signoff_gate.py expected c72bff6ad6b6d8f0 got 60ae3dc31f079ff4b7020314c08a2e608285913dab0c07e6653eb2e8163d81ac'
GATE_FAIL_4='FAIL repo script pd_flow/scripts/signoff_gate.py expected 60ae3dc31f079ff4 got c72bff6ad6b6d8f0484961598f096619e3082ff91ce4f9a53d099de14a5a8094'
GATE_FAIL_5='FAIL repo script pd_flow/scripts/signoff_gate.py expected c72bff6ad6b6d8f0 got 60ae3dc31f079ff4b7020314c08a2e608285913dab0c07e6653eb2e8163d81ac'
for b in arm64 amd64; do
  R=$T/orch_7026faf_$b/runs/wokwi; M=$T/orch_7026faf_$b
  # stage 5, working-tree mode: everything holds
  t s5_wt_$b 0 - 52 0 "$G5/pins_check.sh" "$R" "$M"
  # stage 5 with commit 7026faf: exactly one FAIL, its committed gate is the old one (7026faf predates the change)
  t s5_c7026faf_$b 1 "$GATE_FAIL_C" 70 0 "$G5/pins_check.sh" "$R" "$M" 7026faf
  # control: the stage-4 copy against today's working tree FAILs on exactly the gate (the known FAIL)
  t s4_wt_$b 1 "$GATE_FAIL_4" 51 0 "$G4/pins_check.sh" "$R" "$M"
  # fallback mode on the identical build: check 2 reported (9 INFO), the rest pinned
  t s5_fb_$b 0 - 43 9 "$G5/pins_check.sh" --fallback "$R" "$M"
done
# fallback mode on a layout that is not r3d (REF): it must FAIL, on the step-32 DEF
RS32=$(shasum -a 256 "$T/orch_head_17808ff/runs/wokwi/32-openroad-repairdesignpostgpl/tt_um_attention_head_gf.def" | cut -d' ' -f1)
t s5_fb_ref 1 "FAIL step-32 DEF expected dd4683e6f65f76d9 got $RS32" 42 9 \
  "$G5/pins_check.sh" --fallback "$T/orch_head_17808ff/runs/wokwi" "$T/orch_7026faf_arm64"
# the stage-5 working-tree pin, against a tree holding the old gate and one holding the new gate
for v in old new; do
  D="$W/tree_$v"; mkdir -p "$D/pd_flow/scripts" "$D/pd_flow/postsignoff/waived/scripts" "$D/pd_flow/postsignoff/flow_gate" "$D/pd_flow/final_assembly/eqy_chip"
  ln -s "$REPO/pd_flow/postsignoff/waived_verify" "$D/pd_flow/postsignoff/waived_verify"
  ln -s "$REPO/pd_flow/postsignoff/waived/scripts/vtools_r3" "$D/pd_flow/postsignoff/waived/scripts/vtools_r3"
  ln -s "$REPO/pd_flow/postsignoff/flow_gate/scripts" "$D/pd_flow/postsignoff/flow_gate/scripts"
  ln -s "$REPO/pd_flow/scripts/tt_precheck.sh" "$D/pd_flow/scripts/tt_precheck.sh"
  ln -s "$REPO/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh" "$D/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh"
  if [ $v = old ]; then git -C "$REPO" show 7026faf:pd_flow/scripts/signoff_gate.py > "$D/pd_flow/scripts/signoff_gate.py"
  else cp "$REPO/pd_flow/scripts/signoff_gate.py" "$D/pd_flow/scripts/signoff_gate.py"; fi
  sed "s#^REPO=\"/Users/samuelzhang/Desktop/2B ECE/attention_head_gf\"\$#REPO=\"$D\"#" "$G5/pins_check.sh" > "$W/pins_check_$v.sh"
  [ "$(grep -c "^REPO=\"$D\"\$" "$W/pins_check_$v.sh")" = 1 ] || { echo "sed failed"; exit 2; }
done
t s5_tree_old 1 "$GATE_FAIL_5" 51 0 "$W/pins_check_old.sh" "$T/orch_7026faf_arm64/runs/wokwi" "$T/orch_7026faf_arm64"
t s5_tree_new 0 - 52 0 "$W/pins_check_new.sh" "$T/orch_7026faf_arm64/runs/wokwi" "$T/orch_7026faf_arm64"
if [ $fail -eq 0 ]; then echo "PINS TESTS: as expected"; exit 0; else echo "PINS TESTS: UNEXPECTED RESULT"; exit 1; fi
