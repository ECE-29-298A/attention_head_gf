#!/bin/bash
# Agent 2: does `connect -set` (no -nounset) in the frozen mac_unit / divider lemma_prep.py leave the
# lemma taps (lw_*) undriven, or cut a DUT net? Builds each contract's seq_eq miter exactly as its
# run_all.sh does (golden vs candidate, lemmas via the contract's own lemma_prep.py), applies the
# generated seq_lemmas.ys as is (-set) and with -nounset, and compares the resulting designs.
set -u
M="$(cd "$(dirname "$0")/../../.." && pwd)"; PY=/usr/local/bin/python3; H="$(cd "$(dirname "$0")" && pwd)"
one() { # name verifdir golden cand lemmas cfg miter dutmod fvname extra_gold
  local n=$1 V=$2 G=$3 C=$4 L=$5 c=$6 top=$7 mod=$8 fv=$9 defs=${10}
  local d="$H/$n"; rm -rf "$d"; mkdir -p "$d"; cd "$d"
  if [ $mod = mac_unit ]; then
    cat "$G" "$M/mac_unit/snapshot/ripple_add.v" | perl -pe 's/\bmodule mac_unit\b/module mac_gold/; s/\bripple_add\b/ripple_add_gold/g' > gold.v
    if grep -q "module ripple_add" "$C"; then cp "$C" $fv; else cat "$C" "$M/mac_unit/snapshot/ripple_add.v" > $fv; fi
  else
    sed "s/^module $mod #/module ${mod}_gold #/; s/^module $mod(/module ${mod}_gold(/; s/^module $mod (/module ${mod}_gold (/" "$G" > gold.v
    cp "$C" $fv
  fi
  cp "$V/formal/$top.sv" .; echo '// RTL mode' > fv_mode.vh; echo '// no lemmas' > seq_lemmas.vh; echo '# no lemmas' > seq_lemmas.ys
  yosys -q -p "read_verilog -formal -sv $defs $top.sv; read_verilog -formal -sv gold.v; read_verilog -formal -sv $fv; hierarchy -top $top; proc; flatten; write_json widths.json" || return 1
  $PY "$V/formal/lemma_prep.py" gen "$L" $c widths.json seq_lemmas.vh seq_lemmas.ys | tail -1
  sed 's/^connect -set /connect -nounset -set /' seq_lemmas.ys > seq_lemmas_nounset.ys
  for v in set nounset; do
    f=seq_lemmas.ys; [ $v = nounset ] && f=seq_lemmas_nounset.ys
    yosys -q -l y_$v.log -p "read_verilog -formal -sv $defs $top.sv; read_verilog -formal -sv gold.v; read_verilog -formal -sv $fv; hierarchy -top $top; proc; flatten; script $f; opt_clean; prep -top $top; check; select -list w:lw_* %ci1:+[*] w:lw_* %d; tee -o drivers_$v.txt select -list w:lw_* %ci1 c:* %i; write_rtlil d_$v.il" > /dev/null
  done
  echo "$n: taps=$(grep -c '^connect' seq_lemmas.ys)  undriven-warnings(set)=$(grep -c 'no driver\|undriven' y_set.log) (nounset)=$(grep -c 'no driver\|undriven' y_nounset.log)  tap-driver-cells(set)=$(grep -c . drivers_set.txt) (nounset)=$(grep -c . drivers_nounset.txt)"
  if diff -q <(grep -v autoidx d_set.il | sort) <(grep -v autoidx d_nounset.il | sort) >/dev/null; then echo "$n: designs IDENTICAL up to statement order (-set == -nounset -set)"; else echo "$n: designs DIFFER"; diff <(grep -v autoidx d_set.il | sort) <(grep -v autoidx d_nounset.il | sort) | head -20; fi
}
DV=$M/divider/verif; MV=$M/mac_unit/verif
one div_c06_00 "$DV" "$M/divider/snapshot/divider.v" "$M/divider/opt/best/divider.v" "$M/divider/opt/best/divider_lemmas.sv" 00 divider_miter divider divider_fv.v ""
one div_c06_11 "$DV" "$M/divider/snapshot/divider.v" "$M/divider/opt/best/divider.v" "$M/divider/opt/best/divider_lemmas.sv" 11 divider_miter divider divider_fv.v "-DP11"
one div_golden_self_00 "$DV" "$M/divider/snapshot/divider.v" "$M/divider/snapshot/divider.v" "$DV/formal/golden_self_lemmas.sv" 00 divider_miter divider divider_fv.v ""
one mac_golden_self_8 "$MV" "$M/mac_unit/snapshot/mac_unit.v" "$M/mac_unit/snapshot/mac_unit.v" "$MV/formal/golden_self_lemmas.sv" 8 mac_miter mac_unit mac_unit_fv.v "-DP_OUTPUTS=8 -DP_SELW=3"
one mac_golden_self_2 "$MV" "$M/mac_unit/snapshot/mac_unit.v" "$M/mac_unit/snapshot/mac_unit.v" "$MV/formal/golden_self_lemmas.sv" 2 mac_miter mac_unit mac_unit_fv.v "-DP_OUTPUTS=2 -DP_SELW=1"
one mac_c09_8 "$MV" "$M/mac_unit/snapshot/mac_unit.v" "$M/mac_unit/opt/best/mac_unit.v" "$MV/formal/golden_self_lemmas.sv" 8 mac_miter mac_unit mac_unit_fv.v "-DP_OUTPUTS=8 -DP_SELW=3"
