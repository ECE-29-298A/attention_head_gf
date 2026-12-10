// Functional-coverage monitor for ripple_add (combinational; observes only; bound into each instance).
// Bins = the 16 cover points of the frozen contract (pd_flow/modules/ripple_add/verif/formal/
// ripple_add_props.sv). The harness's second instance (b = ~x, cin = 1, s = a - x) is read in
// place: in mac_unit a subtraction is exactly cin = 1 with b = ~x.
module ripple_add_fcov #(parameter int N = 16) (input logic [N-1:0] a, b, s, input logic cin);
    localparam logic [N-1:0] ONES = {N{1'b1}};
    wire [N:0] full = {1'b0, a} + {1'b0, b} + {{N{1'b0}}, cin};
    wire [N-1:0] x = ~b;
    always @* begin
        c_overflow_wrap:   cover (full[N]);
        c_no_overflow:     cover (!full[N] && s == ONES);
        c_full_propagate:  cover (((a ^ b) == ONES) && cin);
        c_propagate_nocin: cover (((a ^ b) == ONES) && !cin);
        c_cin_a_ones:      cover (cin && a == ONES && b == 0);
        c_max_inputs:      cover (cin && a == ONES && b == ONES);
        c_all_zero:        cover (!cin && a == 0 && b == 0);
        c_cin_only:        cover (cin && a == 0 && b == 0);
        c_msb_generate:    cover (a[N-1] && b[N-1] && s == 0 && !cin);
        c_sub_borrow:      cover (cin && x > a);
        c_sub_zero:        cover (cin && x == a);
        c_s_zero_wrap:     cover (full[N] && s == 0);
        c_s_ones_wrap:     cover (full[N] && s == ONES);
        c_s_msb_by_carry:  cover (s[N-1] && !a[N-1] && !b[N-1]);
        c_s_chain_n:       cover (cin && ((a ^ b) == ONES) && s == 0);
        c_s_sub_minus1:    cover (cin && s == ONES);
    end
endmodule
bind ripple_add ripple_add_fcov #(.N(N)) fcov (.a(a), .b(b), .s(s), .cin(cin));
