#!/usr/bin/env python3
"""make_cands.py: candidates as exact, asserted substitutions on the golden snapshot.
Each candidate is a directory candidates/<name>/ holding attention_controller.sv and/or project.v."""
import os, sys
H = os.path.dirname(os.path.abspath(__file__))
GA = open(os.path.join(H, "..", "snapshot", "attention_controller.sv")).read()
GP = open(os.path.join(H, "..", "snapshot", "project.v")).read()
def sub(s, a, b, n=1):
    assert s.count(a) == n, (a, s.count(a)); return s.replace(a, b)
def subs(s, pairs):
    for p in pairs: s = sub(s, *p)
    return s
C = {}
ENC = lambda e: [("    logic [2:0] state;\n", f'    (* fsm_encoding = "{e}" *) logic [2:0] state;\n')]
# merge output_index into token[P-1:0]: token is dead from run_end to the next start (first/token==last
# are observed only in VALUE and at score_done in pass 1).
MERGE = [
    ("    logic [P-1:0] output_index;\n", ""),
    (".start(state == DIV_START && pos[P-1:0] == output_index)", ".start(state == DIV_START && pos[P-1:0] == token[P-1:0])"),
    ("if (token == last) begin output_index <= '0; state <= DIV_START; end", "if (token == last) begin token <= 4'd0; state <= DIV_START; end"),
    ("DIV_START: if (pos[P-1:0] == output_index) state <= DIV_WAIT;", "DIV_START: if (pos[P-1:0] == token[P-1:0]) state <= DIV_WAIT;"),
    ("""                    output_index <= output_index + 1'b1;
                    state <= &output_index ? IDLE : DIV_START;""",
     """                    token[P-1:0] <= token[P-1:0] + 1'b1;
                    state <= &token[P-1:0] ? IDLE : DIV_START;"""),
]
C["a01_enc_none"] = (subs(GA, ENC("none")), None)
C["a02_enc_binary"] = (subs(GA, ENC("binary")), None)
C["a03_merge_oi_token"] = (subs(GA, MERGE), None)
C["a04_merge_enc_none"] = (subs(GA, MERGE + ENC("none")), None)

# shared incrementer: OUTPUT steps the whole token (token[3:P] is never read in DIV_START..OUTPUT; IDLE
# start reloads it).
INC = [("                    token[P-1:0] <= token[P-1:0] + 1'b1;\n", "                    token <= token + 4'd1;\n")]
C["a05_merge_inc_none"] = (subs(GA, MERGE + INC + ENC("none")), None)
# hand-picked binary codes (fsm_encoding none): re-encoded state, needs the state-map observer.
def codes(c):
    old = "    localparam [2:0] IDLE = 3'd0, RESTART = 3'd1, CMD = 3'd2, SCORE = 3'd3,\n                     VALUE = 3'd4, DIV_START = 3'd5, DIV_WAIT = 3'd6, OUTPUT = 3'd7;\n"
    names = ["IDLE", "RESTART", "CMD", "SCORE", "VALUE", "DIV_START", "DIV_WAIT", "OUTPUT"]
    new = "    localparam [2:0] " + ", ".join(f"{n} = 3'd{v}" for n, v in zip(names, c)) + ";\n"
    return [(old, new)]
PERM = {"p1": [0, 1, 3, 2, 6, 7, 5, 4], "p2": [0, 4, 6, 7, 3, 1, 5, 2], "p3": [0, 2, 6, 7, 3, 1, 5, 4], "p4": [1, 0, 2, 3, 7, 6, 4, 5]}
for k, c in PERM.items():
    C[f"a06{k}_merge_inc_codes"] = (subs(GA, MERGE + INC + ENC("none") + codes(c)), None)
# q shifts whenever !pos[3] (any state): q is read only by the MAC in SCORE, where each row's 8 Q bits
# arrive in pos[3:0] = 0..7 before the K bits that use it.
QEN = [("                    if (!pos[3]) q <= {q[6:0], nibble[3]};\n", ""),
       ("            pos <= pos + 10'd1;\n", "            pos <= pos + 10'd1;\n            if (!pos[3]) q <= {q[6:0], nibble[3]};\n")]
C["a07_merge_inc_none_qen"] = (subs(GA, MERGE + INC + ENC("none") + QEN), None)

P3 = codes(PERM["p3"])
C["a08_merge_p3"] = (subs(GA, MERGE + ENC("none") + P3), None)
C["a09_merge_p3_qen"] = (subs(GA, MERGE + ENC("none") + P3 + QEN), None)
C["a10_merge_inc_p3_qen"] = (subs(GA, MERGE + INC + ENC("none") + P3 + QEN), None)

# a11 = a06p3 + a read-only alias wire named output_index in place of the removed register (keeps the test bench's
# white-box reference dut.output_index, read only while out_valid, valid; unused by the logic).
ALIAS = [("    logic [P-1:0] output_index;\n", "    /* verilator lint_off UNUSEDSIGNAL */ wire [P-1:0] output_index = token[P-1:0]; /* verilator lint_on UNUSEDSIGNAL */ // the output index lives in token[P-1:0] from DIV_START to OUTPUT\n")]
MERGE_A = ALIAS + MERGE[1:]
C["a11_p3_alias"] = (subs(GA, MERGE_A + INC + ENC("none") + codes(PERM["p3"])), None)
if __name__ == "__main__":
    for n, (a, p) in C.items():
        if sys.argv[1:] and n not in sys.argv[1:]: continue
        d = os.path.join(H, "candidates", n); os.makedirs(d, exist_ok=True)
        if a is not None: open(os.path.join(d, "attention_controller.sv"), "w").write(a)
        if p is not None: open(os.path.join(d, "project.v"), "w").write(p)
        print(d)
