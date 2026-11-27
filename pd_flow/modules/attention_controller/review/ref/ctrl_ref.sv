// Agent 2 independent reference for attention_controller (OUTPUTS = 8), written from
// review/EXPECTED.md, not from verif/. It is a transaction-level sequencer with its own
// counters (phase, row/block position r, nibble bit nb, ring phase rph, division counter bc):
// it predicts every port output and every control input the controller gives its submodules
// (mac_unit, max_reg, divider), from the controller's INPUTS only.
//
// Assumptions: none. All inputs are free at every step. The DUT has no initial value; the only
// initialised register is the observer `seen` (a reset edge has been taken). Checks start in the
// cycle after the first reset edge (EXPECTED R3).
// White-box wires (w_*) are connected to DUT nets by the SBY script (connect -set, after flatten).
// `ifdef LEMMAS adds state-correspondence assertions (asserted, never assumed) that make the
// property set inductive for the golden; they are proof aids, specific to the golden's encoding.
module ctrl_ref (
    input wire clk, rst_n, start, cont, out_ready, out_shift,
    input wire [3:0] last, score_shift, spi_io
);
    wire idle, spi_cs_n, spi_sck, spi_mosi, spi_mosi_oe, out_valid, out_bit;
    attention_controller #(.OUTPUTS(8)) dut (
        .clk(clk), .rst_n(rst_n), .start(start), .last(last), .score_shift(score_shift),
        .cont(cont), .idle(idle), .spi_cs_n(spi_cs_n), .spi_sck(spi_sck), .spi_mosi(spi_mosi),
        .spi_mosi_oe(spi_mosi_oe), .spi_io(spi_io), .out_valid(out_valid), .out_ready(out_ready),
        .out_shift(out_shift), .out_bit(out_bit));

    // ---- white-box nets (connect -set) ----
    wire w_load, w_sub, w_sen, w_first, w_aen, w_amode, w_men, w_mfirst, w_dstart, w_dshift, w_ddone;
    wire [7:0] w_qi, w_ki, w_v;
    wire [2:0] w_sel, w_bsel;
    wire [11:0] w_L, w_den;
    wire [3:0] w_eshift;
