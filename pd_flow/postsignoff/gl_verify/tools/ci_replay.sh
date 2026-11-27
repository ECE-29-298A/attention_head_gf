#!/bin/bash
# gl_verify: replay the tt-gds-action@ttgf26c gl_test "Run tests" step (as logged in CI run
# 45930433662) in a scratch copy: git archive HEAD + a candidate test file + a netlist.
# usage: ci_replay.sh <workdir> <netlist.v> <test_top_qspi.py> <venv> [COCOTB_RANDOM_SEED]
set -u
W="$1"; NL="$2"; TP="$3"; VENV="$4"; SEED="${5:-}"
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
export PDK=gf180mcuD PDK_ROOT=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
export PATH="$VENV/bin:/opt/homebrew/bin:/usr/bin:/bin"
[ -n "$SEED" ] && export COCOTB_RANDOM_SEED="$SEED"
rm -rf "$W"; mkdir -p "$W/tt_submission"
( cd "$REPO" && git archive HEAD ) | tar -x -C "$W"
cp "$TP" "$W/test/top/test_top_qspi.py"
cp "$NL" "$W/tt_submission/tt_um_attention_head_gf.v"
cd "$W"
set -e -o pipefail
cp tt_submission/*.v "test/gate_level_netlist.v"
cd "test"
rm -f tb.vcd tb.fst results.xml
make clean
GATES=yes make
# `make` will return success even if the tests fail, so check results.xml for failed tests.
if python -c 'import cocotb_tools.check_results' 2>/dev/null; then
  python -m cocotb_tools.check_results results.xml
else
  test -f results.xml
  ! grep -E '<(failure|error)' results.xml
fi
