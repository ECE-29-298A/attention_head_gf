#!/bin/bash
# All post-layout spot checks of one harden. usage: run_all.sh [check ...]
#   checks: cdc rdc sta ir sdf spice mc (default: all but mc; mc takes about 15 min)
# Environment: see common.sh (CHIP_RUN, PDK, LIBRELANE_IMAGE, SPOT_BUILD). Needs python3, yosys, iverilog,
# cocotb, ngspice, and docker with the LibreLane image (sta, ir). Each check's output goes to
# build/<check>.txt and the verdicts to build/SUMMARY. Exit 0 only if every check run passes.
set -uo pipefail
source "$(dirname "$0")/common.sh"
CHECKS=("$@"); [ ${#CHECKS[@]} -gt 0 ] || CHECKS=(cdc rdc sta ir sdf spice)
script() {  # the command line of one check
  case "$1" in
    cdc) echo cdc/run_cdc.sh ;; rdc) echo rdc/run_rdc.sh ;; sta) echo sta/run_sta.sh ;; ir) echo ir/run_ir_em.sh ;;
    sdf) echo sdf/run_sdf.sh ;; spice) echo spice/run_spice.sh pvt ;; mc) echo spice/run_spice.sh mc ;; *) return 1 ;;
  esac
}
S="$OUT/SUMMARY"
{ echo "post-layout spot checks of $RUN"; echo "netlist sha256 $(shasum -a 256 "$RUN/final/nl/$TOP.nl.v" | cut -c1-16)"
  echo "repo $(git -C "$REPO" rev-parse --short HEAD)$(git -C "$REPO" diff --quiet HEAD -- src test/post_layout_spot_checks || echo ' (with local changes)')"; } > "$S"
fail=0
for c in "${CHECKS[@]}"; do
  cmd=($(script "$c")) || { echo "unknown check: $c" >&2; exit 2; }
  echo "## $c"
  bash "$HERE/${cmd[0]}" "${cmd[@]:1}" > "$OUT/$c.txt" 2>&1; rc=$?
  tail -1 "$OUT/$c.txt"
  [ $rc = 0 ] && echo "PASS  $c" >> "$S" || { echo "FAIL  $c (rc=$rc, see build/$c.txt)" >> "$S"; fail=1; }
done
cat "$S"
exit $fail
