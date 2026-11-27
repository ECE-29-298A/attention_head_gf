#!/bin/bash
# Agent 2: RTL mutants through the independent reference.
#  prove: lemmas (golden encoding), k-induction depth 3. PASS = satisfies every reference property;
#         basecase FAIL = real counterexample from reset; induction-only FAIL = inconclusive.
#  bmc:   no lemmas, abc bmc3 depth 175 (covers the command phase and the first data nibbles).
# Usage: run_ref_mutants.sh <mutant.sv>...
HERE="$(cd "$(dirname "$0")" && pwd)"; R="$HERE/.."
for f in "$@"; do
  n=$(basename "$f" .sv); d="$HERE/mutdirs/$n"; mkdir -p "$d"; cp "$R"/../snapshot/*.v "$d/"; cp "$f" "$d/attention_controller.sv"
  p=$("$HERE/run_ref.sh" "$d" "$HERE/runs/${n}_prove" prove 3 2>&1 | head -1)
  pf=$(grep -o "failed assertion [^ ]*" "$HERE/runs/${n}_prove/sby.log" | sort -u | head -3 | tr '\n' ' ')
  pb=$(grep -c "basecase: .*Status: failed" "$HERE/runs/${n}_prove/sby.log")
  b=$(timeout 300 "$HERE/run_ref.sh" "$d" "$HERE/runs/${n}_bmc" bmc 175 2>&1 | head -1)
  echo "$n | prove: ${p%% *} basecase_fail=$pb $pf| bmc175: ${b:-TIMEOUT}"
done
