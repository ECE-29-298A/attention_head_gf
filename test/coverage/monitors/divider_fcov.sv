// Functional-coverage monitor for divider (observes only; bound into the DUT).
// Bins = the frozen contract's cover points for the configuration in use
// (pd_flow/modules/divider/verif/formal/divider_props.sv), minus c_pu_busy and c_pu_result
// (power-up state, not meaningful in a single 2-state simulation). With CHECK_INVALID = 1 that is
// 13 bins (c_invalid, c_lzero included). c_unspec (configuration 00, a request outside A1-A4)
// is not applicable to a caller that never makes one and is not counted.
module divider_fcov #(parameter int CI = 1) (
    input logic clk, rst_n, start, shift, busy, done,
    input logic signed [19:0] sum_in, input logic [11:0] denominator, input logic signed [11:0] result);
    logic seen = 0, pv = 0, rst_p, shift_p, start_p, busy_p, done_p;
    logic signed [11:0] res_p;
    logic valid_r, tie_r, lzero_r;
    wire [19:0] mag = sum_in[19] ? -sum_in : sum_in;
    wire [31:0] num = {mag, 5'd0};                        // 32 |S|
    wire [31:0] den2 = {denominator, 1'b0};               // 2 L
    wire [31:0] m = (denominator == 0) ? 0 : (num + denominator) / den2;
    wire valid = denominator != 0 && sum_in != -20'sd524288 && (sum_in[19] ? m <= 2048 : m <= 2047);
    wire tie = denominator != 0 && (num % den2) == {20'd0, denominator};
    always @(posedge clk) begin
        if (!rst_n) seen <= 1;
        pv <= 1; rst_p <= rst_n; shift_p <= shift; start_p <= start; busy_p <= busy; done_p <= done; res_p <= result;
        if (rst_n && start && !busy) begin valid_r <= valid; tie_r <= tie; lzero_r <= denominator == 0; end
    end
    c_done_pos:   cover property (@(posedge clk) seen && done && (CI == 1 || valid_r) && result > 0);
    c_done_neg:   cover property (@(posedge clk) seen && done && (CI == 1 || valid_r) && result < 0);
    c_max:        cover property (@(posedge clk) seen && done && result == 12'sd2047);
    c_min:        cover property (@(posedge clk) seen && done && result == -12'sd2048);
    c_tie_neg:    cover property (@(posedge clk) seen && done && valid_r && tie_r && result < 0);
    c_start_busy: cover property (@(posedge clk) seen && busy && start && busy_p);
    c_shift_busy: cover property (@(posedge clk) seen && busy_p && busy && shift_p && result != res_p);
    c_shift_done: cover property (@(posedge clk) seen && done && shift_p && result != {res_p[10:0], 1'b0} && result != 0);
    c_b2b:        cover property (@(posedge clk) seen && rst_p && done_p && start_p && busy);
    c_abort:      cover property (@(posedge clk) seen && pv && !rst_p && busy_p);
    c_hold:       cover property (@(posedge clk) seen && rst_p && !done && !busy && !shift_p && result != 0);
    generate if (CI == 1) begin : g_ci
        c_invalid: cover property (@(posedge clk) seen && done && !valid_r && !lzero_r);
        c_lzero:   cover property (@(posedge clk) seen && done && lzero_r);
    end endgenerate
endmodule
bind divider divider_fcov #(.CI(CHECK_INVALID)) fcov (.clk(clk), .rst_n(rst_n), .start(start), .shift(shift),
    .busy(busy), .done(done), .sum_in(sum_in), .denominator(denominator), .result(result));
