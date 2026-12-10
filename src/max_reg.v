/*
Jinyuan Zhao
Max comparator
*/

module max_reg (
    input  wire              clk,
    input  wire              first,   // first score of the query: take it unconditionally
    input  wire              en,      // a finished score is on S_in this tick
    input  wire signed [21:0] S_in,
    output reg  signed [21:0] M
);

/*
Every time we finished a score (from mac_unit), max_reg compares to the biggest one it's seen so far and keep whichever one is larger.
After the last key it will hold M (top score). The first score is loaded
directly, so no reset or sentinel value is needed.
*/

/* 
Why 22 bits?
Each Qi, Ki is between -128 and 127
the largest possible multiplication is 16384
with 64 dimensions it is 1048576
and the smallest is -1040384
21 bit signed IS NOT ENOUGH BY 1 !!!!
*/

/*
On first:

This is area optimization. Otherwise we would have rst
Which introduces reset logic and requires initializing the register 
to a sufficiently negative sentinel value.

The first valid score overwrites whatever was previously stored, 
even if the old value is undefined. 
There is no requirement for M to have a valid value before that point.
*/

always @(posedge clk) begin
    // If enabled and, either this is the first, or S_in is bigger than M
    if (en && (first || S_in > M)) begin
        // Max is S_in
        M <= S_in;
    end
end

endmodule
