#!/bin/bash
# Agent 2 independent reference: SBY run of ctrl_ref.sv against an attention_controller.
# Usage: run_ref.sh <rtl_dir with attention_controller.sv + submodules> <outdir> [mode=prove|bmc|cover] [depth] [defines]
#   prove: k-induction with -DLEMMAS (golden-encoding lemmas, asserted). bmc: no lemmas (mutant kills).
set -u
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
HERE="$(cd "$(dirname "$0")" && pwd)"
RTL="$(cd "$1" && pwd)"; OUT=$2; MODE=${3:-prove}; DEPTH=${4:-3}; EXTRA=${5:-}
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
rm -rf "$OUT"/ref "$OUT"/*.v "$OUT"/*.sv
for f in attention_controller.sv divider.v exp_lut.v mac_unit.v max_reg.v ripple_add.v; do cp "$RTL/$f" "$OUT/"; done
cp "$HERE/ctrl_ref.sv" "$OUT/"; chmod u+w "$OUT"/*
DEF="$EXTRA"; SMODE=$MODE; ENG="smtbmc z3"; [ "$MODE" = bmc ] && ENG="abc bmc3"
case $MODE in prove) DEF="$DEF -DLEMMAS";; cover) DEF="$DEF -DREF_COVERS";; bmc) ;; esac
if [ "$MODE" = prove ]; then LW="connect -set w_state dut.state
connect -set w_oi dut.output_index
connect -set w_pos dut.pos
connect -set w_token dut.token
connect -set w_nib dut.nibble
connect -set w_q dut.q
connect -set w_sp dut.second_pass
connect -set w_sd dut.score_done
connect -set w_fo dut.flash_open
connect -set w_dstate dut.divider_unit.state
connect -set w_dstep dut.divider_unit.step"; else LW=""; fi
cat > "$OUT/ref.sby" <<SBY
[options]
mode $SMODE
depth $DEPTH

[engines]
$ENG

[script]
read_verilog -sv ripple_add.v mac_unit.v max_reg.v exp_lut.v divider.v
read_verilog -sv attention_controller.sv
read_verilog -formal -sv $DEF ctrl_ref.sv
hierarchy -top ctrl_ref
proc -norom
# guards: no init values outside the observer, no formal cells in the DUT, no latches/async flops
select -assert-none a:init ctrl_ref/seen %d
select -assert-none t:\$assume t:\$assert t:\$cover t:\$check t:\$live t:\$fair t:\$initstate t:\$anyconst t:\$anyseq %u %u %u %u %u %u %u %u ctrl_ref/* %d
select -assert-none t:\$dlatch t:\$adff t:\$adffe t:\$dffsr t:\$aldff t:\$sr
flatten
connect -set w_load dut.mac.load
connect -set w_sub dut.mac.subtract
connect -set w_sen dut.mac.score_en
connect -set w_first dut.mac.first
connect -set w_aen dut.mac.accum_en
connect -set w_amode dut.mac.accum_mode
connect -set w_qi dut.mac.qi
connect -set w_ki dut.mac.ki
connect -set w_v dut.mac.v
connect -set w_sel dut.mac.sel
connect -set w_bsel dut.mac.bit_sel
connect -set w_L dut.mac.L
connect -set w_men dut.max_unit.en
connect -set w_mfirst dut.max_unit.first
connect -set w_dstart dut.divider_unit.start
connect -set w_dshift dut.divider_unit.shift
connect -set w_ddone dut.divider_unit.done
connect -set w_den dut.divider_unit.denominator
connect -set w_eshift dut.exponent_unit.shift
$LW
prep -top ctrl_ref
check -assert

[files]
attention_controller.sv
divider.v
exp_lut.v
mac_unit.v
max_reg.v
ripple_add.v
ctrl_ref.sv
SBY
cd "$OUT" && /usr/local/bin/python3 ~/.local/bin/sby -f ref.sby > sby.log 2>&1
rc=$?
st=$(grep -o "DONE ([A-Z]*" sby.log | tail -1 | sed 's/DONE (//')
fr=$(grep -o "was asserted in frame [0-9]*" sby.log | head -1)
[ -n "$fr" ] && st="FAIL($fr)"
echo "$st rc=$rc $(grep -o 'Elapsed clock time.*' sby.log | tail -1)"
exit $rc
