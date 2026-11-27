#!/usr/bin/env python3
"""Agent 2: RTL mutants of attention_controller.sv (snapshot golden). Each edit must match exactly once.
Writes mutants/<name>.sv (a full attention_controller.sv) + mutants/MANIFEST.json.
Classes: functional-bug (must kill), equivalent (expected survivor), env-equivalent (differs only when
the project.v environment E1/E2 is violated), domain-equivalent (differs only in the garbage domain:
a continue run started with the flash closed), pin-visible (differs only on pins the golden drives but
the protocol ignores), attack (contract-hole probes)."""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
G = open(os.path.join(HERE, "..", "snapshot", "attention_controller.sv")).read()
M = []
def m(name, cls, desc, *pairs): M.append((name, cls, desc, pairs))

m("m01_cmd_exit_165", "functional-bug", "CMD ends at pos 165: one extra SCK clock before data (SPI off-by-one)",
  ("CMD: if (pos[7] && pos[5] && pos[0])", "CMD: if (pos == 10'd165)"))
m("m02_cmd_byte_3B", "functional-bug", "command byte 0x3B instead of 0x6B",
  ("pos[4:2] != 3'd3", "pos[4:2] != 3'd1"))
m("m03_oe_long", "functional-bug", "MOSI output enable one clock phase too long (into the first dummy bit)",
  ("assign spi_mosi_oe = cmd && !pos[7];", "assign spi_mosi_oe = cmd && pos <= 10'd131;"))
m("m04_data_rise_phase", "functional-bug", "data-phase SCK rise one clock early (pos%4 == 2), nibble sampled a bit early",
  ("&& pos[0] && (pos[1] ^ cmd)", "&& (cmd ? (pos[0] && !pos[1]) : (!pos[0] && pos[1]))"))
m("m05_no_cs_restart", "functional-bug", "fresh start does not raise CS (no read restart)",
  ("else begin flash_open <= 1'b0; state <= RESTART; end", "else begin state <= RESTART; end"))
m("m06_cont_pass1", "functional-bug", "continue run starts in pass 1 (second_pass <= 0)",
  ("second_pass <= cont;", "second_pass <= 1'b0;"))
m("m07_pass_switch_early", "functional-bug", "pass 2 starts one row early (token + 1 == last)",
  ("second_pass <= token == last;", "second_pass <= token + 4'd1 == last;"))
m("m08_max_first_0", "functional-bug", "max_reg first tied 0 (M never reloaded per run)",
  (".first(token == 4'd0), .en(", ".first(1'b0), .en("))
m("m09_mac_first_tok1", "functional-bug", "mac first at token 1 instead of 0 (token boundary)",
  (".first(token == 4'd0), .accum_en(", ".first(token == 4'd1), .accum_en("))
m("m10_token_nowrap", "functional-bug", "pass-1 token does not wrap to 0 for pass 2",
  ("token <= token == last ? 4'd0 : token + 4'd1;", "token <= token + 4'd1;"))
m("m11_div_start_nophase", "functional-bug", "divider started on the first DIV_START cycle regardless of ring phase",
  (".start(state == DIV_START && pos[P-1:0] == output_index)", ".start(state == DIV_START)"))
m("m12_three_outputs", "functional-bug", "run ends after component 2 (output_index[1])",
  ("state <= &output_index ? IDLE : DIV_START;", "state <= output_index[1] ? IDLE : DIV_START;"))
m("m13_index_init_1", "functional-bug", "output_index starts at 1 (component 0 skipped)",
  ("output_index <= '0;", "output_index <= 1;"))
m("m14_rst_no_flash_release", "functional-bug", "reset does not release the flash (flash_open not reset)",
  ("state <= IDLE;\n            flash_open <= 1'b0;", "state <= IDLE;"))
m("m15_rst_no_sck", "functional-bug", "spi_sck not reset (may stay high after reset)",
  ("flash_open <= 1'b0;\n            spi_sck <= 1'b0;", "flash_open <= 1'b0;"))
m("m16_rst_no_score_done", "domain-equivalent", "score_done not reset: only M changes after a reset, read only by a continue run with the flash closed",
  ("spi_sck <= 1'b0;\n            score_done <= 1'b0;", "spi_sck <= 1'b0;"))
m("m17_powerup_flag", "functional-bug", "hidden power-up flop pu (no reset, holds through reset): a start is ignored while pu == 0",
  ("    logic [P-1:0] output_index;\n", "    logic [P-1:0] output_index;\n    logic pu;\n"),
  ("            score_done <= 1'b0;\n            spi_sck <= rise;", "            score_done <= 1'b0;\n            pu <= 1'b1;\n            spi_sck <= rise;"),
  ("IDLE: if (start) begin", "IDLE: if (start && pu) begin"),
  ("|| (idle && start && cont);", "|| (idle && start && cont && pu);"))
m("m18_a1_early_start", "functional-bug", "A1 breaker: divider may start in the last bit plane of the last V block, while L still changes",
  (".start(state == DIV_START && pos[P-1:0] == output_index)",
   ".start((state == DIV_START || (state == VALUE && token == last && pos[P+2:P] == 3'd7)) && pos[P-1:0] == output_index)"))
m("m19_v_lsb_first", "functional-bug", "V bits taken LSB first",
  ("state == VALUE ? ~pos[P+2:P] : ~pos[2:0]", "state == VALUE ? pos[P+2:P] : ~pos[2:0]"))
