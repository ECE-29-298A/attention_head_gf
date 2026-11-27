// Chip-level two-copy miter of the shipped top tt_um_attention_head_gf (src/ RTL) under the
// documented host protocol (docs/pin-protocol.md), for pd_flow/postsignoff/gl_test/REPORT.md.
//
// Copies a and b get the SAME pin inputs at every clock and start in free, independent power-up
// states (no initial value in either copy; checked in proto.sby). Only the harness below has
// initial values. Assumptions (nothing else is constrained; ena, rst_n after the reset, SCK, MOSI,
// CS# and the flash IO lines are free at every clock):
//   A1  power-up reset: rst_n = 0 and CS# = 1 at the first 3 clock edges ("Reset: rst_n low,
//       with CS# high: 3 clk").
//   A2  a start (a CS# rise the chip accepts while idle and out of reset) comes after the chip
//       has clocked at least 9 config bits since the reset window (the config frame: "the chip
//       keeps the last 9 bits clocked in"; the documented frame has 16). The harness counts the
//       config shifts of copy a (sck_rise && cs_low && idle) from cycle 3 on, when both copies'
//       synchronizers are proven equal.
//   H1  (task m only) cont = 1 at a start only if a run was started since the last core reset
//       ("a continue run before any fresh run reads garbage"; a reset aborts the run and
//       releases the flash, so it ends the open read a continue run needs). A start is taken
//       only when idle, so the earlier run has completed.
// Properties, from cycle 1 on (cycle k = the state after k clock edges):
//   p_ctl     every pin except MISO equal: uo_out[7:1] (DRDY, zeros), uio_oe, and uio_out
//             where uio_oe = 1 (flash CS0#, IO0 while driven, SCK, CS1#, CS2#);
//   p_miso    (task m) MISO equal;
//   p_miso_f  (task c) MISO equal wherever the result register of copy a is fresh (f_res).
// Helper lemmas l_* are ASSERTED and proven with the properties (k-induction); none is assumed.
// Freshness observers follow copy a's own control signals (read through connect, read-only),
// after pd_flow/modules/attention_controller/verif/formal/ctrl_miter.sv:
//   an      a core reset edge has been seen      f_cfg  config_chain bit fresh (both copies equal)
//   f_ctl   a start was accepted since an        f_nib, f_q, f_S, f_M, f_L, f_ring, f_req, f_res
//   f_run   a start was accepted since the last core reset (H1)
// A guard that is too weak only makes the proof fail, never pass wrongly.
// Negative controls (bmc, the lemmas left out with -DNO_LEMMAS so that a failure is a pin
// difference): -DNO_A2 drops A2 and must fail; -DSANITY_IO0 compares IO0 while released (it
// depends on the unreset pos counter) and must fail.
`default_nettype none
module chip_proto (
    input wire       clk,
    input wire       rst_n,
    input wire       ena,
    input wire [7:0] ui_in,
    input wire [7:0] uio_in
);
    wire [7:0] a_uo, a_uio_out, a_uio_oe, b_uo, b_uio_out, b_uio_oe;
    tt_um_attention_head_gf a (.ui_in(ui_in), .uo_out(a_uo), .uio_in(uio_in), .uio_out(a_uio_out),
        .uio_oe(a_uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n));
    tt_um_attention_head_gf b (.ui_in(ui_in), .uo_out(b_uo), .uio_in(uio_in), .uio_out(b_uio_out),
        .uio_oe(b_uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n));

    // taps (proto_taps.ys, read-only)
    wire [2:0] a_sck_sync, b_sck_sync, a_cs_sync, b_cs_sync;
    wire [8:0] a_cfg, b_cfg;
    wire [2:0] a_state, b_state;
    wire a_open, b_open, a_ssck, b_ssck, a_sdone, b_sdone, a_sp, b_sp;
    wire [9:0] a_pos, b_pos;
    wire [3:0] a_tok, b_tok, a_nib, b_nib;
    wire [7:0] a_q, b_q;
    wire [21:0] a_S, b_S, a_M, b_M;
    wire [11:0] a_L, b_L;
    wire [159:0] a_ring, b_ring;
    wire [4:0] a_dstep, b_dstep;
    wire a_ddone, b_ddone, a_dneg, b_dneg;
    wire [18:0] a_dq, b_dq;
    wire [11:0] a_drem, b_drem, a_dres, b_dres;
    wire a_rise, a_load, a_subtract, a_score_en, a_accum_mode, a_accum_en, a_first, a_load_o,
         a_men, a_mfirst, a_dstart;
    wire [2:0] a_bitsel, a_sel;

    wire crst_n = rst_n && ena;                               // the core's synchronous reset
    wire a_idle = a_state == 3'd0;
    wire a_cs_rise = a_cs_sync[1] && !a_cs_sync[2];
    wire a_shift = a_sck_sync[1] && !a_sck_sync[2] && !a_cs_sync[1] && a_idle;  // config shift
    wire a_accept = crst_n && a_idle && a_cs_rise;            // a start is taken
    wire a_didle = a_dstep[4] && a_dstep[3];
    wire a_round = a_dstep == 5'd23;

    // harness and observers (the only registers with an initial value)
    reg [2:0] cyc = 3'd0;
    reg an = 1'b0, f_ctl = 1'b0, f_run = 1'b0;
    reg f_S = 1'b0, f_M = 1'b0, f_L = 1'b0, f_reqr = 1'b0, f_res = 1'b0;
    reg [8:0] f_cfg = 9'd0;
    reg [3:0] f_nib = 4'd0;
    reg [7:0] f_q = 8'd0;
    reg [7:0] f_ring = 8'd0;
    wire f_req = f_reqr && f_L;
    wire term_f = !a_accum_en || (f_S && f_nib[3]);         // W (from S) and the serial V bit
    wire head_f = (a_load_o || f_ring[0]) && term_f;         // the head's new sum, accumulate mode
    always @(posedge clk) begin
        if (cyc != 3'd7) cyc <= cyc + 3'd1;
        if (!crst_n) an <= 1'b1;
        if (cyc < 3'd3) f_cfg <= 9'd0;
        else if (a_shift) f_cfg <= {f_cfg[7:0], 1'b1};
        if (an && a_accept) f_ctl <= 1'b1;
        if (!crst_n) f_run <= 1'b0;
        else if (a_accept) f_run <= 1'b1;
        if (crst_n) f_nib <= {4{an}} & (a_rise ? 4'hF : {f_nib[2:0], 1'b1});
        if (crst_n && a_state == 3'd7 && !a_pos[3]) f_q <= {8{an}} & {f_q[6:0], f_nib[3]};
        // mac_unit and max_reg have no reset: they follow copy a's controls in every cycle
        if (a_load) f_S <= an && (a_subtract ? f_M : 1'b1);
        else if (a_score_en) f_S <= an && f_S && (a_accum_mode ? head_f : (&f_q && f_nib[3]));
        if (a_men) f_M <= an && f_S && (a_mfirst || f_M);
        f_ring <= {an && (a_accum_mode ? head_f : f_ring[0]), f_ring[7:1]};
        if (a_accum_en && a_sel == 3'd0 && a_bitsel == 3'd0) f_L <= an && f_S && (a_first || f_L);
        if (crst_n && a_dstart && a_didle) f_reqr <= an && f_ring[0] && f_L;
        else f_reqr <= f_req;
        if (!crst_n) f_res <= 1'b1;
        else if (a_round) f_res <= an && f_req;              // the division's last step
    end

    always @* begin
        `ifndef RSTC
