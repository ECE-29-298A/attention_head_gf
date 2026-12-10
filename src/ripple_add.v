/*
Jinyuan Zhao
Ripple Add Module 
*/

/*
mac_unit.v instantiates this module twice, with different widths

For adder, it has 22 bits. It's for score calculation and weighted-value accumulation
for l_adder it has 12 bits and for Sum of exponential weights

Together, these instantiate 34 logical full adders (before synthesis optimization)
*/

/*
The inversion for subtraction happens inside mac_unit.v, so we don't have special case
for subtraction here.
*/

module ripple_add #(parameter N = 16) (
    input  wire [N-1:0] a,
    input  wire [N-1:0] b,
    input  wire         cin,
    output wire [N-1:0] s
);
    wire [N-1:0] c; // Final carry out is discarded
    assign c[0] = cin;
    genvar i;
    generate
        for (i = 0; i < N; i = i + 1) begin : fa
            assign s[i]     = a[i] ^ b[i] ^ c[i];
            if (i < N-1) begin: carry
                assign c[i + 1] = (a[i] & b[i]) | (c[i] & (a[i] ^ b[i]));
            end
        end
    endgenerate
endmodule


