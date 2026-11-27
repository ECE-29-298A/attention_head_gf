#!/bin/bash
# Final assembly: every module's frozen contract on the shipped src/ file (sequential, 3 jobs each).
# usage: run_contracts.sh [module ...]     results in pd_flow/final_assembly/contracts/<module>/
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
OUT=pd_flow/final_assembly/contracts; mkdir -p $OUT
M=pd_flow/modules
mods="${@:-ripple_add max_reg exp_lut divider mac_unit attention_controller}"
for m in $mods; do
  case $m in
    ripple_add) args=(--rtl src/ripple_add.v) ;;
    max_reg) args=(--rtl src/max_reg.v) ;;
    exp_lut) args=(--rtl src/exp_lut.v) ;;
    divider) args=(--rtl src/divider.v --lemmas $M/divider/opt/best/divider_lemmas.sv) ;;
    mac_unit) args=(--rtl src/mac_unit.v) ;;
    attention_controller) args=(--rtl src/attention_controller.sv --lemmas $M/attention_controller/opt/best/attention_controller_lemmas.sv) ;;
  esac
  (cd $M/$m/verif && shasum -a 256 -c ../CONTRACT.sha256 > "$ROOT/$OUT/$m.contract_check.txt" 2>&1); cc=$?
  t0=$(date +%s)
  rm -rf "$OUT/$m"
  bash $M/$m/verif/run_all.sh "${args[@]}" --out "$OUT/$m" --jobs 3 > "$OUT/$m.console.log" 2>&1; rc=$?
  echo "$m contract_check_rc=$cc run_all_rc=$rc $(( $(date +%s) - t0 ))s args: ${args[*]}" >> $OUT/SUMMARY
done
