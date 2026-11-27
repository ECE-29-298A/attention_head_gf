#!/usr/bin/env python3
"""make_variants.py <base_cand>...: cosmetic (behaviour- and flop-preserving) rewrites of a candidate's
attention_controller.sv for the ABC noise band / paired comparison. Variant dir: candidates/<base>~<tN>."""
import os, sys
H = os.path.dirname(os.path.abspath(__file__))
def sub(s, a, b):
    assert s.count(a) == 1, (a, s.count(a)); return s.replace(a, b)
T = {
 "t1": [("module attention_controller", "// noise variant: one comment line\nmodule attention_controller")],
 "t2": [("module attention_controller", "//\n//\n//\nmodule attention_controller")],
 "t3": [("wire v_end = &pos[P+2:0];", "wire v_end = pos[P+2:0] == {(P+3){1'b1}};")],
 "t4": [(".load(state == SCORE && pos[9:3] == 7'd0)", ".load(state == SCORE && ~|pos[9:3])")],
 "t5": [("&& pos[0] && (pos[1] ^ cmd)", "&& (pos[1] ^ cmd) && pos[0]")],
 "t6": [("nibble <= rise ? spi_io : {nibble[2:0], spi_io[0]};", "nibble <= {rise ? spi_io[3:1] : nibble[2:0], spi_io[0]};")],
 "t7": [("assign spi_mosi = pos[6:5] == 2'd0 && pos[4:2] != 3'd0 && pos[4:2] != 3'd3 && pos[4:2] != 3'd5;",
         "assign spi_mosi = ~|pos[6:5] && (pos[4:2] == 3'd1 || pos[4:2] == 3'd2 || pos[4:2] == 3'd4 || pos[4:2][2:1] == 2'b11);")],
 "t8": [(".bit_sel(state == VALUE ? ~pos[P+2:P] : ~pos[2:0])", ".bit_sel(~(state == VALUE ? pos[P+2:P] : pos[2:0]))")],
 "t9": [("    wire rise = (cmd || ((state == SCORE || state == VALUE) && !run_end)) && pos[0] && (pos[1] ^ cmd)\n",
         "    wire rise = (cmd ? !pos[1] : (state == SCORE || state == VALUE) && !run_end && pos[1]) && pos[0]\n")],
 "t10": [("assign spi_mosi = pos[6:5] == 2'd0 && pos[4:2] != 3'd0 && pos[4:2] != 3'd3 && pos[4:2] != 3'd5;",
          "assign spi_mosi = pos[6:2] == 5'd1 || pos[6:2] == 5'd2 || pos[6:2] == 5'd4 || pos[6:2] == 5'd6 || pos[6:2] == 5'd7;")],
 "t11": [("wire run_end = state == VALUE && v_end && token == last;", "wire run_end = v_end && state == VALUE && token == last;")],
 "t12": [("assign spi_mosi = pos[6:5] == 2'd0 && pos[4:2] != 3'd0 && pos[4:2] != 3'd3 && pos[4:2] != 3'd5;",
          "assign spi_mosi = ~|pos[6:5] && (pos[4:2] == 3'd1 || pos[4:2] == 3'd2 || pos[4:2] == 3'd4 || pos[4:2][2:1] == 2'b11);"),
         (".bit_sel(state == VALUE ? ~pos[P+2:P] : ~pos[2:0])", ".bit_sel(~(state == VALUE ? pos[P+2:P] : pos[2:0]))")],
 "t13": [("assign spi_mosi = pos[6:5] == 2'd0 && pos[4:2] != 3'd0 && pos[4:2] != 3'd3 && pos[4:2] != 3'd5;",
          "assign spi_mosi = pos[6:2] == 5'd1 || pos[6:2] == 5'd2 || pos[6:2] == 5'd4 || pos[6:2] == 5'd6 || pos[6:2] == 5'd7;"),
         (".bit_sel(state == VALUE ? ~pos[P+2:P] : ~pos[2:0])", ".bit_sel(~(state == VALUE ? pos[P+2:P] : pos[2:0]))")],
 "t14": [("    wire rise = (cmd || ((state == SCORE || state == VALUE) && !run_end)) && pos[0] && (pos[1] ^ cmd)\n",
         "    wire rise = (cmd ? !pos[1] : (state == SCORE || state == VALUE) && !run_end && pos[1]) && pos[0]\n"),
         (".bit_sel(state == VALUE ? ~pos[P+2:P] : ~pos[2:0])", ".bit_sel(~(state == VALUE ? pos[P+2:P] : pos[2:0]))")],
 "t15": [("assign spi_mosi_oe = cmd && !pos[7];", "assign spi_mosi_oe = !pos[7] && state == CMD;"),
         ("assign spi_mosi = pos[6:5] == 2'd0 && pos[4:2] != 3'd0 && pos[4:2] != 3'd3 && pos[4:2] != 3'd5;",
          "assign spi_mosi = pos[6:2] == 5'd1 || pos[6:2] == 5'd2 || pos[6:2] == 5'd4 || pos[6:2] == 5'd6 || pos[6:2] == 5'd7;")],
 "t16": [("    wire rise = (cmd || ((state == SCORE || state == VALUE) && !run_end)) && pos[0] && (pos[1] ^ cmd)\n",
         "    wire rise = (cmd ? !pos[1] : (state == SCORE || state == VALUE) && !run_end && pos[1]) && pos[0]\n"),
         ("assign spi_mosi = pos[6:5] == 2'd0 && pos[4:2] != 3'd0 && pos[4:2] != 3'd3 && pos[4:2] != 3'd5;",
          "assign spi_mosi = ~|pos[6:5] && (pos[4:2] == 3'd1 || pos[4:2] == 3'd2 || pos[4:2] == 3'd4 || pos[4:2][2:1] == 2'b11);")],
}
for b in sys.argv[1:]:
    s = open(os.path.join(H, "candidates", b, "attention_controller.sv")).read()
    sel = os.environ.get("TV", "").split()
    for t, pairs in T.items():
        if sel and t not in sel: continue
        v = s
        for a, r in pairs: v = sub(v, a, r)
        d = os.path.join(H, "candidates", f"{b}~{t}"); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "attention_controller.sv"), "w").write(v)
        print(d)
