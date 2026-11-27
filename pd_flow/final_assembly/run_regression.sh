#!/bin/bash
# Final-assembly regression: the project's unmodified tests on src/, each block checked separately,
# mac_unit at OUTPUTS 8/4/2, controller at 8/4/2 (run.py default), top at OUTPUTS 8/4/2, spi_byte, Verilator lint.
# usage: run_regression.sh <log_dir>     summary in <log_dir>/SUMMARY; exit != 0 if any suite fails
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOG="${1:?log dir}"; mkdir -p "$LOG"; LOG="$(cd "$LOG" && pwd)"
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
PY=/usr/local/bin/python3
cd "$ROOT"
run() { local name=$1; shift; local t0=$(date +%s); ( "$@" ) > "$LOG/$name.log" 2>&1; local rc=$?
        echo "$name rc=$rc $(( $(date +%s) - t0 ))s" >> "$LOG/SUMMARY"; }
blk() { # block, [OUTPUTS]
  cd test/blocks && rm -rf "sim_build/$1${2:+_$2}" results.xml && if [ -n "${2:-}" ]; then OUTPUTS=$2 make "$1"; else make "$1"; fi \
    && $PY -m cocotb_tools.check_results results.xml; }
SRCS="src/project.v src/attention_controller.sv src/mac_unit.v src/ripple_add.v src/max_reg.v src/exp_lut.v src/divider.v"
: > "$LOG/SUMMARY"
sha256sum_cmd() { shasum -a 256 $SRCS src/config.json; }
sha256sum_cmd > "$LOG/src.sha256"
run python     $PY -m pytest -q python/test_attention_model.py &
run divider    $PY test/divider/run.py &
run controller $PY test/controller/run.py &
run top8       $PY test/top/run.py --outputs 8 &
wait
run top4       $PY test/top/run.py --outputs 4 &
run top2       $PY test/top/run.py --outputs 2 &
run tt_make    bash -c 'cd test && make clean && make -B && '"$PY"' -m cocotb_tools.check_results results.xml' &
run spi_byte   bash -c "PATH=/Library/Frameworks/Python.framework/Versions/3.12/bin:\$PATH; cd test/spi_byte && make test lint PYTHON=$PY" &
wait
run blk_mac_unit_8 blk mac_unit 8
run blk_mac_unit_4 blk mac_unit 4
run blk_mac_unit_2 blk mac_unit 2
run blk_max_reg    blk max_reg
run blk_exp_lut    blk exp_lut
run lint_top_Wall  verilator --lint-only -Wall --top-module tt_um_attention_head_gf $SRCS
run lint_top       verilator --lint-only --top-module tt_um_attention_head_gf $SRCS
sort "$LOG/SUMMARY" -o "$LOG/SUMMARY"; cat "$LOG/SUMMARY"
! grep -qv " rc=0 " "$LOG/SUMMARY"
