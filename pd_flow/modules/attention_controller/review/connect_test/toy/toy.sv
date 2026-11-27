// positive control: a tap read through an alias (as after flatten of a submodule port, which is
// how Agent 1's ctrl_int props module reads its taps). dut.r counts 0..2, never 3.
module dut(input clk, input rst, output reg [1:0] r);
  always @(posedge clk) if (rst || r == 2'd2) r <= 0; else r <= r + 2'd1;
endmodule
module props(input clk, input [1:0] t);
  reg seen = 0; always @(posedge clk) seen <= 1;
  always @* if (seen) a_never3: assert (t != 2'd3);
endmodule
module top(input clk, input rst);
  wire [1:0] rr; dut d(.clk(clk), .rst(rst), .r(rr));
  wire [1:0] k;            // tap
  reg init = 1; always @(posedge clk) init <= 0;
  always @* if (init) assume (rst);
  props p(.clk(clk), .t(k));   // alias: after flatten p.t = k
endmodule
