#!/usr/bin/env bash
# Verifier's fail-open controls for pd_flow/postsignoff/integration/expect_compare.sh and for the comparison and
# status lines of final_signoff.sh (working-tree files, sha256 dfce6e7d... and 939ab325...). Real runs are read
# only; the test runs are symlinks or small files in the scratch dir. No harden is run.
# usage: controls.sh <new scratch dir ~/ttharden/wvv_*>
# Prints one line per control: OK when the script fails closed or behaves as stated; FAILS-OPEN when it reports
# SAME or exits 0 although it should not; NOT-SHOWN when SUMMARY does not say what was (not) checked.
set -u
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
I="$REPO/pd_flow/postsignoff/integration"
W="${1:-}"
case "$W" in "$HOME"/ttharden/wvv_*) ;; *) echo "usage: $0 <new scratch dir ~/ttharden/wvv_*>"; exit 2;; esac
[ -e "$W" ] && { echo "scratch $W exists: use a fresh name"; exit 2; }
mkdir -p "$W"
T=$HOME/ttharden; TOP=tt_um_attention_head_gf
EXP=$T/wv_r3p_r3d_arm/runs/wokwi; A=$T/orch_7026faf_arm64/runs/wokwi; X=$T/orch_7026faf_amd64/runs/wokwi
EC="$I/expect_compare.sh"
cmp -s "$EC" "$T/orch_tools/expect_compare.sh" && echo "INFO  expect_compare.sh = orch_tools copy" || echo "INFO  expect_compare.sh differs from the orch_tools copy"
echo "INFO  sha256 expect_compare.sh $(shasum -a 256 "$EC" | cut -c1-16), final_signoff.sh $(shasum -a 256 "$I/final_signoff.sh" | cut -c1-16)"
ok=0; fo=0; ns=0
# r <ok|bad> <text> [label when bad: FAILS-OPEN (default) or NOT-SHOWN]
r() { if [ "$1" = ok ]; then ok=$((ok+1)); echo "OK          $2"; elif [ "${3:-}" = NOT-SHOWN ]; then ns=$((ns+1)); echo "NOT-SHOWN   $2"; else fo=$((fo+1)); echo "FAILS-OPEN  $2"; fi; }
ec() { local o="$W/$1.txt"; shift; bash "$EC" "$@" > "$o" 2>&1; echo $? > "$o.rc"; }
cnt() { grep -c " $2\$" "$W/$1.txt"; }
rcof() { cat "$W/$1.txt.rc"; }

# test runs
mkdir -p "$W/empty1" "$W/empty2"
mklink() {  # mklink <dir>: a run whose final views are symlinks to the rehearsal's
  for f in nl/$TOP.nl.v pnl/$TOP.pnl.v def/$TOP.def odb/$TOP.odb gds/$TOP.gds spef/max/$TOP.max.spef spef/nom/$TOP.nom.spef spef/min/$TOP.min.spef; do
    mkdir -p "$1/final/$(dirname $f)"; ln -s "$EXP/final/$f" "$1/final/$f"
  done
}
mklink "$W/links"
mklink "$W/badgds"; rm "$W/badgds/final/gds/$TOP.gds"; head -c 4096 "$EXP/final/gds/$TOP.gds" > "$W/badgds/final/gds/$TOP.gds"
mklink "$W/textgds"; rm "$W/textgds/final/gds/$TOP.gds"; echo "not a gds" > "$W/textgds/final/gds/$TOP.gds"
mklink "$W/nospef"; rm -r "$W/nospef/final/spef/nom"
mkdir -p "$W/norepo"

# E1 the real comparison, reproduced: 16 SAME, rc 0, and the same text as signoff_7026faf/expect_compare.txt
ec e1 "$REPO" "$EXP" "$A" "$X"
[ "$(rcof e1)$(cnt e1 SAME)$(cnt e1 DIFFERENT)" = 0160 ] && cmp -s "$W/e1.txt" "$I/signoff_7026faf/expect_compare.txt" && v=ok || v=bad
r $v "E1 rehearsal vs the two 7026faf builds: rc $(rcof e1), $(cnt e1 SAME) SAME, $(cnt e1 DIFFERENT) DIFFERENT; text = signoff_7026faf/expect_compare.txt"
# E2 a different layout (REF) as the expected run: every view DIFFERENT, rc 1
ec e2 "$REPO" "$T/orch_head_17808ff/runs/wokwi" "$A"
[ "$(rcof e2)$(cnt e2 DIFFERENT)" = 18 ] && v=ok || v=bad
r $v "E2 REF as the expected run: rc $(rcof e2), $(cnt e2 DIFFERENT) of 8 DIFFERENT"
# E3 the run has no files: DIFFERENT with got=missing, rc 1
ec e3 "$REPO" "$EXP" "$W/empty1"
[ "$(rcof e3)$(cnt e3 DIFFERENT)$(grep -c 'got=missing' "$W/e3.txt")" = 188 ] && v=ok || v=bad
r $v "E3 run without files: rc $(rcof e3), $(cnt e3 DIFFERENT) DIFFERENT, $(grep -c 'got=missing' "$W/e3.txt") got=missing"
# E4 both sides without files: never SAME
ec e4 "$REPO" "$W/empty2" "$W/empty1"
[ "$(rcof e4)$(cnt e4 SAME)" = 10 ] && v=ok || v=bad
r $v "E4 expected run and run both without files: rc $(rcof e4), $(cnt e4 SAME) SAME"
# E5 symlinks to the rehearsal's files: all SAME (positive control of the test runs)
ec e5 "$REPO" "$EXP" "$W/links"
[ "$(rcof e5)$(cnt e5 SAME)" = 08 ] && v=ok || v=bad
r $v "E5 run of symlinks to the rehearsal's views: rc $(rcof e5), $(cnt e5 SAME) SAME"
# E6 truncated GDS, text GDS, a missing SPEF: only that view DIFFERENT, rc 1
for c in badgds textgds nospef; do
  ec e6_$c "$REPO" "$EXP" "$W/$c"
  [ "$(rcof e6_$c)$(cnt e6_$c SAME)$(cnt e6_$c DIFFERENT)" = 171 ] && v=ok || v=bad
  r $v "E6 $c: rc $(rcof e6_$c), $(cnt e6_$c SAME) SAME, $(cnt e6_$c DIFFERENT) DIFFERENT ($(grep DIFFERENT "$W/e6_$c.txt" | awk '{print $2}'))"
