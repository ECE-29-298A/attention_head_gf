#!/bin/bash
# Gate-level simulation of the powered netlist with SDF delays (Icarus + cocotb, the test of test/top), 6 benches
# in parallel (about 2 min):
#   ss_100 tt_100 ff_100   max_ss / nom_tt / min_ff SDF at the SDC's 100 ns clock: must PASS with no pulse
#                          under 5 ns on the decoded pins
#   ctl_ss_10/20/30        max_ss SDF at 10/20/30 ns: must FAIL. Zero-delay simulation passes at 10 ns (CI), so
#                          these failures show the annotated delays are in effect.
# Limits: Icarus ignores the TIMINGCHECK (setup/hold) entries, and about 600 conditional IOPATHs of mux and
# xor-type cells do not match the models' specify paths and keep the models' 1 ns default.
set -uo pipefail
source "$(dirname "$0")/../common.sh"
O="$OUT/sdf"; rm -rf "$O"; mkdir -p "$O"
MODELS=("$SCL/verilog/primitives.v" "$SCL/verilog/gf180mcu_fd_sc_mcu7t5v0.v")
BENCHES=("ss_100 max_ss_125C_3v00 100 pass" "tt_100 nom_tt_025C_3v30 100 pass" "ff_100 min_ff_n40C_3v60 100 pass"
         "ctl_ss_10 max_ss_125C_3v00 10 fail" "ctl_ss_20 max_ss_125C_3v00 20 fail" "ctl_ss_30 max_ss_125C_3v00 30 fail")
for b in "${BENCHES[@]}"; do set -- $b
  mkdir -p "$O/$1"; cp "$RUN/final/pnl/$TOP.pnl.v" "$O/$1/gate_level_netlist.v"
  python3 -I "$HERE/sdf/prep_bench.py" "$REPO" "$O/$1" "$RUN/final/sdf/$2/${TOP}__$2.sdf" "$3" "${MODELS[@]}" || exit 2
  ( cd "$O/$1" && make > run.log 2>&1 ) &
done
wait
fail=0
for b in "${BENCHES[@]}"; do set -- $b
  L="$O/$1/run.log"
  t="$(grep -E '\*\* TESTS=' "$L" | sed -E 's/.*(TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+).*/\1/')"
  pulse="$(grep -o 'PULSE SUMMARY.*' "$L" | head -1)"
  nerr="$(grep -c 'SDF ERROR' "$L")"
  first="$(grep -m1 -oE 'AssertionError: .{0,90}' "$L")"
  if [ "$4" = pass ]; then
    ok=0; echo "$t" | grep -q 'PASS=3 FAIL=0' || ok=1
    echo "$pulse" | grep -q 'glitches drdy=0 oe=0 io0=0' || ok=1
    echo "$pulse" | grep -qE 'edges drdy=[1-9]' || ok=1
  else
    ok=1; echo "$t" | grep -qE 'FAIL=[1-9]' && ok=0
  fi
  [ $ok = 0 ] && v=PASS || { v=FAIL; fail=1; }
  echo "$v  $1 ($2, ${3} ns clock, must $4): ${t:-no result}; ${pulse#PULSE SUMMARY }; unmatched SDF arcs $nerr${first:+; first failure: $first}"
done
[ $fail = 0 ] && echo "== SDF PASS" || echo "== SDF FAIL"
exit $fail
