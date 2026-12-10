// Tier A techmap: an out-of-range bit of a variable part-select ($shiftx) is an
// explicit x, which the formal model then makes an arbitrary value per cycle
// (setundef -anyseq), as an x in simulation and a don't-care in synthesis are.
// Without it a later optimisation folds that x to a constant (for example 0),
// and a candidate whose pin reads past the end of a vector could PASS.
(* techmap_celltype = "$shiftx" *)
module _freeze_shiftx (A, B, Y);
    parameter A_SIGNED = 0;
    parameter B_SIGNED = 0;
    parameter A_WIDTH = 1;
    parameter B_WIDTH = 1;
    parameter Y_WIDTH = 1;
    input  [A_WIDTH-1:0] A;
    input  [B_WIDTH-1:0] B;
    output [Y_WIDTH-1:0] Y;
    localparam W = B_WIDTH + 34;
    wire signed [W-1:0] b = B_SIGNED ? $signed({{34{B[B_WIDTH-1]}}, B}) : $signed({34'd0, B});
    genvar k;
    for (k = 0; k < Y_WIDTH; k = k + 1) begin : g
        wire signed [W-1:0] i = b + k;
        wire inr = i >= 0 && i < A_WIDTH;
        wire [A_WIDTH-1:0] s = A >> i[W-2:0];
        assign Y[k] = inr ? s[0] : 1'bx;
    end
endmodule
