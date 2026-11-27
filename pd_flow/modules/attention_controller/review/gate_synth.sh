#!/bin/bash
# Agent 2: map attention_controller (OUTPUTS=8, submodules flattened) to GF180 7-track cells
# (recipe of pd_flow/scripts/synth_area.py: synth -flatten; dfflibmap; abc -liberty, TT 025C 3V30).
# Usage: gate_synth.sh <out.v> [rtl_dir]
set -eu
export PATH="/opt/homebrew/bin:$PATH"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUTV=$1; RTL="$(cd "${2:-$HERE/../snapshot}" && pwd)"
LIB=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib
T="$(mktemp -d "${TMPDIR:-/tmp}/ac_synth.XXXXXX")"
for f in attention_controller.sv divider.v exp_lut.v mac_unit.v max_reg.v ripple_add.v; do cp "$RTL/$f" "$T/"; done
( cd "$T" && yosys -q -l synth.log -p "read_liberty -lib $LIB; read_verilog -sv ripple_add.v mac_unit.v max_reg.v exp_lut.v divider.v attention_controller.sv; hierarchy -check -top attention_controller; synth -flatten -top attention_controller; dfflibmap -liberty $LIB; abc -liberty $LIB; opt_clean -purge; check -assert; tee -o stat.txt stat -liberty $LIB; write_verilog -noattr out.v" )
cp "$T/out.v" "$OUTV"; cp "$T/stat.txt" "${OUTV%.v}.stat.txt"
grep "Chip area" "$T/stat.txt"; rm -rf "$T"
