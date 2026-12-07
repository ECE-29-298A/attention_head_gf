/*
Jinyuan Zhao
Serial Multiply Accumulation 
*/

// Score MAC and V accumulator sharing one 22-bit ripple adder and one shifter.

/*
Pass 1:             S = Q * K, store 22 bits
Pass 2:             S = M - Q * K, store in the same 22 bits
Weighted Values:    Oi <- Oi + WVi, store 160 bits
Weighted Sum:       L <- L + W, 12 bits.
*/

/*
scoring and value accumulation never need to happen simultaneously
so we can switch between them using the same hardware
AREA SAVING!!!!

accum_mode = 0: Compute query-key scores
accum_mode = 1: Accumulate weighted values, or rotate the ring while idle
*/

/*
We have 3 types of storage.
S: 22 bits -> score, score difference
L: 12 bits -> sum of exp. weights
Ring: 160 bits
Total 194 bits of storage

Important to note that the Q, K, V are not stored here, rather they are stored
externally and streamed in.
*/

/*
Big feature of this file is bit-serial shift-and-add multiplication.
Instead of instantiating an entire multiplier circuit, we can process one bit of the second operand per clock, 
conditionally adding a shifted version of the first operand.

For signed integers, the MAC needs to subtract contribution of bit 7 and add all others. Then it works.

This saved A LOT of area...
*/

/*
On the ring...

This ring is awesome. 

The lowest 20 bits are the head of the ring. 
On every clock, the head is removed, optionally updated by the shared adder, and inserted at the tail.

Why not just use eight stationary registers and an index?

That would require selecting one of 8 20 bit values, feeding it to adder and routing the updated value back
The ring removes much of that selection logic by making the next accumulator automatically arrive at the adder.
The trade-off is that all 160 ring bits are clocked every cycle, even when their mathematical values are unchanged.
*/

/*
To make the ring work, v is not stored as consecutive INT8 elements. Instead the host has to do work to arrange them into planes

v0[7] v1[7] ... v7[7]
v0[6] v1[6] ... v7[6]
.
.
.
v0[0] v1[0] ... v7[0]

Where each row is streamed left to right 
Whenever the next bit arrives, its corresponding accumulator is already at the head of the ring.
*/

/*
During score computation

The ring still rotates, but its head bypasses the adder:
Since a score row lasts 1024 clocks, and 1024 mod 8 = 0, 
the accumulators return to their original positions by the time the next value block arrives.
*/

module mac_unit #(parameter OUTPUTS = 8) ( // 2, 4 or 8
    input  wire              clk,
    input  wire              accum_mode,
    // score side
    input  wire              load, subtract,
    input  wire signed [21:0] M,
    input  wire              score_en,
    input  wire signed [7:0] qi, ki,
    // accumulate side
    input  wire              first, accum_en,
    input  wire        [7:0] W,
    input  wire [$clog2(OUTPUTS)-1:0] sel,
    input  wire signed [7:0] v,
    input  wire        [2:0] bit_sel,
    output reg  signed [21:0] S,
    output reg        [11:0] L,
    output wire signed [19:0] O0 // |O| <= 16 * 255 * 128 = 522240
);
    // ring[19:0] is the head O0; the tail takes the head's new sum 
    // (or the head unchanged while scoring).
    reg [20*OUTPUTS-1:0] ring; // Each sum corresponds to one output component of the attention head.
    assign O0 = ring[19:0];

    /*
    We select the multiplicand. Either weight W or query Q.
    Both are extended to nine bits because W can be as large as 255, whereas Q can be negative.
    */
    wire [8:0] x = accum_mode ? {1'b0, W} : {qi[7], qi};

    // This determines whether the current multiplication term contributes anything
    wire bit_on = accum_mode ? (accum_en && v[bit_sel]) : ki[bit_sel];

    /*
    Should this term be subtracted?

    (From comments on negative earlier)
    
    Bit 7 of an INT8 is worth -128, not +128, so on bit 7 the term is subtracted.
    Pass 2 where subtract = 1 flips score term, so S goes from M down to M - Q * K.
    W is unsigned, so when accumulating only v's sign bit subtracts.
    */
    wire top = bit_sel == 3'd7;
    wire neg = accum_mode ? (accum_en && top) : (top ^ subtract);

    /*
    The RTL performs conditional two's-complement negation and shifting while sharing the main adder.
    Since -y = ~y + 1, 
    Instead of computing that +1 in a separate negation circuit, 
    the MAC supplies it directly to the carry input of the ripple-carry adder.
    (neg)
    */

    /*
    If the bit is 0 the term is 0. When neg is 1 that becomes ~0 + 1 = 0. (Correct behaviour)
    */
    wire [8:0] xn = bit_on ? x ^ {9{neg}} : {9{neg}};

    /*
    Shift xn left by bit_sel, using only a right shift:
    park xn at bits 15..7 (already shifted left by 7), then shift right by 7 - bit_sel.
    Above xn: copies of its sign bit. Below xn: 7 copies of neg, because inverting a
    left-shifted value also turns its zero low bits into ones.
    */
    wire [28:0] t29 = {{13{xn[8]}}, xn, {7{neg}}};
    wire [28:0] tsh = t29 >> (3'd7 - bit_sel);
    wire [21:0] term = tsh[21:0];
    wire _unused_t = &{tsh[28:22], 1'b0}; // bits above 21 are only sign copies

    /*
    V bits arrive MSB first, so the first token's bit 7 is the first V bit of a run.
    There the sum starts from 0 instead of the old ring value: this clears the ring
    without a reset.
    */
    wire load_o = accum_en && first && top;
    // Adder input a: the ring head (sign-extended to 22 bits, or 0 on load_o) when accumulating, S when scoring
    wire [21:0] a = accum_mode ? (load_o ? 22'd0 : {{2{O0[19]}}, O0}) : S;
    wire [21:0] sum;
    // The one shared 22-bit adder: sum = a + term + cin
    ripple_add #(.N(22)) adder (.a(a), .b(term), .cin(neg), .s(sum));

    // L is the sum of the weights (the softmax denominator).
    // 12 bits is enough: at most 16 tokens * 255 = 4080 < 4096
    wire [11:0] L_next;
    wire [11:0] L_sum;
    ripple_add #(.N(12)) l_adder (.a(L), .b({4'b0, W}), .cin(1'b0), .s(L_sum));
    // The first token loads W instead of adding, so L needs no reset either
    assign L_next = first ? {4'b0, W} : L_sum;


    always @(posedge clk) begin
        // These ring registers rotate every clock cycle!!
        // Turn the ring one step: the head's new value goes to the tail
        ring <= {accum_mode ? sum[19:0] : O0, ring[20*OUTPUTS-1:20]};

        // W must be added only once per token, not once per V bit
        // Only clock 57 of the 64-clock value block updates L, when component 0 receives its least significant bit.
        if (accum_en && ~|sel && bit_sel == 3'd0) L <= L_next;
        // Start a score at 0 (pass 1) or M (pass 2), then add one term per score_en cycle
        if (load) 
            S <= subtract ? M : 22'sd0; // subtract is second pass flag. pass 1 = 0, 2 = 1
            // Pass 1 initializes S to zero and computes the dot product.
            // Pass 2 initializes S to the maximum previously calculated by max_reg.v and subtracts the dot product.
            // The output of S has 2 meanings
        else if (score_en) 
            S <= $signed(sum);
    end
endmodule
