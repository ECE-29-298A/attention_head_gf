#!/bin/bash
# Reset-release proof on the RTL in src/ (yosys only): see rdc_check.py.
set -uo pipefail
source "$(dirname "$0")/../common.sh"
O="$OUT/rdc"; rm -rf "$O"; mkdir -p "$O"; cd "$O" || exit 2
S="$REPO/src"
yosys -q -l yosys_comb.log -p "read_verilog -sv -I$S $S/project.v $S/attention_controller.sv $S/mac_unit.v $S/ripple_add.v $S/max_reg.v $S/exp_lut.v $S/divider.v; prep -flatten -top $TOP; memory_map; opt_clean; dffunmap; select -assert-none t:\$mem* t:\$adff t:\$dlatch t:\$aldff t:\$dffsr t:\$dffe t:\$sdff*; expose -evert-dff; opt_clean; select -assert-none t:\$dff; rename $TOP comb; write_verilog -noattr comb.v" > /dev/null 2>&1 \
  || { echo "yosys could not build the next-state function (see $O/yosys_comb.log)"; exit 2; }
python3 -I "$HERE/rdc/rdc_check.py" "$O" | tee rdc.txt
exit "${PIPESTATUS[0]}"
