#!/usr/bin/env python3
"""Agent 2: gate-level mutants of attention_controller on Agent 1's GF180 golden netlist
gate_netlists/agent1_golden_8.v (verif/gate/synth_gf180.sh; 308 flop bits, 3-bit state). s_*: mapped with that script. g*: hand edits, each checked to match exactly once (or ALL).
s_*: mapped netlists of RTL mutants. Writes gate_mutants/<name>.v + MANIFEST.json."""
import json, os, subprocess, shutil, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
GM = os.path.join(HERE, "gate_mutants")
N0 = open(os.path.join(HERE, "gate_netlists", "agent1_golden_8.v")).read()  # Agent 1 netlist (308 flops)
C = "gf180mcu_fd_sc_mcu7t5v0__"
G = []
def g(name, cls, desc, *pairs): G.append((name, cls, desc, list(pairs)))
g("g01_oe_pos6", "functional-bug", "spi_mosi_oe nor3 _1783_ reads pos[6] instead of pos[7] (IO0 released after 16 bits)",
  ("    .A1(pos[7]),\n    .A2(state[2]),\n    .A3(_0540_),\n    .ZN(spi_mosi_oe)", "    .A1(pos[6]),\n    .A2(state[2]),\n    .A3(_0540_),\n    .ZN(spi_mosi_oe)"))
g("g02_mosi_sel1", "functional-bug", "spi_mosi aoi21 _1782_ reads pos[1] instead of pos[2] (command bits wrong)",
  ("    .A1(\\mac.sel [2]),\n    .A2(_0169_),\n    .B(_0170_),\n    .ZN(spi_mosi)", "    .A1(\\mac.sel [1]),\n    .A2(_0169_),\n    .B(_0170_),\n    .ZN(spi_mosi)"))
g("g03_flash_open_noreset", "functional-bug", "flash_open next-state aoi21 _1647_: reset term B tied 0 (reset does not release the flash)",
  ("    .A1(_0976_),\n    .A2(_0979_),\n    .B(_0485_),\n    .ZN(_0162_)", "    .A1(_0976_),\n    .A2(_0979_),\n    .B(1'b0),\n    .ZN(_0162_)"))
g("g04_buf_sck", "equivalent", "buf_1 inserted on the spi_sck flop output (models resizer buffering)",
  ("    .D(_0164_),\n    .Q(spi_sck)", "    .D(_0164_),\n    .Q(sck_pre)"),
  ("  input clk;\n", "  input clk;\n  wire sck_pre;\n"),
  ("endmodule", f"  {C}buf_1 rsz_buf (\n    .I(sck_pre),\n    .Z(spi_sck)\n  );\nendmodule"))
g("g05_clkbuf", "equivalent", "all flops clocked through one clkbuf_1 (models a post-CTS netlist)",
  ("    .CLK(clk),", "    .CLK(clk_buf),", "ALL"),
  ("  input clk;\n", "  input clk;\n  wire clk_buf;\n"),
  ("endmodule", f"  {C}clkbuf_1 cts_buf (\n    .I(clk),\n    .Z(clk_buf)\n  );\nendmodule"))
g("g06_out_valid_and", "functional-bug", "out_valid and3 _1952_ reads state[1] twice (also high in DIV_WAIT)",
  ("    .A1(state[0]),\n    .A2(state[1]),\n    .A3(state[2]),\n    .Z(out_valid)", "    .A1(state[1]),\n    .A2(state[1]),\n    .A3(state[2]),\n    .Z(out_valid)"))
g("g07_dffn_flash_open", "functional-bug", "flash_open flop _2199_ replaced by a negative-edge dffnq_1",
  (f"  {C}dffq_1 _2199_ (\n    .CLK(clk),", f"  {C}dffnq_1 _2199_ (\n    .CLKN(clk),"))
S = [("m18_a1_early_start", "functional-bug"), ("m11_div_start_nophase", "functional-bug"),
     ("m17_powerup_flag", "functional-bug"), ("e01_wait_not_busy", "equivalent")]
def main():
    os.makedirs(GM, exist_ok=True); man = {}
    for name, cls, desc, pairs in G:
        t = N0
        for p in pairs:
            if len(p) == 3:
                assert t.count(p[0]) >= 2, name; t = t.replace(p[0], p[1])
            else:
                assert t.count(p[0]) == 1, f"{name}: {t.count(p[0])} matches for {p[0][:50]!r}"; t = t.replace(p[0], p[1])
        assert t != N0
        open(os.path.join(GM, name + ".v"), "w").write(f"// gate mutant {name}: {desc}\n" + t)
        man[name] = {"class": cls, "description": desc}
    mm = json.load(open(os.path.join(HERE, "mutants", "MANIFEST.json")))
    for rtl, cls in S:
        d = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        for f in os.listdir(os.path.join(HERE, "..", "snapshot")):
            if f.endswith(".v"): shutil.copy(os.path.join(HERE, "..", "snapshot", f), d)
        shutil.copy(os.path.join(HERE, "mutants", rtl + ".sv"), os.path.join(d, "attention_controller.sv"))
        out = os.path.join(GM, f"s_{rtl}.v")
        subprocess.run([os.path.join(os.environ["CONTRACT_VERIF"], "gate", "synth_gf180.sh"), out, "8", d], check=True); shutil.rmtree(d)
        desc = f"mapped GF180 netlist of RTL mutant {rtl} ({mm[rtl]['description']})"
        body = open(out).read(); open(out, "w").write(f"// gate mutant s_{rtl}: {desc}\n" + body)
        man[f"s_{rtl}"] = {"class": cls, "description": desc}
    json.dump(man, open(os.path.join(GM, "MANIFEST.json"), "w"), indent=1)
    print(len(man), "gate mutants")
main()
