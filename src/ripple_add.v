// Ripple-carry adder: s = a + b + cin, modulo 2^N (the carry out is dropped).
//
// Author: Jinyuan Zhao
//
// mac_unit.v instantiates this module twice, with different widths: a 22-bit adder for
// the score and the weighted-value accumulation, and a 12-bit adder for the sum of the
// exponential weights. Together they form 34 full adders before synthesis optimization.
// Subtraction needs no special case here: mac_unit.v inverts the operand and sets cin.
// The module is purely combinational.
//
// Style-guide deviations:
// - Verilog-2001 file (.v): wire instead of logic, because some formal flows read the
//   file in Verilog-2005 mode.
// - The parameter keeps its historic name N.
`default_nettype none

module ripple_add #(
    parameter integer N = 16
) (
    input  wire [N-1:0] a,
    input  wire [N-1:0] b,
    input  wire         cin,
    output wire [N-1:0] s
);
    wire [N-1:0] c; // c[i] is the carry into bit i; the final carry out is discarded
    assign c[0] = cin;

    genvar i;
    for (i = 0; i < N; i = i + 1) begin : gen_full_adder
        assign s[i] = a[i] ^ b[i] ^ c[i];
        if (i < N - 1) begin : gen_carry
            assign c[i + 1] = (a[i] && b[i]) || (c[i] && (a[i] ^ b[i]));
        end
    end
endmodule

`default_nettype wire
