#!/bin/bash
# Netlist-vs-RTL checks of a harden, the three steps the signoff script (final_signoff.sh on physical-design,
# sections 3 and 4) ran:
#   1. chip equivalence of the netlist against the RTL (run_chip_equiv.sh);
#   2. its negative control (one mux in the netlist mutated) must end as an equivalence FAIL, not a crash;
#   3. clock connectivity of the netlist (clk_cone_check.py), with the flop count the equivalence matched.
# usage: run_all.sh [run_dir] [rtl_dir]
#   run_dir default: $CHIP_RUN, else ~/ttharden/orch_7026faf_arm64/runs/wokwi (the accepted final harden)
#   rtl_dir default: <repo>/src
# Results go to test/chip_equiv/build/ (ignored by git). Exit 0 only if all three pass.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
RUN="${1:-${CHIP_RUN:-$HOME/ttharden/orch_7026faf_arm64/runs/wokwi}}"
RTL="${2:-$HERE/../../src}"
OUT="${CHIP_EQUIV_BUILD:-$HERE/build}"
TOP=tt_um_attention_head_gf
if [ -z "${PYTHON:-}" ]; then
  if [ -x /usr/local/bin/python3 ]; then PYTHON=/usr/local/bin/python3; else PYTHON=python3; fi
fi
[ -f "$RUN/final/nl/$TOP.nl.v" ] || { echo "netlist not found: $RUN/final/nl/$TOP.nl.v"; exit 2; }
rm -rf "$OUT/eqy_chip" "$OUT/eqy_chip_negctl"; mkdir -p "$OUT"
fail=0
step() { if [ "$2" = 0 ]; then echo "PASS  $1  ($3)"; else echo "FAIL  $1  ($3)"; fail=1; fi; }

bash "$HERE/run_chip_equiv.sh" "$RUN" "$OUT/eqy_chip" "$RTL" > "$OUT/eqy_chip.console.log" 2>&1; erc=$?
NF="$(sed -n 's/.*netlist_flops=\([0-9][0-9]*\).*/\1/p' "$OUT/eqy_chip/RESULT" 2>/dev/null)"
step "chip equivalence" $erc "$(cat "$OUT/eqy_chip/RESULT" 2>/dev/null)"

NEGCTL=1 bash "$HERE/run_chip_equiv.sh" "$RUN" "$OUT/eqy_chip_negctl" "$RTL" > "$OUT/eqy_chip_negctl.console.log" 2>&1; nrc=$?
nok=1; [ $nrc -ne 0 ] && grep -q '^NEGCTL: swapped' "$OUT/eqy_chip_negctl.console.log" \
  && grep -q '^eqy_rc=2 .*unmatched_flops=0 .*negctl=1$' "$OUT/eqy_chip_negctl/RESULT" 2>/dev/null && nok=0
step "negative control ends as an equivalence FAIL" $nok "rc=$nrc; $(cat "$OUT/eqy_chip_negctl/RESULT" 2>/dev/null)"

"$PYTHON" -I "$HERE/clk_cone_check.py" "$RUN/final/nl/$TOP.nl.v" --expect-flops "${NF:--1}" > "$OUT/clk_cone.txt" 2>&1
step "clock connectivity (${NF:-?} flops)" $? "$(tail -1 "$OUT/clk_cone.txt")"

if [ $fail = 0 ]; then echo "== CHIP EQUIV PASS"; else echo "== CHIP EQUIV FAIL"; fi
exit $fail