`define RSTC 3
`endif
`ifndef NO_A1
        if (cyc < `RSTC) assume (!rst_n && ui_in[2]);         // A1 (gl_verify: length RSTC)
`endif
`ifndef NO_A2
        if (a_accept) assume (&f_cfg);                       // A2
`endif
`ifdef H1
`ifndef NO_H1_ASSUME
        if (a_accept && a_cfg[8]) assume (f_run);            // H1
`endif
`endif
        if (cyc >= 3'd1) begin
`ifdef SANITY_IO0
            s_io0: assert (a_uio_out[1] == b_uio_out[1]);
`else
            p_ctl: assert ({a_uo[7:1], a_uio_oe, a_uio_out & a_uio_oe}
                           == {b_uo[7:1], b_uio_oe, b_uio_out & b_uio_oe});
`endif
`ifdef H1
            p_miso: assert (a_uo[0] == b_uo[0]);
`else
            p_miso_f: assert (!f_res || a_uo[0] == b_uo[0]);
`endif
`ifndef NO_LEMMAS
            l_an: assert (an);
`endif
        end
`ifdef INDEP
        // gl_verify: at step 0 every tapped state bit of copy a differs from copy b (no flop is shared)
        if (cyc == 3'd0) c_indep: cover ((&(a_sck_sync ^ b_sck_sync)) && (&(a_cs_sync ^ b_cs_sync)) && (&(a_cfg ^ b_cfg))
            && (&(a_state ^ b_state)) && (a_open ^ b_open) && (a_ssck ^ b_ssck) && (a_sdone ^ b_sdone) && (a_sp ^ b_sp)
            && (&(a_pos ^ b_pos)) && (&(a_tok ^ b_tok)) && (&(a_nib ^ b_nib)) && (&(a_q ^ b_q)) && (&(a_S ^ b_S))
            && (&(a_M ^ b_M)) && (&(a_L ^ b_L)) && (&(a_ring ^ b_ring)) && (&(a_dstep ^ b_dstep)) && (a_ddone ^ b_ddone)
            && (a_dneg ^ b_dneg) && (&(a_dq ^ b_dq)) && (&(a_drem ^ b_drem)) && (&(a_dres ^ b_dres)));