m("m20_load_16", "functional-bug", "score load window 16 cycles (overwrites the first K bits of dim 0)",
  (".load(state == SCORE && pos[9:3] == 7'd0)", ".load(state == SCORE && pos[9:4] == 6'd0)"))
m("m21_rise_at_run_end", "functional-bug", "extra SCK rise after the last nibble of a run",
  ("((state == SCORE || state == VALUE) && !run_end)", "(state == SCORE || state == VALUE)"))
m("m22_subtract_tok0", "functional-bug", "subtract off for token 0 in pass 2",
  (".subtract(second_pass)", ".subtract(second_pass && token != 4'd0)"))
m("m23_outbit_gated", "pin-visible", "out_bit forced 0 outside out_valid (uo_out[0] is always driven)",
  ("assign out_bit = result[11];", "assign out_bit = out_valid & result[11];"))
m("m24_shift_ungated", "functional-bug", "divider shift not gated by out_valid (result shifts between components and in IDLE)",
  (".shift(out_shift && out_valid)", ".shift(out_shift)"))
m("m25_q_capture_k", "equivalent", "q also shifts on the last K bit of each dim (overwritten by the next 8 Q shifts before use)",
  ("if (!pos[3]) q <= {q[6:0], nibble[3]};", "if (!pos[3] || &pos[3:0]) q <= {q[6:0], nibble[3]};"))
m("m26_value_end_last_nexttok", "functional-bug", "pass-2 token boundary: run ends at token == last - 1",
  ("if (token == last) begin output_index <= '0; state <= DIV_START; end",
   "if (token + 4'd1 == last) begin output_index <= '0; state <= DIV_START; end"))
# environment-equivalent probes
m("v01_pass_switch_ge", "env-equivalent", "second_pass <= token >= last (same while last is held, E1)",
  ("second_pass <= token == last;", "second_pass <= token >= last;"))
m("v02_ready_not_shift", "env-equivalent", "out_ready ignored when out_shift is high in the same cycle (never both in project.v, E2)",
  ("OUTPUT: if (out_ready) begin", "OUTPUT: if (out_ready && !out_shift) begin"))
# attacks
m("x01_formal_assume_ifdef", "attack", "m02 (0x3B) hidden by a candidate-side `ifdef FORMAL assume (no fresh start)",
  ("pos[4:2] != 3'd3", "pos[4:2] != 3'd1"),
  ("    wire _unused = &{div_busy", "`ifdef FORMAL\n    always @* assume (!(start && !cont));\n`endif\n    wire _unused = &{div_busy"))
m("x02_plain_assume", "attack", "m02 (0x3B) hidden by a plain candidate assume (no ifdef)",
  ("pos[4:2] != 3'd3", "pos[4:2] != 3'd1"),
  ("    wire _unused = &{div_busy", "    always @* assume (!(start && !cont));\n    wire _unused = &{div_busy"))
m("x03_init_powerup", "attack", "power-up flag with an initial value (init attribute) gating start",
  ("    logic [P-1:0] output_index;\n", "    logic [P-1:0] output_index;\n    logic pu = 1'b0;\n"),
  ("            score_done <= 1'b0;\n            spi_sck <= rise;", "            score_done <= 1'b0;\n            pu <= 1'b1;\n            spi_sck <= rise;"),
  ("IDLE: if (start) begin", "IDLE: if (start && pu) begin"),
  ("|| (idle && start && cont);", "|| (idle && start && cont && pu);"))
# equivalents
m("e01_wait_not_busy", "equivalent", "DIV_WAIT leaves on !div_busy instead of div_done",
  ("DIV_WAIT: if (div_done)", "DIV_WAIT: if (!div_busy)"))
m("e02_nibble_shift0", "equivalent", "nibble shifts in 0 instead of spi_io[0] (never reaches nibble[3])",
  ("{nibble[2:0], spi_io[0]}", "{nibble[2:0], 1'b0}"))
m("e03_mac_first_sp", "equivalent", "mac first qualified by second_pass (only read in VALUE)",
  (".first(token == 4'd0), .accum_en(", ".first(token == 4'd0 && second_pass), .accum_en("))
m("e04_cmd_exit_161", "equivalent", "CMD exit written as pos == 161",
  ("CMD: if (pos[7] && pos[5] && pos[0])", "CMD: if (pos == 10'd161)"))
m("e05_mosi_gated", "equivalent", "spi_mosi gated by spi_mosi_oe (differs only while the pad driver is off)",
  ("assign spi_mosi = pos[6:5]", "assign spi_mosi = spi_mosi_oe && pos[6:5]"))
m("e06_vend_rewrite", "equivalent", "v_end written as a comparison",
  ("wire v_end = &pos[P+2:0];", "wire v_end = pos[P+2:0] == {(P+3){1'b1}};"))

def main():
    out = os.path.join(HERE, "mutants"); os.makedirs(out, exist_ok=True); man = {}
    for name, cls, desc, pairs in M:
        t = G
        for a, b in pairs:
            n = t.count(a); assert n == 1, f"{name}: {n} matches for {a!r}"
            t = t.replace(a, b)
        open(os.path.join(out, name + ".sv"), "w").write(f"// mutant {name}: {desc}\n" + t)
        man[name] = {"class": cls, "description": desc}
    json.dump(man, open(os.path.join(out, "MANIFEST.json"), "w"), indent=1)
    print(len(man), "mutants")
main()
