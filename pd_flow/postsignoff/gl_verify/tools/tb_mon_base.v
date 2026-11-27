`define MON_BASE
`default_nettype none
`timescale 1ns / 1ps
// gl_verify: test/tb.v plus a monitor (scratch use only; test/tb.v is not changed).
// Prints every clk transition while rst_n or ena is low, the old/new clk value,
// and the synchronizer / state flops, so the reset edges each flop really gets
// can be counted. MON_UNTIL (ns) bounds the per-cycle trace after reset.
module tb ();
  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;
`ifdef GL_TEST
  wire VPWR = 1'b1;
  wire VGND = 1'b0;
`endif
  tt_um_attention_head_gf user_project (
`ifdef GL_TEST
      .VPWR(VPWR),
      .VGND(VGND),
`endif
      .ui_in  (ui_in), .uo_out (uo_out), .uio_in (uio_in), .uio_out(uio_out),
      .uio_oe (uio_oe), .ena (ena), .clk (clk), .rst_n (rst_n));

`ifdef GL_TEST
  wire [2:0] cs_s  = {user_project.\cs_sync[2] , user_project.\cs_sync[1] , user_project.\cs_sync[0] };
  wire [2:0] sck_s = {user_project.\sck_sync[2] , user_project.\sck_sync[1] , user_project.\sck_sync[0] };
`ifdef MON_BASE
  wire [3:0] st    = {user_project.\core.state[6] , user_project.\core.state[5] , user_project.\core.state[4] , user_project.\core.state[3] };
`else
  wire [2:0] st    = {user_project.\core.state[2] , user_project.\core.state[1] , user_project.\core.state[0] };
`endif
  wire       fo    = user_project.\core.flash_open ;
  wire [8:0] cfg   = {user_project.\config_chain[8] , user_project.\config_chain[7] , user_project.\config_chain[6] ,
                      user_project.\config_chain[5] , user_project.\config_chain[4] , user_project.\config_chain[3] ,
                      user_project.\config_chain[2] , user_project.\config_chain[1] , user_project.\config_chain[0] };
`else
  wire [2:0] cs_s  = user_project.cs_sync;
  wire [2:0] sck_s = user_project.sck_sync;
  wire [2:0] st    = user_project.core.state;
  wire       fo    = user_project.core.flash_open;
  wire [8:0] cfg   = user_project.config_chain;
`endif
  integer mon_until = 100;
  integer edges01 = 0, edgesx1 = 0, cs_high_edges01 = 0;
  reg prev_clk = 1'bx;
  reg in_reset = 1'b0;
  initial if ($value$plusargs("MON_UNTIL=%d", mon_until)) ;
  always @(clk) begin
    // sample just before the edge's NBA updates: values are pre-edge here
    if (rst_n !== 1'b1 || ena !== 1'b1) begin
      if (!in_reset) begin
        in_reset = 1'b1; edges01 = 0; edgesx1 = 0; cs_high_edges01 = 0;
      end
      if (clk === 1'b1 && prev_clk === 1'b0) begin
        edges01 = edges01 + 1;
        if (ui_in[2] === 1'b1) cs_high_edges01 = cs_high_edges01 + 1;
      end
      if (clk === 1'b1 && prev_clk !== 1'b0 && prev_clk !== 1'b1) edgesx1 = edgesx1 + 1;
      $display("MON %0t clk %b->%b rst_n=%b ena=%b ui[2:0]=%b cs_sync=%b sck_sync=%b state=%b fo=%b cfg=%b uio_oe=%b uio_out=%b",
               $time, prev_clk, clk, rst_n, ena, ui_in[2:0], cs_s, sck_s, st, fo, cfg, uio_oe, uio_out);
    end else if (in_reset) begin
      in_reset = 1'b0;
      $display("RESETEND %0t edges(0->1 while low)=%0d edges(x->1 while low)=%0d of which CS#-high 0->1=%0d",
               $time, edges01, edgesx1, cs_high_edges01);
    end
    if ($time < mon_until && rst_n === 1'b1)
      $display("POST %0t clk %b->%b ui[2:0]=%b cs_sync=%b sck_sync=%b state=%b fo=%b cfg=%b uio_oe=%b uio_out=%b uo=%b",
               $time, prev_clk, clk, ui_in[2:0], cs_s, sck_s, st, fo, cfg, uio_oe, uio_out, uo_out);
    prev_clk = clk;
  end
  // Same events seen one delta later (after the edge), for the flop values
  always @(posedge clk) #0.5 if ($time < mon_until)
      $display("AFTER %0t cs_sync=%b sck_sync=%b state=%b fo=%b", $time, cs_s, sck_s, st, fo);
  // X on any output pin, sampled 1 ns after each rising edge (as the cocotb checks do);
  // printed when the pattern changes. uio_out[1] is listed separately (it is don't-care while uio_oe[1] = 0).
  reg [23:0] last_pins = 24'h0;
  reg had_x = 1'b0;
  always @(posedge clk) #1 begin
    if ((^{uo_out, uio_oe, uio_out[7:2], uio_out[0], uio_out[1] & uio_oe[1]}) === 1'bx) begin
      if (!had_x || {uo_out, uio_oe, uio_out} !== last_pins)
        $display("XPIN %0t uo_out=%b uio_oe=%b uio_out=%b cs_sync=%b state=%b fo=%b", $time, uo_out, uio_oe, uio_out, cs_s, st, fo);
      had_x = 1'b1;
    end else if (had_x) begin
      $display("XPIN_CLEAR %0t", $time); had_x = 1'b0;
    end
    last_pins = {uo_out, uio_oe, uio_out};
  end
endmodule
