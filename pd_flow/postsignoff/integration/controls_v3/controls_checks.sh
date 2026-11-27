#!/bin/bash
# Controls for clk_cone_check.py and run_complete_check.py: the shipped run must pass, each mutation must fail.
# usage: controls_checks.sh <run dir (.../runs/wokwi) of the shipped layout> <scratch dir>
# Prints one line per case: <case> expected=<PASS|FAIL> got=<PASS|FAIL> rc=<n> <OK|WRONG>, then ALL-AS-INTENDED or
# the number of wrong cases. The mutated files go to the scratch dir only.
set -uo pipefail
RUN="${1:?run dir}"; W="${2:?scratch dir}"; HERE="$(cd "$(dirname "$0")/.." && pwd)"
TOP=tt_um_attention_head_gf; NL="$RUN/final/nl/$TOP.nl.v"; mkdir -p "$W"; wrong=0
P=gf180mcu_fd_sc_mcu7t5v0__
case_() { # <name> <expected PASS|FAIL> <command...>
  local name="$1" exp="$2"; shift 2
  "$@" > "$W/$name.out" 2>&1; local rc=$?
  local got=FAIL; [ $rc -eq 0 ] && got=PASS
  local v=OK; [ "$got" = "$exp" ] || { v=WRONG; wrong=$((wrong+1)); }
  echo "$name expected=$exp got=$got rc=$rc $v :: $(grep -E '^(VIOLATION|FAIL) ' "$W/$name.out" | head -1 | cut -c1-150)"
}
mut() { # <name> <python expression transforming the text s>; writes $W/<name>.v
  python3 -I - "$NL" "$W/$1.v" "$2" <<'PY'
import re, sys
s = open(sys.argv[1]).read(); P = 'gf180mcu_fd_sc_mcu7t5v0__'
t = eval(sys.argv[3])
assert t != s, 'the mutation changed nothing'
open(sys.argv[2], 'w').write(t)
PY
}
CK=(python3 -I "$HERE/clk_cone_check.py")
echo "== clk_cone_check.py"
case_ C00_shipped PASS "${CK[@]}" "$NL" --expect-flops 314
case_ C01_shipped_no_count PASS "${CK[@]}" "$NL"
case_ C02_wrong_flop_count FAIL "${CK[@]}" "$NL" --expect-flops 313
mut C03_clk_on_data_net 're.sub(r"(dffq_1 _1942_ \(\.D\((\S+)\),\s*\.CLK\()[^)]*\)", lambda m: m.group(1) + m.group(2) + ")", s, 1)'
case_ C03_clk_on_data_net FAIL "${CK[@]}" "$W/C03_clk_on_data_net.v" --expect-flops 314
mut C04_inverter_on_clock_path 're.sub(P + r"clkbuf_4 (clkbuf_leaf_7_clk) \((\.I\([^)]*\)),\s*\.Z\(", P + r"clkinv_4 \1 (\2,\n    .ZN(", s, 1)'
case_ C04_inverter_on_clock_path FAIL "${CK[@]}" "$W/C04_inverter_on_clock_path.v" --expect-flops 314
mut C05_second_driver_on_clock_net 's.replace("endmodule", " " + P + "buf_3 evil (.I(_0039_),\n    .Z(clknet_leaf_7_clk));\nendmodule")'
case_ C05_second_driver_on_clock_net FAIL "${CK[@]}" "$W/C05_second_driver_on_clock_net.v" --expect-flops 314
mut C06_clock_used_as_data 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1clknet_leaf_7_clk)", s, 1)'
case_ C06_clock_used_as_data FAIL "${CK[@]}" "$W/C06_clock_used_as_data.v" --expect-flops 314
mut C07_falling_edge_flop 're.sub(r"dffq_1 (_1942_ \(\.D\(\S+\),\s*)\.CLK\(", r"dffnq_1 \1.CLKN(", s, 1)'
case_ C07_falling_edge_flop FAIL "${CK[@]}" "$W/C07_falling_edge_flop.v"
mut C08_flop_with_async_reset 're.sub(r"dffq_1 (_1942_ \(\.D\(\S+\),)", r"dffrnq_1 \1\n    .RN(rst_n),", s, 1)'
case_ C08_flop_with_async_reset FAIL "${CK[@]}" "$W/C08_flop_with_async_reset.v"
mut C09_no_flops 're.sub(r"^ " + P + r"dffq_\d \S+ \(.*?\);\n", "", s, flags=re.S | re.M)'
case_ C09_no_flops FAIL "${CK[@]}" "$W/C09_no_flops.v"
mut C10_assign_on_clock_path 're.sub(r"(clkbuf_4 clkbuf_leaf_7_clk \(\.I\([^)]*\),\s*\.Z\()clknet_leaf_7_clk\)", r"\1x_tmp)", s, 1).replace("endmodule", " assign clknet_leaf_7_clk = x_tmp;\nendmodule")'
case_ C10_assign_on_clock_path FAIL "${CK[@]}" "$W/C10_assign_on_clock_path.v" --expect-flops 314
mut C11_foreign_statement 's.replace("endmodule", " evil_cell u1 (.A(clk));\nendmodule")'
case_ C11_foreign_statement FAIL "${CK[@]}" "$W/C11_foreign_statement.v" --expect-flops 314
mut C12_latch_added 's.replace("endmodule", " " + P + "latq_1 evil (.D(_0039_),\n    .E(_0040_),\n    .Q(evil_q));\nendmodule")'
case_ C12_latch_added FAIL "${CK[@]}" "$W/C12_latch_added.v"
mut C13_dummy_load_drives_a_net 's.replace("inv_4 clkload0 (.I(clknet_1_1__leaf_clk));", "inv_4 clkload0 (.I(clknet_1_1__leaf_clk),\n    .ZN(evil_n));")'
case_ C13_dummy_load_drives_a_net FAIL "${CK[@]}" "$W/C13_dummy_load_drives_a_net.v" --expect-flops 314
mut C14_clock_gate_on_path 're.sub(P + r"clkbuf_4 (clkbuf_leaf_7_clk) \((\.I\([^)]*\)),\s*\.Z\(", P + r"and2_1 \1 (.A1(clknet_1_0__leaf_clk),\n    .A2(_0039_),\n    .Z(", s, 1)'
case_ C14_clock_gate_on_path FAIL "${CK[@]}" "$W/C14_clock_gate_on_path.v" --expect-flops 314
mut C15_unknown_pin 're.sub(r"(nand2_1 \S+ \()\.A1\(", r"\1.X9(", s, 1)'
case_ C15_unknown_pin FAIL "${CK[@]}" "$W/C15_unknown_pin.v" --expect-flops 314
mut C16_flop_clocked_from_port_directly 're.sub(r"(dffq_1 _1942_ \(\.D\(\S+\),\s*\.CLK\()[^)]*\)", r"\1clk)", s, 1)'
case_ C16_flop_clocked_from_port_directly PASS "${CK[@]}" "$W/C16_flop_clocked_from_port_directly.v" --expect-flops 314
mut C17_clock_net_to_output_port 's.replace("endmodule", " assign uo_out_spare = clknet_leaf_7_clk;\nendmodule")'
case_ C17_clock_net_to_output_port FAIL "${CK[@]}" "$W/C17_clock_net_to_output_port.v" --expect-flops 314
case_ C18_missing_file FAIL "${CK[@]}" "$W/does_not_exist.v"

