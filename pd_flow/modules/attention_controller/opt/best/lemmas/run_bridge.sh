#!/bin/bash
# run_bridge.sh <cand_dir> <OUTPUTS>: B (golden + observers) vs C' (candidate + observers), top = attention_controller,
# neighbours (wc_ref2 mac_unit c09, ripple_add, max_reg, exp_lut, divider c06) flattened in.
#  step : Yosys equiv_make (all same-named nets/flops, observers included; token, output_index and the
#         token-derived nets first/run_end excluded) + equiv_simple + equiv_induct (unbounded induction step,
#         hypothesis = conjunction of all equivalences) + equiv_status -assert.
#  base : on each side separately, sat -seq 2 from an all-undef initial state with rst_n = 0 in step 1 proves
#         obs_tk = 0 and obs_lg = 1 in step 2 and obs_st = the candidate's IDLE code (the relation holds after every reset; the other matched flops are
#         the same physical flops: reset ones equal by reset, unreset ones the name-matched power-up state).
set -u
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
H="$(cd "$(dirname "$0")" && pwd)"; C="$1"; n=$(basename "$C"); O=$2
python3 "$H/make_bridge.py" "$C" > /dev/null || exit 1
IC=$(python3 -c "import re,sys; t=open(sys.argv[1]).read(); print(re.search(r\"IDLE = 3.d(\\d)\", t).group(1))" "$C/attention_controller.sv")
T="$H/../runs/$n/bridge_O$O"; rm -rf "$T"; mkdir -p "$T"
S=/Users/samuelzhang/ttharden/wc_ref2/src
cp "$H/B_gold.sv" "$T/gold.sv"; cp "$H/C_$n.sv" "$T/gate.sv"
for f in mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v; do cp "$S/$f" "$T/"; done
cd "$T"
cat > step.ys <<EOF
read_verilog -sv gold.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v
chparam -set OUTPUTS $O attention_controller
prep -flatten -top attention_controller
memory_map
opt_clean
rename attention_controller gold
design -stash gold
read_verilog -sv gate.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v
chparam -set OUTPUTS $O attention_controller
prep -flatten -top attention_controller
memory_map
opt_clean
rename attention_controller gate
design -stash gate
design -copy-from gold -as gold gold
design -copy-from gate -as gate gate
equiv_make -blacklist blacklist.txt gold gate equiv
hierarchy -top equiv
equiv_simple -seq 2
equiv_induct -seq 1
equiv_status -assert
EOF
printf "state\ntoken\noutput_index\nmac.first\nmax_unit.first\nrun_end\nmac.L_next\n" > blacklist.txt
yosys -q -l step.log step.ys > /dev/null 2>&1; rs=$?
st=$(grep -o "Found [0-9]* \$equiv cells.*\|Of those cells [0-9]* are proven and [0-9]* are unproven" step.log | tr '\n' ' ')
RB=""
for side in gold gate; do
    f=$side.sv
cat > base_$side.ys <<EOF
read_verilog -sv $f mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v
chparam -set OUTPUTS $O attention_controller
prep -flatten -top attention_controller
memory_map
opt_clean
sat -seq 2 -set-init-undef -enable_undef -set-def-inputs -set-at 1 rst_n 0 -prove-skip 1 -prove obs_tk 4'd0 -prove obs_lg 1'b1 -prove obs_st 3'd$IC -show-ports
EOF
    yosys -q -l base_$side.log base_$side.ys > /dev/null 2>&1; RB="$RB $side:$( [ $? = 0 ] && grep -q 'SUCCESS' base_$side.log && echo PASS || echo FAIL)"
done
echo "$n O$O: step=$( [ $rs = 0 ] && echo PASS || echo FAIL) [$st] base=[$RB ]"
