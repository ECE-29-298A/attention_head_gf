#!/bin/bash
# Replays the tt-gds-action gl_test step (ttgf26c) in a scratch copy.
# Usage: glt_ci_gl.sh <scratch-root-with-test-src-python> [netlist]
set -u
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
# VENV=<dir>: use that venv (e.g. cocotb 2.1.0, as CI)
if [ -n "${VENV:-}" ]; then export PATH="$VENV/bin:$PATH"; fi
echo "cocotb $(cocotb-config --version), $(iverilog -V 2>&1 | head -1)"
export PDK=gf180mcuD
export PDK_ROOT=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
R="$1"
if [ $# -ge 2 ]; then cp "$2" "$R/test/gate_level_netlist.v"; fi
cd "$R/test"
rm -f tb.vcd tb.fst results.xml
make clean
GATES=yes make
if python3 -c 'import cocotb_tools.check_results' 2>/dev/null; then
  python3 -m cocotb_tools.check_results results.xml
else
  test -f results.xml
  ! grep -E '<(failure|error)' results.xml
fi