echo "== run_complete_check.py"
RC=(python3 -I "$HERE/run_complete_check.py")
mk() { rm -rf "$W/$1"; mkdir -p "$W/$1/final"; cp "$RUN/flow.log" "$RUN/error.log" "$W/$1/"; cp "$RUN/final/metrics.json" "$W/$1/final/"; }
setm() { python3 -I - "$W/$1/final/metrics.json" "$2" <<'PY'
import json, sys
p = sys.argv[1]; m = json.load(open(p)); exec(sys.argv[2]); json.dump(m, open(p, 'w'))
PY
}
case_ R00_shipped PASS "${RC[@]}" "$RUN"
mk R01_copy; case_ R01_copy PASS "${RC[@]}" "$W/R01_copy"
mk R02_no_flow_complete; grep -v '^Flow complete\.' "$RUN/flow.log" > "$W/R02_no_flow_complete/flow.log"; case_ R02_no_flow_complete FAIL "${RC[@]}" "$W/R02_no_flow_complete"
mk R03_error_log_not_empty; echo "[ERROR] x" > "$W/R03_error_log_not_empty/error.log"; case_ R03_error_log_not_empty FAIL "${RC[@]}" "$W/R03_error_log_not_empty"
mk R04_no_error_log; rm "$W/R04_no_error_log/error.log"; case_ R04_no_error_log FAIL "${RC[@]}" "$W/R04_no_error_log"
mk R05_flow_errors; setm R05_flow_errors "m['flow__errors__count'] = 1"; case_ R05_flow_errors FAIL "${RC[@]}" "$W/R05_flow_errors"
mk R06_power_grid_net; setm R06_power_grid_net "m['design__power_grid_violation__count__net:VPWR'] = 3"; case_ R06_power_grid_net FAIL "${RC[@]}" "$W/R06_power_grid_net"
mk R07_metric_missing; setm R07_metric_missing "del m['synthesis__check_error__count']"; case_ R07_metric_missing FAIL "${RC[@]}" "$W/R07_metric_missing"
mk R08_critical_disconnected; setm R08_critical_disconnected "m['design__critical_disconnected_pin__count'] = 1"; case_ R08_critical_disconnected FAIL "${RC[@]}" "$W/R08_critical_disconnected"
mk R09_unmapped; setm R09_unmapped "m['design__instance_unmapped__count'] = 2"; case_ R09_unmapped FAIL "${RC[@]}" "$W/R09_unmapped"
mk R10_metric_not_a_number; setm R10_metric_not_a_number "m['design__lint_error__count'] = 'none'"; case_ R10_metric_not_a_number FAIL "${RC[@]}" "$W/R10_metric_not_a_number"
mk R11_no_metrics; rm "$W/R11_no_metrics/final/metrics.json"; case_ R11_no_metrics FAIL "${RC[@]}" "$W/R11_no_metrics"
[ $wrong -eq 0 ] && echo "ALL-AS-INTENDED" || echo "WRONG CASES: $wrong"
exit $wrong
