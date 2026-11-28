#!/bin/bash
# Verifier stage 6, B: netlists that clk_cone_check.py (8429e61c) may misread. Each case is the shipped netlist with one
# edit whose Verilog meaning (IEEE 1364-2005) breaks the property the tool states; the right verdict is FAIL for each.
# usage: b_clk_cone_misreads.sh <shipped final/nl netlist> <new scratch dir ~/ttharden/wvv_*> <repo>
set -u
NL="$1"; W="$2"; REPO="$3"; mkdir "$W" || exit 2
git -C "$REPO" show 8429e61c:pd_flow/postsignoff/integration/clk_cone_check.py > "$W/clk_cone_check.py"
echo "tool: clk_cone_check.py at 8429e61c, sha256 $(shasum -a 256 "$W/clk_cone_check.py" | cut -c1-16)..."
mut() { python3 -I - "$NL" "$W/$1.v" "$2" <<'PY'
import re, sys
s = open(sys.argv[1]).read(); P = 'gf180mcu_fd_sc_mcu7t5v0__'
t = eval(sys.argv[3]); assert t != s, 'the mutation changed nothing'
open(sys.argv[2], 'w').write(t)
PY
}
run() { python3 -I "$W/clk_cone_check.py" "$W/$1.v" --expect-flops 314 > "$W/$1.out" 2>&1; rc=$?
  v=$([ $rc -eq 0 ] && echo PASS || echo FAIL); m=$([ $v = FAIL ] && echo "caught" || echo "MISREAD (false PASS)")
  printf '%-30s tool=%s rc=%s  right=FAIL  %s :: %s\n' "$1" $v $rc "$m" "$(grep -m1 '^VIOLATION' "$W/$1.out" | cut -c1-110)"; }
cp "$NL" "$W/K0_shipped.v"; python3 -I "$W/clk_cone_check.py" "$W/K0_shipped.v" --expect-flops 314 > "$W/K0_shipped.out" 2>&1; echo "K0_shipped                     tool=$(tail -1 "$W/K0_shipped.out") (right=PASS)"
# K1: the leaf-7 clock buffer commented out (its 15 flops' clock is then undriven); the comment closes on a 4-space line
mut K1_buffer_commented_out 's.replace(" " + P + "clkbuf_4 clkbuf_leaf_7_clk (.I(clknet_1_0__leaf_clk),\n    .Z(clknet_leaf_7_clk));", "/*\n " + P + "clkbuf_4 clkbuf_leaf_7_clk (.I(clknet_1_0__leaf_clk),\n    .Z(clknet_leaf_7_clk)); */")'
run K1_buffer_commented_out
# K2: net declaration assignment (a continuous assign, 1364 6.1.2) takes the clock into a data pin
mut K2_wire_decl_assign 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1evil_w)", s, 1).replace("endmodule", " wire evil_w = clknet_leaf_7_clk;\nendmodule")'
run K2_wire_decl_assign
# K3: a second driver of a clock net, indented by four spaces (white space has no meaning in Verilog)
mut K3_indented_second_driver 's.replace("endmodule", "    " + P + "buf_3 evil (.I(_0039_),\n    .Z(clknet_leaf_7_clk));\nendmodule")'
run K3_indented_second_driver
# K4: the inverted clock into a data pin through an assign expression
mut K4_assign_expression 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1evil_x)", s, 1).replace("endmodule", " wire evil_x;\n assign evil_x = ~clknet_leaf_7_clk;\nendmodule")'
run K4_assign_expression
# K5: a second driver on the escaped spelling of the same net (1364 3.7.1: \name and name are one identifier)
mut K5_escaped_alias_driver 's.replace("endmodule", " " + P + "buf_3 evil (.I(_0039_),\n    .Z(\\clknet_leaf_7_clk ));\nendmodule")'
run K5_escaped_alias_driver
# K6: the clock into a data pin through a concatenation assign
mut K6_concat_assign 're.sub(r"(nand2_1 \S+ \(\.A1\()[^)]*\)", r"\1evil_y)", s, 1).replace("endmodule", " wire evil_y;\n wire evil_z;\n assign {evil_y, evil_z} = {clknet_leaf_7_clk, 1\x27b0};\nendmodule")'
run K6_concat_assign
# K7 (control): the same second driver with the normal one-space indentation must be caught
mut K7_control_second_driver 's.replace("endmodule", " " + P + "buf_3 evil (.I(_0039_),\n    .Z(clknet_leaf_7_clk));\nendmodule")'
run K7_control_second_driver
