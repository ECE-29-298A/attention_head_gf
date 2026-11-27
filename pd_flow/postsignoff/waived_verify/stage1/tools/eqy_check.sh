#!/bin/bash
# A7 of acceptance.txt: chip equivalence of a harden's shipped netlist against the repo RTL, plus its negative
# control, with the frozen script pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh (read-only use).
# PASS iff: the plain run exits 0 with eqy_rc=0 and unmatched_flops=0, AND the NEGCTL=1 run (first mux2_1 I0/I1
# swapped) does NOT pass (eqy_rc != 0), AND both runs proved the same netlist (inputs.sha256 source netlist hash).
# usage: eqy_check.sh <run_dir> <out_dir>
set -uo pipefail
ROOT="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
RUN="$(cd "${1:?run_dir}" && pwd)"; OUT="${2:?out_dir}"; mkdir -p "$OUT/plain" "$OUT/negctl"
bash "$ROOT/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh" "$RUN" "$OUT/plain" > "$OUT/plain/stdout.txt" 2>&1; p=$?
NEGCTL=1 bash "$ROOT/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh" "$RUN" "$OUT/negctl" > "$OUT/negctl/stdout.txt" 2>&1; n=$?
cat "$OUT/plain/RESULT" "$OUT/negctl/RESULT" 2>/dev/null
pr=$(grep -o 'eqy_rc=[0-9]*' "$OUT/plain/RESULT" 2>/dev/null); nr=$(grep -o 'eqy_rc=[0-9]*' "$OUT/negctl/RESULT" 2>/dev/null)
h1=$(grep -A1 '^source netlist' "$OUT/plain/inputs.sha256" | tail -1 | cut -d' ' -f1)
h2=$(grep -A1 '^source netlist' "$OUT/negctl/inputs.sha256" | tail -1 | cut -d' ' -f1)
grep -q "NEGCTL: swapped" "$OUT/negctl/stdout.txt" || { echo "FAIL: the negative control did not mutate the netlist"; exit 1; }
if [ "$p" = 0 ] && [ "$pr" = "eqy_rc=0" ] && [ "$n" != 0 ] && [ "$nr" != "eqy_rc=0" ] && [ -n "$h1" ] && [ "$h1" = "$h2" ]; then
  echo "PASS: equivalent (plain rc=$p, $pr); negative control fails as it must (rc=$n, $nr); netlist $h1"
  exit 0
fi
echo "FAIL: plain rc=$p ($pr), negctl rc=$n ($nr), netlist hashes $h1 / $h2"
exit 1
