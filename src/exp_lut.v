// Exponent LUT: turns a score's distance below the maximum into its softmax weight.
//
// Author: Jinyuan Zhao
//
// D = M - S is how far a score lies below the maximum M. The table input is
// D' = D / 2^shift, rounded to the nearest integer, and the weight is
// W = round(255 * e^(-D'/4)), from 0 to 255. W is 0 once D' reaches 25, so the whole
// function is this 25-entry table:
//   D':  0   1   2   3   4  5  6  7  8  9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 | 25+
//   W : 255 199 155 120 94 73 57 44 35 27 21 16 13 10  8  6  5  4  3  2  2  1  1  1  1 |  0
//
// Why the shift: the scores are raw 64-dimension INT8 dot products, far wider than this
// table. The host picks shift (0 to 15) from the Q and K scales so that one step of D'
// is 0.25 of the real (float) attention score. docs/design.md explains how.
//
// The module is purely combinational.
//
// Style-guide deviations:
// - Verilog-2001 file (.v): reg/wire and always @(*) instead of logic and always_comb,
//   because some formal flows read the file in Verilog-2005 mode.
// - Plain case instead of unique case, to keep the synthesized netlist unchanged.
// - Ports D, W keep their historic upper-case names, which test benches and formal
//   scripts use.
`default_nettype none

module exp_lut (
    input  wire [21:0] D,     // M - S >= 0 (< 2^21 for INT8 scores)
    input  wire [3:0]  shift, // D is rounded and shifted right by this
    output wire [7:0]  W      // 0 to 255, unsigned
);
    // Shift D right by shift and keep one extra low bit: aligned[0] is the rounding bit
    // and aligned[5:1] is the table index. The 0 appended below D makes the rounding
    // bit 0 when shift is 0.
    //
    // A full-width barrel shifter (21 bits in every stage) would take
    // 21 + 21 + 21 + 21 = 84 muxes. This progressively narrowing shifter takes
    // 13 + 9 + 7 + 6 = 35 muxes.
    wire [20:0] delta_guard = {D[19:0], 1'b0}; // 20 bits of D, then a 0 bit
    // shift[3] (shift by 8) selects the top 13 bits, otherwise the bottom 13 bits.
    wire [12:0] stage8 = shift[3] ? delta_guard[20:8] : delta_guard[12:0];
    // The same for shift[2] (by 4), shift[1] (by 2) and shift[0] (by 1).
    wire [8:0] stage4 = shift[2] ? stage8[12:4] : stage8[8:0];
    wire [6:0] stage2 = shift[1] ? stage4[8:2] : stage4[6:0];
    wire [5:0] aligned = shift[0] ? stage2[6:1] : stage2[5:0];
    // A set rounding bit means the fraction was at least 0.5, so round the integer up.
    wire [5:0] index = {1'b0, aligned[5:1]} + {5'd0, aligned[0]};

    // A large D can hide as a small index. For example, with D = 32 and shift = 0 the
    // low bits are 0, so the table would return 255 for a token that should get
    // weight 0. Any set bit that the narrowing stages drop therefore means
    // out of range. This is the smallest implementation: it reads 22 signals with
    // 21 gates.
    wire out_of_range = (|D[21:20]) || index[5] ||   // very large D, or rounding overflow
        (!shift[3] && (|delta_guard[20:13])) ||       // overflow at the first stage
        (!shift[2] && (|stage8[12:9])) ||             // overflow at the second stage
        (!shift[1] && (|stage4[8:7])) ||              // overflow at the third stage
        (!shift[0] && stage2[6]);                     // overflow at the final stage

    // Look up the weight.
    reg [7:0] weight;
    always @(*) begin
        if (out_of_range) begin
            weight = 8'd0; // D' >= 32: far too far behind, so the weight rounds to 0
        end else begin
            case (index[4:0])
                5'd0:    weight = 8'd255;
                5'd1:    weight = 8'd199;
                5'd2:    weight = 8'd155;
                5'd3:    weight = 8'd120;
                5'd4:    weight = 8'd94;
                5'd5:    weight = 8'd73;
                5'd6:    weight = 8'd57;
                5'd7:    weight = 8'd44;
                5'd8:    weight = 8'd35;
                5'd9:    weight = 8'd27;
                5'd10:   weight = 8'd21;
                5'd11:   weight = 8'd16;
                5'd12:   weight = 8'd13;
                5'd13:   weight = 8'd10;
                5'd14:   weight = 8'd8;
                5'd15:   weight = 8'd6;
                5'd16:   weight = 8'd5;
                5'd17:   weight = 8'd4;
                5'd18:   weight = 8'd3;
                5'd19:   weight = 8'd2;
                5'd20:   weight = 8'd2;
                5'd21:   weight = 8'd1;
                5'd22:   weight = 8'd1;
                5'd23:   weight = 8'd1;
                5'd24:   weight = 8'd1;
                default: weight = 8'd0; // D' = 25..31 already rounds to 0
            endcase
        end
    end

    assign W = weight;
endmodule

`default_nettype wire