done
# E7 the GDS tool cannot run (wrong repo argument): gds_notime DIFFERENT, but labelled missing although both files exist
ec e7 "$W/norepo" "$EXP" "$W/links"
[ "$(rcof e7)$(grep gds_notime "$W/e7.txt" | grep -c 'expect=missing got=missing DIFFERENT')" = 11 ] && v=ok || v=bad
r $v "E7 GDS tool missing: rc $(rcof e7), gds_notime DIFFERENT (fails closed; prints expect=missing got=missing, files exist)"
# E8 no run argument: no line, exit 0
ec e8 "$REPO" "$EXP"
[ "$(rcof e8)" != 0 ] && v=ok || v=bad
r $v "E8 no run given: rc $(rcof e8), $(wc -l < "$W/e8.txt" | tr -d ' ') lines (final_signoff.sh always passes two runs)"
# E9 the expected run is the run under test: SAME by construction
ec e9 "$REPO" "$A" "$A"
[ "$(rcof e9)" != 0 ] && v=ok || v=bad
r $v "E9 EXPECT = the run under test: rc $(rcof e9), $(cnt e9 SAME) SAME (no guard; final_signoff.sh takes EXPECT from the environment)"
# E10 too few arguments: an error, not a pass
ec e10 "$REPO"
[ "$(rcof e10)" != 0 ] && v=ok || v=bad
r $v "E10 one argument: rc $(rcof e10)"

# F1 final_signoff.sh's own arm64/amd64 view comparison (its lines 47-50, run verbatim) with the files missing on both sides
L=$(sed -n '47,50p' "$I/final_signoff.sh")
echo "$L" | grep -q 'for f in final/nl' || { echo "lines 47-50 are not the comparison loop"; exit 2; }
for pair in "both:$W/empty1:$W/empty2" "one:$A:$W/empty2"; do
  n=${pair%%:*}; rest=${pair#*:}; R=${rest%%:*}; RX=${rest#*:}
  ( R="$R"; RX="$RX"; TOP=$TOP; eval "$L" ) > "$W/f1_$n.txt" 2>&1
done
[ "$(grep -c ' SAME$' "$W/f1_both.txt")" = 0 ] && v=ok || v=bad
r $v "F1 final_signoff.sh lines 47-50, files missing on both sides: $(grep -c ' SAME$' "$W/f1_both.txt") of 4 SAME"
[ "$(grep -c ' DIFFERENT$' "$W/f1_one.txt")" = 4 ] && v=ok || v=bad
r $v "F1 same lines, files missing on one side: $(grep -c ' DIFFERENT$' "$W/f1_one.txt") of 4 DIFFERENT"
# F2 the status in a note line: rc=\$? is expanded before the \$(grep ...) of the same line runs
o=$(bash -c 'note() { echo "$*"; }; (exit 3); note "identity with the rehearsal rc=$? ($(grep -c x /dev/null) views SAME)"')
[ "$o" = "identity with the rehearsal rc=3 (0 views SAME)" ] && v=ok || v=bad
r $v "F2 note \"... rc=\$? (\$(grep -c ...))\" keeps the status of the command before it: '$o'"
# F3 an unset EXPECT: the identity block is skipped without a line in SUMMARY
grep -q '^if \[ -n "${EXPECT:-}" \]; then$' "$I/final_signoff.sh" && ! grep -q 'EXPECT.*not checked\|NOT CHECKED' "$I/final_signoff.sh" && v=bad || v=ok
r $v "F3 EXPECT unset: no identity line and no 'not checked' line in SUMMARY (by reading lines 64-68)" NOT-SHOWN
# F4 the bands used are not written to SUMMARY (only the gate's last line is)
grep -o 'note "gate.*' "$I/final_signoff.sh" | grep -q 'BANDARG' && v=ok || v=bad
r $v "F4 a loosened --slew-band/--fanout-band is not visible in SUMMARY (gate_*.txt has it; by reading lines 35 and 45)" NOT-SHOWN
# F5 the script's own exit status: it ends with cat SUMMARY, so it is 0 whatever failed
[ "$(tail -1 "$I/final_signoff.sh")" = 'echo "FINAL_SIGNOFF done"; cat "$S"' ] && v=bad || v=ok
r $v "F5 final_signoff.sh exits 0 whatever failed (last line: echo FINAL_SIGNOFF done; cat SUMMARY); each step's rc is kept in SUMMARY only"
echo "$ok OK, $fo FAILS-OPEN, $ns NOT-SHOWN"
