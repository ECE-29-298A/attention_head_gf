// Golden-only lemma A3 (init independence of the frozen golden), helper invariants.
// Two copies a/b of the GOLDEN design (ca67175f) run from independent arbitrary
// initial states with identical inputs; the core is held in reset in cycles 0..2.
// These relational invariants (all asserted, so all proven) make the contract's
// output equality inductive. They name golden internals only; the golden is
// frozen by the manifest and the git anchor.
localparam [2:0] IDLE = 3'd0, RESTART = 3'd2, CMD = 3'd6, SCORE = 3'd7, VALUE = 3'd3,
                 DIVS = 3'd1, DIVW = 3'd5, OUTP = 3'd4;
wire a_run  = a_st != IDLE;
wire a_div  = a_st == DIVS || a_st == DIVW || a_st == OUTP;
wire a_didle = a_dstep[4] & a_dstep[3];
// pass 2 between and inside tokens, after the first V block of the run
wire a_vdone = a_div || (a_st == SCORE && a_sp && a_tok != 4'd0) || (a_st == VALUE && a_tok != 4'd0);
always @* begin
    // single-copy facts (copy a) that cut unreachable states
    if (!a_after) assert (a_cfgn == 4'd0 && !a_started && !a_mok && a_ok);
    assert (a_cfgn <= 4'd9);
    if (!a_cyc0) begin
        if (a_st == IDLE) assert (!a_sd);
        if (a_sd) assert ((a_st == SCORE || a_st == VALUE) && a_pos == 10'd0);
        if (!a_didle) assert (a_st == DIVW);
        if (a_st == VALUE) assert (a_pos[9:6] == 4'd0 && a_sp);
        if (a_st == RESTART) assert (a_pos == 10'd0);
        if (a_st == RESTART || a_st == CMD) assert (a_tok == 4'd0 && !a_sp);
        if (a_st == CMD) assert (a_pos >= 10'd1 && a_pos <= 10'd161);
        if (a_ok && a_run) assert (a_started && a_cfgn == 4'd9);
        if (a_ok && a_run && (a_sp || a_tok != 4'd0) && a_st != RESTART && a_st != CMD)
            assert (a_mok);
        if (a_ok && a_div) assert (a_sp);
    end
    if (!a_cyc0 && a_ok) begin
        assert (a_cfgn == b_cfgn);
        assert (a_mok == b_mok);
        // reset registers
        assert (a_st == b_st);
        assert (a_fo == b_fo);
        assert (a_sck == b_sck);
        assert (a_sd == b_sd);
        assert (a_dstep == b_dstep);
        assert (a_ddone == b_ddone);
        assert (a_dres == b_dres);
        // synchronizers: from cycle 3 they hold only pin values
        if (a_after) assert (a_sckq == b_sckq && a_csq == b_csq);
        // core.pos counts freely from the first run start
        if (a_started) assert (a_pos == b_pos);
        // run registers, set at the run start
        if (a_run) assert (a_tok == b_tok && a_sp == b_sp);
        if (a_mok) assert (a_M == b_M);
        // tape nibble: reloaded or shifted from the pins every clock
        if (a_st == SCORE || a_st == VALUE) assert (a_nib == b_nib);
        // in CMD (entered at pos 1) bit k has been shifted in from the pins once pos > k
        if (a_st == CMD) assert (((a_nib ^ b_nib) & (a_pos >= 10'd4 ? 4'hf : (4'd1 << a_pos[1:0]) - 4'd1)) == 4'd0);
        // Q byte: the low pos[2:0] bits are loaded while !pos[3], all 8 after
        if (a_st == SCORE) begin
            if (a_pos[3]) assert (a_q == b_q);
            else assert (((a_q ^ b_q) & ((8'd1 << a_pos[2:0]) - 8'd1)) == 8'd0);
        end
        // score: loaded at pos 0..7 of a row, then accumulated
        if ((a_st == SCORE && (a_pos != 10'd0 || a_sd)) || a_st == VALUE) assert (a_S == b_S);
        // weight sum: loaded at token 0's last V bit (pos[5:0] = 111000)
        if (a_vdone || (a_st == VALUE && a_pos[5:0] > 6'b111000)) assert (a_L == b_L);
        // divider datapath while busy
        if (!a_didle) assert (a_dq == b_dq && a_drem == b_drem && a_dneg == b_dneg);
    end
end
// accumulator ring: slot j holds component (pos[2:0] + j) mod 8; token 0's
// bit-7 pass (pos[5:3] = 0) has loaded components 0 .. pos[2:0]-1 so far
genvar j;
generate for (j = 0; j < 8; j = j + 1) begin : ring_eq
    always @* if (!a_cyc0 && a_ok)
        if (a_vdone || (a_st == VALUE && (a_pos[5:3] != 3'd0 || ({29'd0, a_pos[2:0]} + j) >= 8)))
            assert (a_ring[20*j +: 20] == b_ring[20*j +: 20]);
end endgenerate
// config chain: bit i is defined once i + 1 bits were shifted in from cycle 3 on
genvar i;
generate for (i = 0; i < 9; i = i + 1) begin : cfg_eq
    always @* if (!a_cyc0 && a_ok && a_cfgn > i) assert (a_cfg[i] == b_cfg[i]);
end endgenerate
