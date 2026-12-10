// Functional-coverage monitor for mac_unit (observes only; bound into the DUT).
// Bins = the 18 cover points of the frozen contract (pd_flow/modules/mac_unit/verif/formal/mac_props.sv).
// The ring covers follow a value from the tail to the head P edges later, as the harness does;
// the tracker re-arms every cycle (the formal one tracks one value), so any qualifying event counts.
module mac_unit_fcov #(parameter int P = 8) (
    input logic clk, accum_mode, load, subtract, score_en, first, accum_en, sel_zero,
    input logic [21:0] M, S, input logic [7:0] qi, ki, W, v, input logic [2:0] bit_sel,
    input logic [11:0] L, input logic [19:0] O0);
    // reference next tail (SPEC R5-R9)
    logic signed [19:0] term, head, tail_n;
    always_comb begin
        if (accum_en && v[bit_sel]) term = (bit_sel == 3'd7) ? -20'sd128 * $signed({12'd0, W}) : $signed({12'd0, W}) <<< bit_sel;
        else term = 20'sd0;
        head = (accum_en && first && bit_sel == 3'd7) ? 20'sd0 : $signed(O0);
        tail_n = accum_mode ? head + term : $signed(O0);
    end
    logic pv = 0; logic [3:0] cnt = 0;
    logic [19:0] tq [P]; logic ev_v [P]; logic ev_lo [P]; logic [19:0] ev_val [P];
    initial for (int i = 0; i < P; i++) ev_v[i] = 0;
    logic p_am, p_load, p_sub, p_se, p_first, p_ae, p_top, p_b0, p_sel0, p_vb, p_kb;
    logic [21:0] p_S, p_M; logic [11:0] p_L; logic [7:0] p_W, p_qi;
    wire ev = accum_mode && accum_en && bit_sel == 3'd7 && v[7] && W == 8'd255;
    always @(posedge clk) begin
        pv <= 1; if (cnt != P) cnt <= cnt + 1;
        for (int i = 0; i < P - 1; i++) begin tq[i] <= tq[i+1]; ev_v[i] <= ev_v[i+1]; ev_lo[i] <= ev_lo[i+1]; ev_val[i] <= ev_val[i+1]; end
        tq[P-1] <= tail_n; ev_v[P-1] <= ev; ev_lo[P-1] <= first; ev_val[P-1] <= tail_n;
        p_am <= accum_mode; p_load <= load; p_sub <= subtract; p_se <= score_en; p_first <= first;
        p_ae <= accum_en; p_top <= bit_sel == 3'd7; p_b0 <= bit_sel == 3'd0; p_sel0 <= sel_zero;
        p_vb <= v[bit_sel]; p_kb <= ki[bit_sel]; p_S <= S; p_M <= M; p_L <= L; p_W <= W; p_qi <= qi;
    end
    c_load0:      cover property (@(posedge clk) pv && p_load && !p_sub && S == 22'd0 && p_S != 22'd0);
    c_loadM_min:  cover property (@(posedge clk) pv && p_load && p_sub && p_M == 22'h200000 && S == 22'h200000);
    c_load_prio:  cover property (@(posedge clk) pv && p_load && p_se && !p_am && p_kb && p_qi != 0 && S == (p_sub ? p_M : 22'd0));
    c_sc_b7_add:  cover property (@(posedge clk) pv && !p_am && p_se && !p_load && p_top && p_kb && !p_sub && p_qi == 8'h80 && S == p_S + 22'd16384);
    c_sc_b7_sub:  cover property (@(posedge clk) pv && !p_am && p_se && !p_load && p_top && p_kb && p_sub && p_qi == 8'h7F && S == p_S + 22'd16256);
    c_sc_b0_neg:  cover property (@(posedge clk) pv && !p_am && p_se && !p_load && p_b0 && p_kb && !p_sub && p_qi == 8'h80 && S == p_S - 22'd128);
    c_sc_wrap:    cover property (@(posedge clk) pv && !p_am && p_se && !p_load && p_S == 22'h1FFFFF && S[21]);
    c_sc_hold:    cover property (@(posedge clk) pv && !p_se && !p_load && S == p_S && p_kb);
    c_sc_in_acc:  cover property (@(posedge clk) pv && p_am && p_se && !p_load && p_ae && p_vb && S != p_S);
    c_acc_load:   cover property (@(posedge clk) cnt == P && ev_v[0] && ev_lo[0] && O0 == ev_val[0] && O0 == 20'hF8080);
    c_acc_add:    cover property (@(posedge clk) cnt == P && ev_v[0] && !ev_lo[0] && O0 == ev_val[0]);
    c_acc_neg:    cover property (@(posedge clk) cnt == P && O0[19] && tq[0] == O0);
    c_hold_score: cover property (@(posedge clk) pv && !p_am && p_ae && cnt == P && O0 == tq[0]);
    c_L_first:    cover property (@(posedge clk) pv && p_ae && p_b0 && p_sel0 && p_first && L == {4'd0, p_W} && p_L != L);
    c_L_add:      cover property (@(posedge clk) pv && p_ae && p_b0 && p_sel0 && !p_first && p_W != 0 && L == p_L + {4'd0, p_W});
    c_L_wrap:     cover property (@(posedge clk) pv && p_ae && p_b0 && p_sel0 && !p_first && L < p_L);
    c_L_sel_hold: cover property (@(posedge clk) pv && p_ae && p_b0 && !p_sel0 && p_W != 0 && L == p_L);
    c_L_bit_hold: cover property (@(posedge clk) pv && p_ae && !p_b0 && p_sel0 && p_W != 0 && L == p_L);
endmodule
bind mac_unit mac_unit_fcov #(.P(OUTPUTS)) fcov (.clk(clk), .accum_mode(accum_mode), .load(load),
    .subtract(subtract), .score_en(score_en), .first(first), .accum_en(accum_en), .sel_zero(sel == 0),
    .M(M), .S(S), .qi(qi), .ki(ki), .W(W), .v(v), .bit_sel(bit_sel), .L(L), .O0(O0));
