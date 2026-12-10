#!/usr/bin/env bash
# Behavioural-freeze regression: golden (ca67175f) vs candidate RTL.
#   test/freeze/run_freeze.sh [CANDIDATE_SRC_DIR]
# Env: FREEZE_SRC (candidate src dir, default <repo>/src), FREEZE_INFO (info.yaml
# giving the candidate source list/top, default <src>/../info.yaml),
# FREEZE_TIERS (default "A B C"), FREEZE_BUILD, PYTHON / YOSYS / SBY / EQY /
# IVERILOG / VVP / YOSYS_ABC, FREEZE_SMT_SOLVER. See README.md.
# Exit status: 0 iff the golden manifest (and git anchor) verify, the candidate
# lint passes, and Tier A and Tier B both ran and passed; 3 if a tier was skipped
# via FREEZE_TIERS and everything that ran passed; 1 otherwise.
set -uo pipefail
if [ $# -ge 1 ]; then export FREEZE_SRC="$1"; fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/scripts/common.sh"
export FREEZE_SRC FREEZE_INFO FREEZE_BUILD PYTHON SBY EQY YOSYS YOSYS_ABC IVERILOG VVP FREEZE_SMT_SOLVER
export PYTHONDONTWRITEBYTECODE=1  # keep test/freeze/formal free of __pycache__
TIERS="${FREEZE_TIERS:-A B C}"
mkdir -p "$FREEZE_BUILD"
echo "== behavioural freeze: golden ca67175f vs candidate $FREEZE_SRC"
echo "   candidate list/top from $FREEZE_INFO"
T0=$(date +%s)

# bash 3.2 compatible (macOS): no associative arrays
if verify_manifest && verify_git_anchor; then R_M=PASS; else R_M=FAIL; fi
echo "[manifest] $R_M: golden/ $( [ "$R_M" = PASS ] && echo matches || echo DOES NOT MATCH) golden/MANIFEST.sha256"
if [ "$R_M" != PASS ]; then
  echo "!! The golden copy was edited. It must stay byte-identical to git ca67175f:src."
  echo "== summary: manifest FAIL (tiers not run)"; exit 1
fi

# The candidate must not be (or read from) the golden copy itself.
CAND_FILES=$(yaml_sources "$FREEZE_INFO" "$FREEZE_SRC")
[ -n "$CAND_FILES" ] || { echo "!! no source_files found in $FREEZE_INFO"; echo "== FREEZE FAIL"; exit 1; }
GOLD_REAL=$(cd "$GOLDEN_DIR" && pwd -P)
case "$(cd "$FREEZE_SRC" && pwd -P)/" in "$GOLD_REAL"/*) echo "!! candidate src is inside test/freeze/golden"; echo "== FREEZE FAIL"; exit 1 ;; esac
while IFS= read -r f; do
  [ -f "$f" ] || { echo "!! candidate source missing: $f"; echo "== FREEZE FAIL"; exit 1; }
  case "$(cd "$(dirname "$f")" && pwd -P)/" in "$GOLD_REAL"/*) echo "!! candidate source $f is a golden file"; echo "== FREEZE FAIL"; exit 1 ;; esac
done <<< "$CAND_FILES"

# Lint gate: constructs whose simulation and synthesis semantics differ.
lint_files=(); while IFS= read -r f; do lint_files+=("$f"); done <<< "$CAND_FILES"
if "$PYTHON" "$HERE/scripts/lint.py" "${lint_files[@]}"; then R_L=PASS; else R_L=FAIL; fi
echo "[lint] $R_L"

R_A="not run"; R_B="not run"; R_C="not run"; TT_A=0; TT_B=0; TT_C=0
# Tier B runs in the background while Tier A runs (separate work dirs), unless
# FREEZE_SERIAL=1. Its log is printed when the loop reaches B.
B_BG=0
case " $TIERS " in *" A "*) case " $TIERS " in *" B "*) [ "${FREEZE_SERIAL:-0}" = 1 ] || B_BG=1 ;; esac ;; esac
if [ $B_BG = 1 ]; then
  B_T0=$(date +%s); rm -f "$FREEZE_BUILD/tier_b.rc" "$FREEZE_BUILD/tier_b.t1"
  ( bash "$HERE/scripts/tier_b.sh" > "$FREEZE_BUILD/tier_b.log" 2>&1; echo $? > "$FREEZE_BUILD/tier_b.rc"; date +%s > "$FREEZE_BUILD/tier_b.t1" ) &
  B_PID=$!
  trap 'kill $B_PID 2>/dev/null; exit 130' INT TERM
fi
for t in $TIERS; do
  s=$(date +%s)
  case $t in
    A) bash "$HERE/scripts/tier_a.sh" 2>&1 | tee "$FREEZE_BUILD/tier_a.log"; rc=${PIPESTATUS[0]} ;;
    B) if [ $B_BG = 1 ]; then
         wait $B_PID; cat "$FREEZE_BUILD/tier_b.log"; rc=$(cat "$FREEZE_BUILD/tier_b.rc" 2>/dev/null || echo 1)
         s=$B_T0
       else
         bash "$HERE/scripts/tier_b.sh" 2>&1 | tee "$FREEZE_BUILD/tier_b.log"; rc=${PIPESTATUS[0]}
       fi ;;
    C) mkdir -p "$FREEZE_BUILD/tier_c"
       yaml_sources "$GOLDEN_DIR/info.yaml" "$GOLDEN_DIR/src" > "$FREEZE_BUILD/tier_c/gold.files"
       yaml_sources "$FREEZE_INFO" "$FREEZE_SRC" > "$FREEZE_BUILD/tier_c/cand.files"
       rm -rf "$FREEZE_BUILD/tier_c/w"
       FREEZE_GOLD_INC="$GOLDEN_DIR/src" "$PYTHON" "$HERE/formal/tier_c.py" "$FREEZE_BUILD/tier_c/w" "$FREEZE_BUILD/tier_c/gold.files" \
         "$FREEZE_BUILD/tier_c/cand.files" "$(yaml_top "$GOLDEN_DIR/info.yaml")" "$(yaml_top "$FREEZE_INFO")" \
         2>&1 | tee "$FREEZE_BUILD/tier_c.log"
       rc=0
       if grep -qE '^\[tier C\]   (FAIL|UNKNOWN)' "$FREEZE_BUILD/tier_c.log"; then R_C=DIFF
       elif grep -qE '^\[tier C\]   SKIP' "$FREEZE_BUILD/tier_c.log"; then R_C="PASS (some SKIP)"
       elif grep -qE '^\[tier C\]   PASS' "$FREEZE_BUILD/tier_c.log"; then R_C=PASS
       else R_C=ERROR; fi ;;
    *) echo "unknown tier $t"; exit 2 ;;
  esac
  if [ "$t" != C ]; then [ $rc -eq 0 ] && v=PASS || v=FAIL; eval "R_$t=\$v"; fi
  if [ "$t" = B ] && [ $B_BG = 1 ]; then TT_B=$(( $(cat "$FREEZE_BUILD/tier_b.t1" 2>/dev/null || date +%s) - B_T0 ))
  else eval "TT_$t=$(( $(date +%s) - s ))"; fi
done

echo
echo "== summary ($(( $(date +%s) - T0 )) s)"
echo "   manifest + git anchor             $R_M"
echo "   candidate lint            (gate)  $R_L"
echo "   Tier A formal equivalence (gate)  $R_A  ($TT_A s)"
echo "   Tier B 4-state smoke sim  (gate)  $R_B  ($TT_B s)"
echo "   Tier C per-module (diagnostic)    $R_C  ($TT_C s)"
rc=0
[ "$R_L" = PASS ] || rc=1
for t in A B; do
  eval "v=\$R_$t"
  case " $TIERS " in *" $t "*) [ "$v" = PASS ] || rc=1 ;; *) [ $rc -ne 0 ] || rc=3 ;; esac
done
case $rc in
  0) echo "== FREEZE PASS" ;;
  3) echo "== FREEZE INCOMPLETE (Tier A and Tier B must both run for a PASS; FREEZE_TIERS=$TIERS)" ;;
  *) echo "== FREEZE FAIL"
     [ "$R_A" = FAIL ] && echo "   Tier A: $(grep -m1 '^\[tier A\] FAIL' "$FREEZE_BUILD/tier_a.log" | sed 's/^\[tier A\] FAIL: //')
           log $FREEZE_BUILD/tier_a.log, work dir $FREEZE_BUILD/tier_a"
     if [ "$R_B" = FAIL ]; then
       nb=$(grep -c 'MISMATCH' "$FREEZE_BUILD/tier_b.log")
       if [ "$nb" -gt 0 ]; then
         echo "   Tier B: $nb scenario(s) diverge ($(grep 'MISMATCH' "$FREEZE_BUILD/tier_b.log" | awk '{print $3}' | tr '\n' ' ')); a real behaviour change"
         echo "           first differing lines in $FREEZE_BUILD/tier_b/mismatch_<scenario>.txt"
       else
         echo "   Tier B: $(grep -m1 '^\[tier B\] FAIL' "$FREEZE_BUILD/tier_b.log" | sed 's/^\[tier B\] FAIL: //')"
       fi
       echo "           log $FREEZE_BUILD/tier_b.log, traces in $FREEZE_BUILD/tier_b"
     fi
     echo "   Localise: Tier C above names the module(s) that differ (FAIL/UNKNOWN; SKIP = renamed or"
     echo "   re-ported, not compared). A Tier B MISMATCH or a Tier A counterexample is a real behaviour"
     echo "   change. A Tier A 'NOT PROVEN' is how most deep datapath changes end too: it is a possible"
     echo "   behaviour change until the edit is understood (see README, 'How to use while refactoring')." ;;
esac
exit $rc
