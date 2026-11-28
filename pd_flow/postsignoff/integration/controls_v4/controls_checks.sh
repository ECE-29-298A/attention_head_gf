#!/bin/bash
# Controls for clk_cone_check.py and run_complete_check.py: the shipped run must pass, each mutation must fail.
# Version 4 (after the verifier's stage-6 review): the clock checker now reads the netlist token by token. Cases
# C19 to C24 are the verifier's K1 to K6, which the line-based version passed wrongly; C25 to C36 are further
# constructs outside the accepted subset, and three rewritings that must still pass (C37 to C39).
# usage: controls_checks.sh <run dir (.../runs/wokwi) of the shipped layout> <scratch dir>
# Prints one line per case: <case> expected=<PASS|FAIL|ERROR> got=<...> rc=<n> <OK|WRONG>, then ALL-AS-INTENDED or
# the number of wrong cases. PASS is exit status 0, FAIL exactly 1, ERROR (unreadable input, usage) exactly 2. A
# mutation that cannot be made counts as a wrong case. The mutated files go to the scratch dir only.
set -uo pipefail
RUN="${1:?run dir}"; W="${2:?scratch dir}"; HERE="$(cd "$(dirname "$0")/.." && pwd)"
TOP=tt_um_attention_head_gf; NL="$RUN/final/nl/$TOP.nl.v"; mkdir -p "$W"; wrong=0
P=gf180mcu_fd_sc_mcu7t5v0__
case_() { # <name> <expected PASS|FAIL> <command...>
  local name="$1" exp="$2"; shift 2
  "$@" > "$W/$name.out" 2>&1; local rc=$?
  local got="rc$rc"; case $rc in 0) got=PASS;; 1) got=FAIL;; 2) got=ERROR;; esac
  local v=OK; [ "$got" = "$exp" ] || { v=WRONG; wrong=$((wrong+1)); }
  echo "$name expected=$exp got=$got rc=$rc $v :: $(grep -c -E '^(VIOLATION|FAIL) ' "$W/$name.out") reported; first: $(grep -E '^(VIOLATION|FAIL) ' "$W/$name.out" | head -1 | cut -c1-150)"
}
mut() { # <name> <python expression transforming the text s>; writes $W/<name>.v
  python3 -I - "$NL" "$W/$1.v" "$2" <<'PY'
import re, sys
s = open(sys.argv[1]).read(); P = 'gf180mcu_fd_sc_mcu7t5v0__'
t = eval(sys.argv[3])
assert t != s, 'the mutation changed nothing'
open(sys.argv[2], 'w').write(t)
PY
  [ $? -eq 0 ] || { echo "$1 THE MUTATION COULD NOT BE MADE: WRONG"; wrong=$((wrong+1)); }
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
mut C10_assign_on_clock_path 're.sub(r"(clkbuf_4 clkbuf_leaf_7_clk \(\.I\([^)]*\),\s*\.Z\()clknet_leaf_7_clk\)", r"\1x_tmp)", s, 1).replace("endmodule", " wire x_tmp;\n assign clknet_leaf_7_clk = x_tmp;\nendmodule")'
case_ C10_assign_on_clock_path FAIL "${CK[@]}" "$W/C10_assign_on_clock_path.v" --expect-flops 314
mut C11_foreign_statement 's.replace("endmodule", " evil_cell u1 (.A(clk));\nendmodule")'
case_ C11_foreign_statement FAIL "${CK[@]}" "$W/C11_foreign_statement.v" --expect-flops 314
mut C12_latch_added 's.replace("endmodule", " wire evil_q;\n " + P + "latq_1 evil (.D(_0039_),\n    .E(_0040_),\n    .Q(evil_q));\nendmodule")'
case_ C12_latch_added FAIL "${CK[@]}" "$W/C12_latch_added.v"
mut C13_dummy_load_drives_a_net 's.replace("inv_4 clkload0 (.I(clknet_1_1__leaf_clk));", "inv_4 clkload0 (.I(clknet_1_1__leaf_clk),\n    .ZN(evil_n));").replace("endmodule", " wire evil_n;\nendmodule")'
case_ C13_dummy_load_drives_a_net FAIL "${CK[@]}" "$W/C13_dummy_load_drives_a_net.v" --expect-flops 314
mut C14_clock_gate_on_path 're.sub(P + r"clkbuf_4 (clkbuf_leaf_7_clk) \((\.I\([^)]*\)),\s*\.Z\(", P + r"and2_1 \1 (.A1(clknet_1_0__leaf_clk),\n    .A2(_0039_),\n    .Z(", s, 1)'
case_ C14_clock_gate_on_path FAIL "${CK[@]}" "$W/C14_clock_gate_on_path.v" --expect-flops 314
mut C15_unknown_pin 're.sub(r"(nand2_1 \S+ \()\.A1\(", r"\1.X9(", s, 1)'
case_ C15_unknown_pin FAIL "${CK[@]}" "$W/C15_unknown_pin.v" --expect-flops 314
mut C16_flop_clocked_from_port_directly 're.sub(r"(dffq_1 _1942_ \(\.D\(\S+\),\s*\.CLK\()[^)]*\)", r"\1clk)", s, 1)'
case_ C16_flop_clocked_from_port_directly PASS "${CK[@]}" "$W/C16_flop_clocked_from_port_directly.v" --expect-flops 314
mut C17_clock_net_to_output_port 's.replace("endmodule", " wire uo_out_spare;\n assign uo_out_spare = clknet_leaf_7_clk;\nendmodule")'
case_ C17_clock_net_to_output_port FAIL "${CK[@]}" "$W/C17_clock_net_to_output_port.v" --expect-flops 314
case_ C18_missing_file ERROR "${CK[@]}" "$W/does_not_exist.v"
# ---- the verifier's K1 to K6 (waived_verify/stage6/tools/b_clk_cone_misreads.sh), same edits
BUF='" " + P + "clkbuf_4 clkbuf_leaf_7_clk (.I(clknet_1_0__leaf_clk),\n    .Z(clknet_leaf_7_clk));"'
mut C19_K1_buffer_inside_block_comment 's.replace('"$BUF"', "/*\n" + '"$BUF"' + "\n    */")'
case_ C19_K1_buffer_inside_block_comment FAIL "${CK[@]}" "$W/C19_K1_buffer_inside_block_comment.v" --expect-flops 314
mut C20_K2_net_declaration_assignment 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1evil_w)", s, 1).replace("endmodule", " wire evil_w = clknet_leaf_7_clk;\nendmodule")'
case_ C20_K2_net_declaration_assignment FAIL "${CK[@]}" "$W/C20_K2_net_declaration_assignment.v" --expect-flops 314
mut C21_K3_second_driver_indented_4 's.replace("endmodule", "    " + P + "buf_3 evil (.I(_0039_),\n    .Z(clknet_leaf_7_clk));\nendmodule")'
case_ C21_K3_second_driver_indented_4 FAIL "${CK[@]}" "$W/C21_K3_second_driver_indented_4.v" --expect-flops 314
mut C22_K4_assign_expression 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1evil_x)", s, 1).replace("endmodule", " wire evil_x;\n assign evil_x = ~clknet_leaf_7_clk;\nendmodule")'
case_ C22_K4_assign_expression FAIL "${CK[@]}" "$W/C22_K4_assign_expression.v" --expect-flops 314
mut C23_K5_second_driver_escaped_spelling 's.replace("endmodule", " " + P + "buf_3 evil (.I(_0039_),\n    .Z(\\clknet_leaf_7_clk ));\nendmodule")'
case_ C23_K5_second_driver_escaped_spelling FAIL "${CK[@]}" "$W/C23_K5_second_driver_escaped_spelling.v" --expect-flops 314
mut C24_K6_concatenation_assign 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1evil_y)", s, 1).replace("endmodule", " wire evil_y;\n wire evil_z;\n assign {evil_y, evil_z} = {clknet_leaf_7_clk, 1\x27b0};\nendmodule")'
case_ C24_K6_concatenation_assign FAIL "${CK[@]}" "$W/C24_K6_concatenation_assign.v" --expect-flops 314
# ---- further constructs outside the accepted subset
mut C25_expression_in_a_pin 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1~clknet_leaf_7_clk)", s, 1)'
case_ C25_expression_in_a_pin FAIL "${CK[@]}" "$W/C25_expression_in_a_pin.v" --expect-flops 314
mut C26_buffer_inside_line_comments 's.replace('"$BUF"', " // " + P + "clkbuf_4 clkbuf_leaf_7_clk (.I(clknet_1_0__leaf_clk),\n //    .Z(clknet_leaf_7_clk));")'
case_ C26_buffer_inside_line_comments FAIL "${CK[@]}" "$W/C26_buffer_inside_line_comments.v" --expect-flops 314
mut C27_second_module 's + "module " + P + "clkbuf_4 (I, Z);\n input I;\n output Z;\nendmodule\n"'
case_ C27_second_module FAIL "${CK[@]}" "$W/C27_second_module.v" --expect-flops 314
mut C28_vector_used_whole 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1ui_in)", s, 1)'
case_ C28_vector_used_whole FAIL "${CK[@]}" "$W/C28_vector_used_whole.v" --expect-flops 314
mut C29_undeclared_net 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1not_declared)", s, 1)'
case_ C29_undeclared_net FAIL "${CK[@]}" "$W/C29_undeclared_net.v" --expect-flops 314
mut C30_positional_connection 's.replace("endmodule", " wire evil_p;\n " + P + "buf_1 evil (clknet_leaf_7_clk, evil_p);\nendmodule")'
case_ C30_positional_connection FAIL "${CK[@]}" "$W/C30_positional_connection.v" --expect-flops 314
mut C31_attribute 's.replace('"$BUF"', " (* keep *)" + '"$BUF"')'
case_ C31_attribute FAIL "${CK[@]}" "$W/C31_attribute.v" --expect-flops 314
mut C32_constant_on_a_flop_clock 're.sub(r"(dffq_1 _1942_ \(\.D\(\S+\),\s*\.CLK\()[^)]*\)", lambda m: m.group(1) + "1\x27b0)", s, 1)'
case_ C32_constant_on_a_flop_clock FAIL "${CK[@]}" "$W/C32_constant_on_a_flop_clock.v" --expect-flops 314
mut C33_unterminated_comment 's.replace('"$BUF"', "/*" + '"$BUF"')'
case_ C33_unterminated_comment FAIL "${CK[@]}" "$W/C33_unterminated_comment.v" --expect-flops 314
mut C34_gate_primitive_on_the_clock 's.replace("endmodule", " wire evil_g;\n not (evil_g, clknet_leaf_7_clk);\nendmodule")'
case_ C34_gate_primitive_on_the_clock FAIL "${CK[@]}" "$W/C34_gate_primitive_on_the_clock.v" --expect-flops 314
mut C35_part_select 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1ui_in[1:0])", s, 1)'
case_ C35_part_select FAIL "${CK[@]}" "$W/C35_part_select.v" --expect-flops 314
mut C36_clock_declared_as_a_vector 's.replace(" input clk;", " input [0:0] clk;")'
case_ C36_clock_declared_as_a_vector FAIL "${CK[@]}" "$W/C36_clock_declared_as_a_vector.v" --expect-flops 314
# ---- rewritings that change nothing in Verilog must still pass
mut C37_harmless_comments '"/* a header */\n" + s.replace(" input clk;", " input clk; // the clock", 1)'
case_ C37_harmless_comments PASS "${CK[@]}" "$W/C37_harmless_comments.v" --expect-flops 314
mut C38_other_white_space 're.sub(r"\n +", "\n\t", s).replace(",\n\t.", ", .")'
case_ C38_other_white_space PASS "${CK[@]}" "$W/C38_other_white_space.v" --expect-flops 314
mut C39_escaped_spelling_of_a_clock_net 're.sub(r"(dffq_1 _1942_ \(\.D\(\S+\),\s*\.CLK\()clknet_leaf_7_clk\)", r"\1\\clknet_leaf_7_clk )", s, 1)'
case_ C39_escaped_spelling_of_a_clock_net PASS "${CK[@]}" "$W/C39_escaped_spelling_of_a_clock_net.v" --expect-flops 314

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
