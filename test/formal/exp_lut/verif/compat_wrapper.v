// Test-only compatibility wrapper (not part of the chip).
//
// src/exp_lut.v dropped the REGISTERED parameter and the clk, rst_n, start and done ports:
// the shipped block was always REGISTERED = 0, where done = start and W is combinational.
// This contract was written against the old interface, so test/formal/run_formal.sh builds
// the candidate as: src/exp_lut.v with its module renamed to exp_lut_core, followed by this
// file, which restores the old interface around it at REGISTERED = 0 (the golden's
// g_combinational branch). The flow is then run with --registered 0 only; the REGISTERED = 1
// items do not apply to the current RTL.
// REGISTERED is kept only so the contract can still set it (chparam / -G); it must be 0.
/* verilator lint_off UNUSEDPARAM */
module exp_lut #(parameter REGISTERED = 0) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        start,
    input  wire [21:0] D,
    input  wire  [3:0] shift,
    output wire        done,
    output wire  [7:0] W
);
    exp_lut_core core (.D(D), .shift(shift), .W(W));
    assign done = start;
    wire _unused = &{clk, rst_n, 1'b0};
endmodule
/* verilator lint_on UNUSEDPARAM */
