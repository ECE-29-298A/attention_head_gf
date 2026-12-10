// Serial multiply-accumulate: the score MAC and the V accumulator, sharing one 22-bit
// ripple adder and one shifter.
//
// Author: Jinyuan Zhao
//
// docs/design.md describes what this computes (pass 1, pass 2, the weighted values and
// the weight sum) and how much it stores.
//
// Shared hardware: scoring and value accumulation never happen at the same time, so
// they share one adder, which saves area.
//   accum_mode = 0: compute query-key scores.
//   accum_mode = 1: accumulate weighted values, or rotate the ring while idle.
//
// Bit-serial shift-and-add multiplication: instead of a full multiplier, the MAC takes
// one bit of the second operand per clock and conditionally adds a shifted copy of the
// first operand. For signed operands it subtracts the bit-7 term and adds all others.
// This saves a lot of area.
//
// The accumulator ring: the lowest 20 bits are the head of the ring. On every clock the
// head is removed, optionally updated by the shared adder, and inserted at the tail.
// docs/design.md explains why this beats eight stationary registers and an index.
// To make the ring work, the host arranges V by bit plane rather than as consecutive
// INT8 elements: one plane per bit, bit 7 first. When the next bit arrives, its
// accumulator is already at the head of the ring. docs/design.md has the layout.
//
// While scoring, the ring still rotates but its head bypasses the adder. A score row
// lasts 1024 clocks, and 1024 mod 8 = 0, so the accumulators are back in place when the
// next value block arrives.
//
// Style-guide deviations:
// - Verilog-2001 file (.v): reg/wire and always @ instead of logic and always_ff,
//   because some formal flows read the file in Verilog-2005 mode.
// - Ports M, W, S, L, O0 and the parameter OUTPUTS keep their historic upper-case names,
//   and the instances keep their names (adder, l_adder): test benches, formal scripts
//   and the SDC refer to them.
`default_nettype none

module mac_unit #(
    parameter integer OUTPUTS = 8 // 2, 4 or 8
) (
    input  wire                       clk,
    input  wire                       accum_mode,
    // Score side
    input  wire                       load,
    input  wire                       subtract,
    input  wire signed [21:0]         M,
    input  wire                       score_en,
    input  wire signed [7:0]          qi,
    input  wire signed [7:0]          ki,
    // Accumulate side
    input  wire                       first,
    input  wire                       accum_en,
    input  wire        [7:0]          W,
    input  wire [$clog2(OUTPUTS)-1:0] sel,
    input  wire signed [7:0]          v,
    input  wire        [2:0]          bit_sel,
    output reg  signed [21:0]         S,
    output reg         [11:0]         L,
    output wire signed [19:0]         O0 // |O| <= 16 * 255 * 128 = 522240
);
    // ring[19:0] is the head O0. Each 20-bit sum is one output component of the
    // attention head. The tail takes the head's new sum (or the unchanged head while
    // scoring).
    reg [20*OUTPUTS-1:0] ring;
    assign O0 = ring[19:0];

    // The multiplicand: weight W or query Q. Both are extended to nine bits, because W
    // can be as large as 255 and Q can be negative.
    wire [8:0] multiplicand = accum_mode ? {1'b0, W} : {qi[7], qi};

    // Whether the current multiplication term contributes anything.
    wire bit_on = accum_mode ? (accum_en && v[bit_sel]) : ki[bit_sel];

    // Whether the term is subtracted. Bit 7 of an INT8 is worth -128, not +128, so the
    // bit-7 term is subtracted. In pass 2 (subtract = 1) the score terms flip, so S goes
    // from M down to M - Q * K. W is unsigned, so when accumulating only V's sign bit
    // subtracts.
    wire top = bit_sel == 3'd7;
    wire neg = accum_mode ? (accum_en && top) : (top ^ subtract);

    // The term is negated (two's complement) and shifted while sharing the main adder.
    // Since -y = ~y + 1, the MAC inverts the term here and feeds the +1 to the adder's
    // carry input (neg), instead of using a separate negation circuit. A zero bit gives
    // a zero term; with neg = 1 that becomes ~0 + 1 = 0, which is still correct.
    wire [8:0] term_unshifted = bit_on ? (multiplicand ^ {9{neg}}) : {9{neg}};

    // Shift term_unshifted left by bit_sel, using only a right shift: park it at bits
    // 15..7 (already shifted left by 7), then shift right by 7 - bit_sel. Above it go
    // copies of its sign bit. Below it go 7 copies of neg, because inverting a
    // left-shifted value also turns its zero low bits into ones.
    wire [28:0] term_parked = {{13{term_unshifted[8]}}, term_unshifted, {7{neg}}};
    wire [28:0] term_shifted = term_parked >> (3'd7 - bit_sel);
    wire [21:0] term = term_shifted[21:0];
    wire _unused_t = &{term_shifted[28:22], 1'b0}; // bits above 21 are only sign copies

    // V bits arrive MSB first, so the first token's bit 7 is the first V bit of a run.
    // There the sum starts from 0 instead of the old ring value, which clears the ring
    // without a reset.
    wire load_o = accum_en && first && top;
    // Adder input a: the ring head (sign-extended to 22 bits, or 0 on load_o) when
    // accumulating, S when scoring.
    wire [21:0] a = accum_mode ? (load_o ? 22'd0 : {{2{O0[19]}}, O0}) : S;
    wire [21:0] sum;
    // The one shared 22-bit adder: sum = a + term + neg.
    ripple_add #(.N(22)) adder (
        .a(a),
        .b(term),
        .cin(neg),
        .s(sum)
    );

    // L is the sum of the weights (the softmax denominator). 12 bits are enough: at most
    // 16 tokens * 255 = 4080 < 4096.
    wire [11:0] weight_sum_added;
    ripple_add #(.N(12)) l_adder (
        .a(L),
        .b({4'd0, W}),
        .cin(1'b0),
        .s(weight_sum_added)
    );
    // The first token loads W instead of adding it, so L needs no reset either.
    wire [11:0] weight_sum_next = first ? {4'd0, W} : weight_sum_added;

    always @(posedge clk) begin
        // The ring turns one step every clock: the head's new value goes to the tail.
        ring <= {accum_mode ? sum[19:0] : O0, ring[20*OUTPUTS-1:20]};

        // W must be added once per token, not once per V bit. Only clock 57 of the
        // 64-clock value block updates L: the one where component 0 receives its least
        // significant bit.
        if (accum_en && (~|sel) && (bit_sel == 3'd0)) begin
            L <= weight_sum_next;
        end

        // Start a score at 0 (pass 1) or M (pass 2), then add one term per score_en
        // cycle. subtract is the pass-2 flag. Pass 1 starts S at zero and computes the
        // dot product, so S is the score. Pass 2 starts S at the maximum found by
        // max_reg and subtracts the dot product, so S is M minus the score.
        if (load) begin
            S <= subtract ? M : 22'sd0;
        end else if (score_en) begin
            S <= $signed(sum);
        end
    end
endmodule

`default_nettype wire
