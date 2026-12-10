// Functional-coverage monitor for max_reg (observes only; bound into the DUT).
// Bins = the frozen contract's cover points (pd_flow/modules/max_reg/verif/formal/max_reg_props.sv),
// minus c_pu_differ and c_pu_converge, which need two DUT copies with different power-up values.
// Semantics as in the formal harness: p* = inputs at the previous edge, M = value after it.
module max_reg_fcov (input logic clk, first, en, input logic [21:0] S_in, M);
    localparam [21:0] MAXPOS = 22'h1FFFFF, MINNEG = 22'h200000, ALL1 = 22'h3FFFFF;
    function automatic logic sgt(input logic [21:0] a, b); return $signed(a) > $signed(b); endfunction
    logic pv = 0, fp, ep, loaded = 0, reloads = 0, gap = 0;
    logic [21:0] Mp, Sp, mx;
    logic [2:0] nacc = 0, nhold = 0;
    always @(posedge clk) begin
        pv <= 1; Mp <= M; Sp <= S_in; fp <= first; ep <= en;
        if (en && first) begin reloads <= loaded; loaded <= 1; mx <= S_in; nacc <= 1; end
        else if (en && loaded) begin if (sgt(S_in, mx)) mx <= S_in; if (nacc != 7) nacc <= nacc + 1; end
        if (loaded && !en) begin if (nhold != 7) nhold <= nhold + 1; end else nhold <= 0;
        if (en && first) gap <= 0; else if (loaded && !en) gap <= 1;
    end
    c_first_lower:   cover property (@(posedge clk) pv && ep && fp && sgt(Mp, Sp) && M == Sp);
    c_first_equal:   cover property (@(posedge clk) pv && ep && fp && Sp == Mp && M == Sp);
    c_gt_update:     cover property (@(posedge clk) pv && ep && !fp && sgt(Sp, Mp) && M == Sp && M != Mp);
    c_tie_hold:      cover property (@(posedge clk) pv && ep && !fp && Sp == Mp && M == Mp);
    c_lt_hold:       cover property (@(posedge clk) pv && ep && !fp && sgt(Mp, Sp) && M == Mp);
    c_en0_greater:   cover property (@(posedge clk) pv && !ep && !fp && sgt(Sp, Mp) && M == Mp);
    c_en0_first:     cover property (@(posedge clk) pv && !ep && fp && Sp != Mp && M == Mp);
    c_neg_vs_pos:    cover property (@(posedge clk) pv && ep && !fp && Sp[21] && !Mp[21] && M == Mp);
    c_pos_vs_neg:    cover property (@(posedge clk) pv && ep && !fp && !Sp[21] && Mp[21] && M == Sp);
    c_max_over_min:  cover property (@(posedge clk) pv && ep && !fp && Sp == MAXPOS && Mp == MINNEG && M == MAXPOS);
    c_min_vs_max:    cover property (@(posedge clk) pv && ep && !fp && Sp == MINNEG && Mp == MAXPOS && M == MAXPOS);
    c_min_tie:       cover property (@(posedge clk) pv && ep && !fp && Sp == MINNEG && Mp == MINNEG && M == MINNEG);
    c_max_tie:       cover property (@(posedge clk) pv && ep && !fp && Sp == MAXPOS && Mp == MAXPOS && M == MAXPOS);
    c_zero_over_m1:  cover property (@(posedge clk) pv && ep && !fp && Sp == 22'd0 && Mp == ALL1 && M == 22'd0);
    c_m1_vs_zero:    cover property (@(posedge clk) pv && ep && !fp && Sp == ALL1 && Mp == 22'd0 && M == 22'd0);
    c_min_over_max_first: cover property (@(posedge clk) pv && ep && fp && Sp == MINNEG && Mp == MAXPOS && M == MINNEG);
    c_seq3_not_last: cover property (@(posedge clk) loaded && nacc >= 3 && pv && ep && !fp && sgt(mx, Sp) && M == mx);
    c_reload_lower:  cover property (@(posedge clk) reloads && pv && ep && fp && sgt(Mp, Sp) && M == Sp);
    c_hold4:         cover property (@(posedge clk) loaded && nhold >= 4 && M == mx);
    c_preload_update:cover property (@(posedge clk) !loaded && pv && ep && !fp && M != Mp);
    c_ctrl_pattern:  cover property (@(posedge clk) loaded && gap && nacc >= 2 && pv && ep && !fp && M == Sp && M != Mp);
endmodule
bind max_reg max_reg_fcov fcov (.clk(clk), .first(first), .en(en), .S_in(S_in), .M(M));
