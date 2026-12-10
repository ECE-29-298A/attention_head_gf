// Max comparator: the running maximum M of the pass-1 scores.
//
// Author: Jinyuan Zhao
//
// Each time mac_unit finishes a score, max_reg compares it with the largest score seen
// so far and keeps the larger one. After the last key it holds M, the top score.
//
// Why 22 bits: each Q[i] and K[i] lies in -128..127, so one product lies in
// -16256..16384, and a 64-dimension dot product in -1040384..1048576. A 21-bit signed
// register falls short by one.
//
// No reset (an area optimization): the first score of a query (first = 1) is loaded
// unconditionally, so M needs neither reset logic nor a very negative start value. It
// overwrites whatever M held, even an undefined value, and nothing reads M before then.
//
// Style-guide deviations:
// - Verilog-2001 file (.v): reg/wire and always @ instead of logic and always_ff,
//   because some formal flows read the file in Verilog-2005 mode.
// - Ports S_in and M keep their historic upper-case names, which test benches and
//   formal scripts use.
`default_nettype none

module max_reg (
    input  wire               clk,
    input  wire               first, // first score of the query: take it unconditionally
    input  wire               en,    // a finished score is on S_in this cycle
    input  wire signed [21:0] S_in,
    output reg  signed [21:0] M
);
    always @(posedge clk) begin
        // Take S_in when it is the query's first score or larger than M.
        if (en && (first || S_in > M)) begin
            M <= S_in;
        end
    end
endmodule

`default_nettype wire