`ifdef LEMMAS
    wire [2:0] w_state, w_oi; wire [9:0] w_pos; wire [3:0] w_token, w_nib; wire [7:0] w_q;
    wire w_sp, w_sd, w_fo; wire [1:0] w_dstate; wire [4:0] w_dstep;
`endif

    // ---- observer / reference state ----
    localparam [2:0] O_IDLE = 0, O_RST = 1, O_CMD = 2, O_DATA = 3, O_WAIT = 4, O_BUSY = 5, O_OUT = 6;
    reg seen; initial seen = 1'b0;
    reg [2:0] ph;
    reg ocs, esck;
    reg [7:0] c;          // CMD cycle 1..161
    reg [10:0] r;         // DATA: 0..1023 score row, 1024..1087 V block (pass 2 only)
    reg pass2;
    reg [3:0] tok;
    reg [1:0] nb;         // bit of the current nibble (0 = IO3)
    reg [3:0] onib;       // nibble taken at the last SCK rise
    reg [7:0] qref;       // Q byte assembled from the tape bits
    reg [2:0] rph;        // ring phase: data cycles of this run mod 8, continues to the end
    reg sd, sd_p1; reg [3:0] sd_tok; // score_done cycle (after a row end), pass 1?, token
    reg [2:0] oi;
    reg [4:0] bc;         // division: 1..24 busy cycles, 25 = done cycle
    reg [11:0] Lcap;
    reg qv;               // a full Q byte has been assembled in this run
    wire [7:0] qmask = (8'd1 << r[2:0]) - 8'd1;

    wire in_score = ph == O_DATA && (!pass2 || r < 11'd1024);
    wire in_value = ph == O_DATA && pass2 && r >= 11'd1024;
    wire [10:0] vb = r - 11'd1024;
    wire isk = r[3];
    wire [2:0] b = r[2:0];
    wire bit_now = onib[~nb];
    wire row_end = in_score && r == 11'd1023;
    wire blk_end = in_value && r == 11'd1087;
    wire run_end = blk_end && tok == last;
    wire [5:0] ci = c[7:2];                       // CMD bit index
    wire [7:0] cmdbyte = 8'h6B;
    wire exp_mosi = ci < 6'd8 && cmdbyte[3'd7 - ci[2:0]];
    wire accept = ph == O_WAIT && rph == oi;

    always @(posedge clk) begin
        if (!rst_n) begin
            seen <= 1'b1; ph <= O_IDLE; ocs <= 1'b1; esck <= 1'b0; sd <= 1'b0;
        end else begin
            esck <= 1'b0; sd <= 1'b0;
            rph <= rph + 3'd1;
            if (sd && sd_p1) begin                // pass-1 bookkeeping, as max_reg takes S
                tok <= sd_tok == last ? 4'd0 : sd_tok + 4'd1;
                pass2 <= sd_tok == last;
            end
            case (ph)
                O_IDLE: if (start) begin
                    tok <= 4'd0; pass2 <= cont;
                    if (cont) begin
                        ph <= O_DATA; r <= 0; nb <= 0; onib <= spi_io; esck <= 1'b1; rph <= 0; qv <= 1'b0;
                    end else begin
                        ph <= O_RST; ocs <= 1'b1;
                    end
                end
                O_RST: begin ph <= O_CMD; c <= 8'd1; ocs <= 1'b0; end
                O_CMD: begin
                    c <= c + 8'd1;
                    if (c[1:0] == 2'd1) esck <= 1'b1;
                    if (c == 8'd161) begin
                        ph <= O_DATA; r <= 0; nb <= 0; onib <= spi_io; rph <= 0; qv <= 1'b0;
                    end
                end
                O_DATA: begin
                    nb <= nb + 2'd1;
                    if (nb == 2'd3 && !run_end) begin onib <= spi_io; esck <= 1'b1; end
                    if (in_score && !isk) qref <= {qref[6:0], bit_now};
                    if (in_score && !isk && b == 3'd7) qv <= 1'b1;
                    if (row_end) begin
                        sd <= 1'b1; sd_p1 <= !pass2; sd_tok <= tok;
                        r <= pass2 ? 11'd1024 : 11'd0;
                    end else if (blk_end) begin
                        r <= 0;
                        if (tok == last) begin ph <= O_WAIT; oi <= 0; end
                        else tok <= tok + 4'd1;
                    end else r <= r + 11'd1;
                end
                O_WAIT: if (accept) begin ph <= O_BUSY; bc <= 5'd1; Lcap <= w_L; end
                O_BUSY: begin bc <= bc + 5'd1; if (bc == 5'd25) ph <= O_OUT; end
                O_OUT: if (out_ready) begin oi <= oi + 3'd1; ph <= oi == 3'd7 ? O_IDLE : O_WAIT; end
                default: ph <= O_IDLE;
            endcase
        end
    end

    always @* if (seen) begin
        // ---------------- ports ----------------
        p_idle:  assert (idle == (ph == O_IDLE));
        p_cs:    assert (spi_cs_n == ocs);
        p_sck:   assert (spi_sck == esck);
        p_oe:    assert (spi_mosi_oe == (ph == O_CMD && c <= 8'd127));
        p_mosi:  assert (!spi_mosi_oe || spi_mosi == exp_mosi);
        p_valid: assert (out_valid == (ph == O_OUT));
        // ---------------- submodule control (white-box ports) ----------------
        p_aen:   assert (w_aen == in_value);
        p_load:  assert (w_load == (in_score && r < 11'd8));
        p_sen:   assert (w_sen == (in_score && isk));
        p_men:   assert (w_men == (sd && sd_p1));
        p_mfirst: assert (!w_men || w_mfirst == (sd_tok == 4'd0));
        p_dstart: assert (w_dstart == accept);
        p_dshift: assert (w_dshift == (out_shift && ph == O_OUT));
        p_den:   assert (w_den == w_L);
        p_eshift: assert (w_eshift == score_shift);
        if (in_score) begin
            p_s_mode: assert (!w_amode);
            p_s_bsel: assert (!isk || w_bsel == ~b);
            p_s_qi:   assert (!isk || w_qi == qref);
            p_s_ki:   assert (!isk || w_ki == {8{bit_now}});
            p_s_sub:  assert (!(isk || (r < 11'd8 && r != 0)) || w_sub == pass2);
        end
        if (in_value) begin
            p_v_mode:  assert (w_amode);
            p_v_sel:   assert (w_sel == vb[2:0] && w_sel == rph);
            p_v_bsel:  assert (w_bsel == ~vb[5:3]);
            p_v_v:     assert (w_v == {8{bit_now}});
            p_v_first: assert (w_first == (tok == 4'd0));
        end
        // A1: the denominator holds its accept-cycle value through the completion edge
        if (ph == O_BUSY && bc <= 5'd24) p_a1: assert (w_L == Lcap);
        p_done:  assert (w_ddone == (ph == O_BUSY && bc == 5'd25));
`ifdef LEMMAS
        l_fo: assert (w_fo == !ocs);
        l_sd: assert (w_sd == sd);
        l_sd2: assert (!sd || (ph == O_DATA && sd_tok == w_token && sd_p1 == !w_sp && r == (sd_p1 ? 11'd0 : 11'd1024)));
        case (ph)
            O_IDLE: l_i: assert (w_state == 3'd0);
            O_RST:  l_r: assert (w_state == 3'd1 && w_token == tok && w_sp == pass2);
            O_CMD:  l_c: assert (w_state == 3'd2 && w_token == tok && w_sp == pass2 && w_pos == {2'b0, c} && c >= 8'd1 && c <= 8'd161);
            O_DATA: begin
                l_d0: assert (in_score ? (w_state == 3'd3 && w_pos == r[9:0]) : (w_state == 3'd4 && w_pos == vb[9:0] && r <= 11'd1087));
                l_d1: assert ((pass2 || r <= 11'd1023) && r <= 11'd1087 && w_token == tok && w_sp == pass2 && nb == r[1:0] && rph == r[2:0]);
                l_d3: assert (qv ? w_q == qref : (in_score && r < 11'd8 && ((w_q ^ qref) & qmask) == 8'd0));
                case (nb)
                    2'd0: l_n0: assert (w_nib == onib);
                    2'd1: l_n1: assert (w_nib[3:1] == onib[2:0]);
                    2'd2: l_n2: assert (w_nib[3:2] == onib[1:0]);
                    default: l_n3: assert (w_nib[3] == onib[0]);
                endcase
            end
            O_WAIT: l_w: assert (w_state == 3'd5 && w_oi == oi && w_pos[2:0] == rph);
            O_BUSY: l_b: assert (w_state == 3'd6 && w_oi == oi && w_pos[2:0] == rph && bc >= 5'd1 && bc <= 5'd25
                                 && (bc <= 5'd23 ? (w_dstate == 2'd1 && w_dstep == bc - 5'd1) :
                                     bc == 5'd24 ? w_dstate == 2'd2 : w_dstate == 2'd0));
            O_OUT:  l_o: assert (w_state == 3'd7 && w_oi == oi && w_pos[2:0] == rph);
            default: l_x: assert (1'b0);
        endcase
        if (ph != O_BUSY) l_div: assert (w_dstate == 2'd0 && !w_ddone);
`endif
    end

`ifdef REF_COVERS
    always @* if (seen) begin
        c_cmd_end:  cover (ph == O_CMD && c == 8'd161);
        c_data:     cover (ph == O_DATA && r == 11'd40 && !pass2);
        c_cont_val: cover (ph == O_DATA && r == 11'd16);
    end
`endif
endmodule
