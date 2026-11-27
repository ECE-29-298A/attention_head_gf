#!/usr/bin/env python3
"""make_bridge.py <cand_dir>: observer bridges for candidates that merge output_index into token.
B  = golden + observer output ports (bridge/B_gold.sv); C' = candidate + observer ports (bridge/C_<name>.sv).
Observers are pure extra output ports (read-only taps; the original logic is untouched):
  obs_tk : golden 0 in IDLE, {0, output_index} in DIV_START/DIV_WAIT/OUTPUT, token otherwise;
           candidate 0 in IDLE, {0, token[P-1:0]} in DIV_START/DIV_WAIT/OUTPUT, token otherwise.
  obs_lg : golden: score_done implies state is SCORE or VALUE (candidate side constant 1).
  obs_st : golden state mapped to the candidate's state codes (by state name) / candidate state. `state`
           itself is excluded from name matching, so re-encoded candidates are covered; for candidates with
           the golden codes the map is the identity.
They are matched by name with every other same-named net/flop and proven by Yosys equiv_induct together
(the induction hypothesis is the conjunction of all matched equalities), never assumed.
"""
import sys, os, re
H = os.path.dirname(os.path.abspath(__file__))
def sub(s, a, b):
    assert s.count(a) == 1, (a, s.count(a)); return s.replace(a, b)
PORTS = "    output wire       out_bit,\n    output wire [3:0] obs_tk,\n    output wire       obs_lg,\n    output wire [2:0] obs_st\n"
DIV = "(state == DIV_START || state == DIV_WAIT || state == OUTPUT)"
G = open(os.path.join(H, "..", "..", "snapshot", "attention_controller.sv")).read()
b = sub(G, "    output wire       out_bit\n", PORTS)
b = sub(b, "endmodule", f"""    // ---- observers (proof bridge only)
    assign obs_tk = state == IDLE ? 4'd0 : {DIV} ? 4'(output_index) : token;
    assign obs_lg = !score_done || state == SCORE || state == VALUE;
endmodule""")
NAMES = ["IDLE", "RESTART", "CMD", "SCORE", "VALUE", "DIV_START", "DIV_WAIT", "OUTPUT"]
def codes(t):
    m = re.search(r"localparam \[2:0\] (.*?);", t, re.S)
    return dict((k.strip(), int(v.strip()[3:])) for k, v in (x.split("=") for x in m.group(1).split(",")))
for c in sys.argv[1:]:
    n = os.path.basename(c.rstrip("/"))
    s = open(os.path.join(c, "attention_controller.sv")).read()
    cc = codes(s)
    mp = " : ".join(f"state == {k} ? 3'd{cc[k]}" for k in NAMES[:-1]) + f" : 3'd{cc['OUTPUT']}"
    open(os.path.join(H, "B_gold.sv"), "w").write(b.replace("endmodule", f"    assign obs_st = {mp};\nendmodule"))
    s = s.replace("endmodule", "    assign obs_st = state;\nendmodule")
    s = sub(s, "    output wire       out_bit\n", PORTS)
    s = sub(s, "endmodule", f"""    // ---- observers (proof bridge only)
    assign obs_tk = state == IDLE ? 4'd0 : {DIV} ? 4'(token[P-1:0]) : token;
    assign obs_lg = 1'b1;
endmodule""")
    open(os.path.join(H, f"C_{n}.sv"), "w").write(s)
