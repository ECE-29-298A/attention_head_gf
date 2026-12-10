// Functional-coverage monitor for attention_controller (observes only; bound into the DUT, reads
// internal state like the golden-internal formal harness does).
// Bins = the contract's 30 cover points (pd_flow/modules/attention_controller/verif/formal/
// ctrl_int_props.vh, cv[0..29]), all reset-anchored, plus the 2 chip-level covers of
// pd_flow/postsignoff/gl_test/formal/chip_proto.sv (x_cmd, x_cont; counted for the top test only).
module ctrl_fcov (input logic clk, rst_n, out_shift, spi_cs_n, spi_mosi_oe, second_pass, score_done,
                  input logic [2:0] state, input logic [3:0] token, last);
    localparam [2:0] IDLE = 3'd0, RESTART = 3'd2, CMD = 3'd6, SCORE = 3'd7, VALUE = 3'd3,
                     DIV_START = 3'd1, DIV_WAIT = 3'd5, OUTPUT = 3'd4;
    logic f_rs = 0, f_okr = 0, f_rsr = 0, f_prs = 0, f_pdl = 0, f_pdn = 0, f_pshift = 0, f_pcs = 1;
    logic [2:0] f_pst = IDLE;
    always @(posedge clk) begin
        f_okr <= f_rs && rst_n; f_rsr <= f_rs && !rst_n; if (!rst_n) f_rs <= 1;
        f_pst <= state;
        f_pdl <= score_done && !second_pass && token == last;
        f_pdn <= score_done && !second_pass && token != last;
        f_pshift <= state == OUTPUT && out_shift;
        f_pcs <= spi_cs_n; f_prs <= f_rs;
    end
    c_idle_hold:  cover property (@(posedge clk) f_okr && f_pst == IDLE && state == IDLE);
    c_idle_fresh: cover property (@(posedge clk) f_okr && f_pst == IDLE && state == RESTART);
    c_idle_cont:  cover property (@(posedge clk) f_okr && f_pst == IDLE && state == SCORE);
    c_restart:    cover property (@(posedge clk) f_okr && f_pst == RESTART && state == CMD);
    c_cmd_step:   cover property (@(posedge clk) f_okr && f_pst == CMD && state == CMD);
    c_cmd_end:    cover property (@(posedge clk) f_okr && f_pst == CMD && state == SCORE);
    c_score_step: cover property (@(posedge clk) f_okr && f_pst == SCORE && state == SCORE);
    c_p1_last:    cover property (@(posedge clk) f_okr && f_pdl && second_pass);
    c_p1_next:    cover property (@(posedge clk) f_okr && f_pdn && !second_pass);
    c_score_value:cover property (@(posedge clk) f_okr && f_pst == SCORE && state == VALUE);
    c_value_step: cover property (@(posedge clk) f_okr && f_pst == VALUE && state == VALUE);
    c_value_next: cover property (@(posedge clk) f_okr && f_pst == VALUE && state == SCORE);
    c_value_div:  cover property (@(posedge clk) f_okr && f_pst == VALUE && state == DIV_START);
    c_ds_wait:    cover property (@(posedge clk) f_okr && f_pst == DIV_START && state == DIV_START);
    c_ds_go:      cover property (@(posedge clk) f_okr && f_pst == DIV_START && state == DIV_WAIT);
    c_dw_wait:    cover property (@(posedge clk) f_okr && f_pst == DIV_WAIT && state == DIV_WAIT);
    c_dw_done:    cover property (@(posedge clk) f_okr && f_pst == DIV_WAIT && state == OUTPUT);
    c_out_hold:   cover property (@(posedge clk) f_okr && f_pst == OUTPUT && state == OUTPUT);
    c_out_next:   cover property (@(posedge clk) f_okr && f_pst == OUTPUT && state == DIV_START);
    c_out_idle:   cover property (@(posedge clk) f_okr && f_pst == OUTPUT && state == IDLE);
    c_out_shift:  cover property (@(posedge clk) f_okr && f_pshift && state == OUTPUT);
    c_cs_fall:    cover property (@(posedge clk) f_okr && f_pcs && !spi_cs_n);
    c_cs_rise:    cover property (@(posedge clk) f_prs && !f_pcs && spi_cs_n);
    c_rst_restart:cover property (@(posedge clk) f_rsr && f_pst == RESTART);
    c_rst_cmd:    cover property (@(posedge clk) f_rsr && f_pst == CMD);
    c_rst_score:  cover property (@(posedge clk) f_rsr && f_pst == SCORE);
    c_rst_value:  cover property (@(posedge clk) f_rsr && f_pst == VALUE);
    c_rst_ds:     cover property (@(posedge clk) f_rsr && f_pst == DIV_START);
    c_rst_dw:     cover property (@(posedge clk) f_rsr && f_pst == DIV_WAIT);
    c_rst_out:    cover property (@(posedge clk) f_rsr && f_pst == OUTPUT);
    // chip-level covers (pd_flow/postsignoff/gl_test/formal/chip_proto.sv c_cmd, c_cont)
    x_cmd:        cover property (@(posedge clk) f_rs && state == CMD && spi_mosi_oe && !spi_cs_n);
    x_cont:       cover property (@(posedge clk) f_rs && state == SCORE && second_pass);
endmodule
bind attention_controller ctrl_fcov fcov (.clk(clk), .rst_n(rst_n), .out_shift(out_shift), .spi_cs_n(spi_cs_n),
    .spi_mosi_oe(spi_mosi_oe), .second_pass(second_pass), .score_done(score_done), .state(state),
    .token(token), .last(last));
