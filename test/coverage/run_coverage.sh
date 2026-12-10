#!/bin/bash
# Code and functional coverage of every RTL testbench (method: test/coverage/README.md).
#
# Runs the unchanged tests on Verilator with --coverage, in a temporary copy of src/, test/ and
# python/, with the observer monitors in monitors/ bound into the RTL. Nothing in the repo is
# modified. The block Makefile of the COPY gets two build-only edits: it appends the monitor
# files, and it uses Verilator's -GOUTPUTS instead of Icarus's -Pmac_unit.OUTPUTS.
#
# Usage: test/coverage/run_coverage.sh [outdir]      (default: build/coverage, not in git)
# Needs: Verilator 5.036 or later, cocotb, Python 3.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/test/coverage"
OUT="${1:-$ROOT/build/coverage}"
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
rsync -a --exclude sim_build --exclude __pycache__ --exclude results.xml --exclude '*.fst' \
    "$ROOT/src" "$ROOT/test" "$ROOT/python" "$TMP/"
M="$HERE/monitors"
ALL="$M/ctrl_fcov.sv $M/mac_unit_fcov.sv $M/ripple_add_fcov.sv $M/max_reg_fcov.sv $M/exp_lut_fcov.sv $M/divider_fcov.sv"

echo "== block tests (cocotb, Verilator)"
cd "$TMP/test/blocks"
sed -i.orig -e 's#^VERILOG_SOURCES = \(.*\)$#VERILOG_SOURCES = \1 $(FCOV)#' \
            -e 's#-Pmac_unit\.OUTPUTS=#-GOUTPUTS=#' Makefile
for spec in "max_reg:$M/max_reg_fcov.sv" "exp_lut:$M/exp_lut_fcov.sv" \
            "mac_unit:$M/mac_unit_fcov.sv $M/ripple_add_fcov.sv"; do
    block=${spec%%:*}; monitors=${spec#*:}
    rm -rf sim_build results.xml coverage.dat
    make "$block" SIM=verilator FCOV="$monitors" EXTRA_ARGS="--coverage -Wno-fatal" > "$OUT/$block.log" 2>&1
    python3 -m cocotb_tools.check_results results.xml
    mv coverage.dat "$OUT/$block.dat"
    echo "$block: tests pass"
done

echo "== divider and controller (Verilator)"
cd "$TMP"
FCOV="$M/divider_fcov.sv" python3 "$HERE/run_verilator_tb.py" "$TMP" "$OUT" divider
FCOV="$ALL" python3 "$HERE/run_verilator_tb.py" "$TMP" "$OUT" controller

echo "== top (cocotb, Verilator)"
FCOV="$ALL" PYTHONPATH="$TMP/test/top:$TMP/python/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 "$HERE/run_top.py" "$TMP" "$OUT" > "$OUT/top.log" 2>&1
echo "top: tests pass"

report() { # title, dat files...
    local title=$1; shift
    echo; echo "#### $title"
    python3 "$HERE/code_coverage.py" "$@"
    python3 "$HERE/functional_coverage.py" --misses "$@"
}
{
    report max_reg "$OUT/max_reg.dat"
    report exp_lut "$OUT/exp_lut.dat"
    report mac_unit "$OUT/mac_unit.dat"
    report divider "$OUT/divider.dat"
    for o in 8 4 2; do report "controller OUTPUTS=$o (seeds 298, 2026, 16)" "$OUT"/controller${o}_*.dat; done
    report "top (OUTPUTS=8)" "$OUT/top.dat"
} | tee "$OUT/SUMMARY.txt"
echo; echo "Summary: $OUT/SUMMARY.txt"
