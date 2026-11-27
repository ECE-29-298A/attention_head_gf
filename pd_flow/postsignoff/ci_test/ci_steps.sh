#!/usr/bin/env bash
# Steps 3-7 of .github/workflows/test.yaml, verbatim, run from the repo root of a
# copy. Unlike GitHub (which stops at the first failing step) every step runs so
# that the later steps are exercised too; each step's exit status is recorded.
# Usage (inside cidiv-ci:2404, cwd = repo copy): bash ci_steps.sh <logdir>
set -u
LOG=${1:?logdir}
mkdir -p "$LOG"
{
  echo "uname: $(uname -m)"; . /etc/os-release; echo "os: $PRETTY_NAME"
  echo "python: $(python --version 2>&1) ($(command -v python))"
  echo "iverilog: $(iverilog -V 2>&1 | head -1)"
  echo "verilator: $(verilator --version)"
  echo "dpkg: $(dpkg-query -W -f='${Package} ${Version}  ' iverilog verilator)"
  pip list 2>/dev/null | grep -iE '^(cocotb|pytest|numpy) '
} > "$LOG/versions.txt" 2>&1
cat "$LOG/versions.txt"

step() {  # name, then a bash -e script
  local name=$1; shift
  local t0=$SECONDS
  ( bash -e -c "$1" ) > "$LOG/$name.log" 2>&1
  local rc=$?
  echo "$name rc=$rc ($((SECONDS - t0)) s)" | tee -a "$LOG/summary.txt"
}
: > "$LOG/summary.txt"

step step3_run_tests '
cd test
make clean
make
python -m cocotb_tools.check_results results.xml'

step step4_block_tests '
cd test/blocks
for block in mac_unit max_reg exp_lut; do
  rm -rf sim_build/$block results.xml
  make $block
  python -m cocotb_tools.check_results results.xml
done'

step step5_controller 'python test/controller/run.py'
step step6_divider 'python test/divider/run.py'
step step7_spi_byte 'make -C test/spi_byte test lint'