`endif
`ifdef DIFFCOV
        // gl_verify: non-triviality - after the reset and a config frame the unreset state of the two
        // copies still differs everywhere it can while the pins are equal (cover), at a start
        c_diff: cover (cyc == 3'd7 && a_accept && (&(a_ring ^ b_ring)) && (&(a_M ^ b_M)) && (&(a_L ^ b_L))
                       && (&(a_q ^ b_q)) && (&(a_dq ^ b_dq)) && a_pos != b_pos);
`endif
`ifdef COVERS
        // non-vacuity: the assumptions leave runs possible (a fresh run driving the flash
        // command on IO0; a continue run in SCORE)
        c_cmd: cover (f_ctl && a_state == 3'd6 && a_uio_oe[1] && !a_uio_out[0]);
        c_cont: cover (f_ctl && a_state == 3'd7 && a_sp);
`endif
`ifndef NO_LEMMAS
        // lemmas
        l_obs: assert (an || !(f_ctl || f_res || f_S || f_M || f_L || f_reqr || f_nib != 4'd0
                               || f_q != 8'd0 || f_ring != 8'd0));
        if (cyc >= 3'd3) l_sync: assert (a_sck_sync == b_sck_sync && a_cs_sync == b_cs_sync);
        l_cfg: assert (((a_cfg ^ b_cfg) & f_cfg) == 9'd0);
        l_cfgf: assert (!f_ctl || &f_cfg);
        if (an) begin
            l_rst: assert (a_state == b_state && a_open == b_open && a_ssck == b_ssck
                           && a_sdone == b_sdone && a_dstep == b_dstep && a_ddone == b_ddone);
            l_ctl0: assert (a_idle || f_ctl);
            l_sdone: assert (!a_sdone || a_state == 3'd7 || a_state == 3'd3);
        end
        l_ctl: assert (!f_ctl || (a_pos == b_pos && a_tok == b_tok && a_sp == b_sp));
        l_nib: assert (((a_nib ^ b_nib) & f_nib) == 4'd0);
        l_q: assert (((a_q ^ b_q) & f_q) == 8'd0);
        l_s: assert (!f_S || a_S == b_S);
        l_m: assert (!f_M || a_M == b_M);
        l_l: assert (!f_L || a_L == b_L);
        l_r0: assert (!f_ring[0] || a_ring[19:0] == b_ring[19:0]);
        l_r1: assert (!f_ring[1] || a_ring[39:20] == b_ring[39:20]);
        l_r2: assert (!f_ring[2] || a_ring[59:40] == b_ring[59:40]);
        l_r3: assert (!f_ring[3] || a_ring[79:60] == b_ring[79:60]);
        l_r4: assert (!f_ring[4] || a_ring[99:80] == b_ring[99:80]);
        l_r5: assert (!f_ring[5] || a_ring[119:100] == b_ring[119:100]);
        l_r6: assert (!f_ring[6] || a_ring[139:120] == b_ring[139:120]);
        l_r7: assert (!f_ring[7] || a_ring[159:140] == b_ring[159:140]);
        l_dq: assert (!f_req || a_didle || (a_dq == b_dq && a_drem == b_drem && a_dneg == b_dneg));
        l_res: assert (!f_res || a_dres == b_dres);
`ifdef H1
        // H1 run lemmas (copy a alone, asserted): what each state of an accepted run has made
        // fresh. a11 codes: IDLE 0, DIV_START 1, RESTART 2, VALUE 3, OUTPUT 4, DIV_WAIT 5,
        // CMD 6, SCORE 7. In the end every division is of fresh data, so f_res always holds.
        if (an) begin
            j_run:  assert (a_idle || f_run);
            j_cmd:  assert (!(a_state == 3'd2 || a_state == 3'd6) || (a_tok == 4'd0 && !a_sp));
            j_sp:   assert (!(a_state == 3'd3 || a_state == 3'd1 || a_state == 3'd5 || a_state == 3'd4) || a_sp);
            j_nib:  assert (!(a_state == 3'd7 || a_state == 3'd3 || (a_state == 3'd6 && a_pos >= 10'd4))
                            || f_nib == 4'hF);
            j_q:    assert (a_state != 3'd7 || (a_pos[3] ? f_q == 8'hFF
                                                 : (f_q | ~((8'd1 << a_pos[2:0]) - 8'd1)) == 8'hFF));
            j_s:    assert (!((a_state == 3'd7 && (a_pos != 10'd0 || a_sdone)) || a_state == 3'd3) || f_S);
            j_m:    assert (!(((a_state == 3'd7 || a_state == 3'd3) && a_sp)
                              || (a_state == 3'd7 && !a_sp && a_tok != 4'd0)
                              || ((a_idle || a_state == 3'd1 || a_state == 3'd5 || a_state == 3'd4) && f_run))
                            || f_M);
            j_l:    assert (!((a_state == 3'd3 && (a_tok != 4'd0 || a_pos[5:0] >= 6'd57))
                              || (a_state == 3'd7 && a_sp && a_tok != 4'd0)
                              || a_state == 3'd1 || a_state == 3'd5 || a_state == 3'd4) || f_L);
            j_ring: assert (!((a_state == 3'd3 && (a_tok != 4'd0 || a_pos[5:3] != 3'd0))
                              || (a_state == 3'd7 && a_sp && a_tok != 4'd0)
                              || a_state == 3'd1 || a_state == 3'd5 || a_state == 3'd4) || f_ring == 8'hFF);
            j_ring0: assert (!(a_state == 3'd3 && a_tok == 4'd0 && a_pos[5:3] == 3'd0)
                             || (f_ring | (8'hFF >> a_pos[2:0])) == 8'hFF);
            j_div:  assert (a_didle || (a_state == 3'd5 && f_req));
            j_res:  assert (f_res);
        end
`endif
`endif
    end
endmodule
`default_nettype wire
