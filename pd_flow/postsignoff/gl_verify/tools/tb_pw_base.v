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
  // gl_verify: power-up control for the scratch behavioral flop model, and X-flop counter
  integer gv_mode, gv_seed;
  initial begin
    if (!$value$plusargs("GV_MODE=%d", gv_mode)) gv_mode = 3;
    if (!$value$plusargs("GV_SEED=%d", gv_seed)) gv_seed = 1;
  end
  wire [328:0] gv_allq = {user_project.\core.spi_sck , user_project.\core.flash_open , user_project.\core.nibble[0] , user_project.\core.nibble[1] , user_project.\core.nibble[2] , user_project.\core.mac.ki[0] , user_project.\core.mac.sel[0] , user_project.\core.mac.sel[1] , user_project.\core.mac.sel[2] , user_project.\core.pos[3] , user_project.\core.pos[4] , user_project.\core.pos[5] , user_project.\core.pos[6] , user_project.\core.pos[7] , user_project.\core.pos[8] , user_project.\core.pos[9] , user_project.\core.mac.qi[0] , user_project.\core.mac.qi[1] , user_project.\core.mac.qi[2] , user_project.\core.mac.qi[3] , user_project.\core.mac.qi[4] , user_project.\core.mac.qi[5] , user_project.\core.mac.qi[6] , user_project.\core.mac.qi[7] , user_project.\core.token[0] , user_project.\core.token[1] , user_project.\core.token[2] , user_project.\core.token[3] , user_project.\core.mac.subtract , user_project.\core.score_done , user_project.\core.divider_unit.result[0] , user_project.\core.divider_unit.result[1] , user_project.\core.divider_unit.result[2] , user_project.\core.divider_unit.result[3] , user_project.\core.divider_unit.result[4] , user_project.\core.divider_unit.result[5] , user_project.\core.divider_unit.result[6] , user_project.\core.divider_unit.result[7] , user_project.\core.divider_unit.result[8] , user_project.\core.divider_unit.result[9] , user_project.\core.divider_unit.result[10] , user_project.\core.divider_unit.result[11] , user_project.\core.div_done , user_project.\core.divider_unit.next_quotient[5] , user_project.\core.divider_unit.next_quotient[6] , user_project.\core.divider_unit.next_quotient[7] , user_project.\core.divider_unit.next_quotient[8] , user_project.\core.divider_unit.next_quotient[9] , user_project.\core.divider_unit.next_quotient[10] , user_project.\core.divider_unit.next_quotient[11] , user_project.\core.divider_unit.next_quotient[12] , user_project.\core.divider_unit.next_quotient[13] , user_project.\core.divider_unit.next_quotient[14] , user_project.\core.divider_unit.next_quotient[15] , user_project.\core.divider_unit.next_quotient[16] , user_project.\core.divider_unit.next_quotient[17] , user_project.\core.divider_unit.next_quotient[18] , user_project.\core.divider_unit.next_quotient[19] , user_project.\core.divider_unit.next_quotient[20] , user_project.\core.divider_unit.next_quotient[21] , user_project.\core.divider_unit.next_quotient[22] , user_project.\core.divider_unit.quotient[22] , user_project.\core.divider_unit.next_quotient[1] , user_project.\core.divider_unit.next_quotient[2] , user_project.\core.divider_unit.next_quotient[3] , user_project.\core.divider_unit.next_quotient[4] , user_project.\core.divider_unit.remainder_value[0] , user_project.\core.divider_unit.remainder_value[1] , user_project.\core.divider_unit.remainder_value[2] , user_project.\core.divider_unit.remainder_value[3] , user_project.\core.divider_unit.remainder_value[4] , user_project.\core.divider_unit.remainder_value[5] , user_project.\core.divider_unit.remainder_value[6] , user_project.\core.divider_unit.remainder_value[7] , user_project.\core.divider_unit.remainder_value[8] , user_project.\core.divider_unit.remainder_value[9] , user_project.\core.divider_unit.remainder_value[10] , user_project.\core.divider_unit.remainder_value[11] , user_project.\core.divider_unit.step[0] , user_project.\core.divider_unit.step[1] , user_project.\core.divider_unit.step[2] , user_project.\core.divider_unit.step[3] , user_project.\core.divider_unit.step[4] , user_project.\core.divider_unit.negative , user_project.\core.divider_unit.denominator[0] , user_project.\core.divider_unit.denominator[1] , user_project.\core.divider_unit.denominator[2] , user_project.\core.divider_unit.denominator[3] , user_project.\core.divider_unit.denominator[4] , user_project.\core.divider_unit.denominator[5] , user_project.\core.divider_unit.denominator[6] , user_project.\core.divider_unit.denominator[7] , user_project.\core.divider_unit.denominator[8] , user_project.\core.divider_unit.denominator[9] , user_project.\core.divider_unit.denominator[10] , user_project.\core.divider_unit.denominator[11] , user_project.\core.exponent_unit.D[0] , user_project.\core.exponent_unit.D[1] , user_project.\core.exponent_unit.D[2] , user_project.\core.exponent_unit.D[3] , user_project.\core.exponent_unit.D[4] , user_project.\core.exponent_unit.D[5] , user_project.\core.exponent_unit.D[6] , user_project.\core.exponent_unit.D[7] , user_project.\core.exponent_unit.D[8] , user_project.\core.exponent_unit.D[9] , user_project.\core.exponent_unit.D[10] , user_project.\core.exponent_unit.D[11] , user_project.\core.exponent_unit.D[12] , user_project.\core.exponent_unit.D[13] , user_project.\core.exponent_unit.D[14] , user_project.\core.exponent_unit.D[15] , user_project.\core.exponent_unit.D[16] , user_project.\core.exponent_unit.D[17] , user_project.\core.exponent_unit.D[18] , user_project.\core.exponent_unit.D[19] , user_project.\core.exponent_unit.D[20] , user_project.\core.exponent_unit.D[21] , user_project.\core.mac.M[0] , user_project.\core.mac.M[1] , user_project.\core.mac.M[2] , user_project.\core.mac.M[3] , user_project.\core.mac.M[4] , user_project.\core.mac.M[5] , user_project.\core.mac.M[6] , user_project.\core.mac.M[7] , user_project.\core.mac.M[8] , user_project.\core.mac.M[9] , user_project.\core.mac.M[10] , user_project.\core.mac.M[11] , user_project.\core.mac.M[12] , user_project.\core.mac.M[13] , user_project.\core.mac.M[14] , user_project.\core.mac.M[15] , user_project.\core.mac.M[16] , user_project.\core.mac.M[17] , user_project.\core.mac.M[18] , user_project.\core.mac.M[19] , user_project.\core.mac.M[20] , user_project.\core.mac.M[21] , user_project.\config_chain[0] , user_project.\config_chain[1] , user_project.\config_chain[2] , user_project.\config_chain[3] , user_project.\config_chain[4] , user_project.\config_chain[5] , user_project.\config_chain[6] , user_project.\config_chain[7] , user_project.\config_chain[8] , user_project.\core.idle , user_project.\core.mac.accum_en , user_project.\core.cmd , user_project.\core.state[3] , user_project.\core.state[4] , user_project.\core.state[5] , user_project.\core.state[6] , user_project.\core.out_valid , user_project.\core.divider_unit.state[0] , user_project.\core.divider_unit.state[1] , user_project.\core.divider_unit.state[2] , user_project.\sck_sync[0] , user_project.\sck_sync[1] , user_project.\sck_sync[2] , user_project.\cs_sync[0] , user_project.\cs_sync[1] , user_project.\cs_sync[2] , user_project.\core.divider_unit.magnitude[0] , user_project.\core.divider_unit.sum_in[1] , user_project.\core.divider_unit.sum_in[2] , user_project.\core.divider_unit.sum_in[3] , user_project.\core.divider_unit.sum_in[4] , user_project.\core.divider_unit.sum_in[5] , user_project.\core.divider_unit.sum_in[6] , user_project.\core.divider_unit.sum_in[7] , user_project.\core.divider_unit.sum_in[8] , user_project.\core.divider_unit.sum_in[9] , user_project.\core.divider_unit.sum_in[10] , user_project.\core.divider_unit.sum_in[11] , user_project.\core.divider_unit.sum_in[12] , user_project.\core.divider_unit.sum_in[13] , user_project.\core.divider_unit.sum_in[14] , user_project.\core.divider_unit.sum_in[15] , user_project.\core.divider_unit.sum_in[16] , user_project.\core.divider_unit.sum_in[17] , user_project.\core.divider_unit.sum_in[18] , user_project.\core.divider_unit.sum_in[19] , user_project.\core.mac.ring[20] , user_project.\core.mac.ring[21] , user_project.\core.mac.ring[22] , user_project.\core.mac.ring[23] , user_project.\core.mac.ring[24] , user_project.\core.mac.ring[25] , user_project.\core.mac.ring[26] , user_project.\core.mac.ring[27] , user_project.\core.mac.ring[28] , user_project.\core.mac.ring[29] , user_project.\core.mac.ring[30] , user_project.\core.mac.ring[31] , user_project.\core.mac.ring[32] , user_project.\core.mac.ring[33] , user_project.\core.mac.ring[34] , user_project.\core.mac.ring[35] , user_project.\core.mac.ring[36] , user_project.\core.mac.ring[37] , user_project.\core.mac.ring[38] , user_project.\core.mac.ring[39] , user_project.\core.mac.ring[40] , user_project.\core.mac.ring[41] , user_project.\core.mac.ring[42] , user_project.\core.mac.ring[43] , user_project.\core.mac.ring[44] , user_project.\core.mac.ring[45] , user_project.\core.mac.ring[46] , user_project.\core.mac.ring[47] , user_project.\core.mac.ring[48] , user_project.\core.mac.ring[49] , user_project.\core.mac.ring[50] , user_project.\core.mac.ring[51] , user_project.\core.mac.ring[52] , user_project.\core.mac.ring[53] , user_project.\core.mac.ring[54] , user_project.\core.mac.ring[55] , user_project.\core.mac.ring[56] , user_project.\core.mac.ring[57] , user_project.\core.mac.ring[58] , user_project.\core.mac.ring[59] , user_project.\core.mac.ring[60] , user_project.\core.mac.ring[61] , user_project.\core.mac.ring[62] , user_project.\core.mac.ring[63] , user_project.\core.mac.ring[64] , user_project.\core.mac.ring[65] , user_project.\core.mac.ring[66] , user_project.\core.mac.ring[67] , user_project.\core.mac.ring[68] , user_project.\core.mac.ring[69] , user_project.\core.mac.ring[70] , user_project.\core.mac.ring[71] , user_project.\core.mac.ring[72] , user_project.\core.mac.ring[73] , user_project.\core.mac.ring[74] , user_project.\core.mac.ring[75] , user_project.\core.mac.ring[76] , user_project.\core.mac.ring[77] , user_project.\core.mac.ring[78] , user_project.\core.mac.ring[79] , user_project.\core.mac.ring[80] , user_project.\core.mac.ring[81] , user_project.\core.mac.ring[82] , user_project.\core.mac.ring[83] , user_project.\core.mac.ring[84] , user_project.\core.mac.ring[85] , user_project.\core.mac.ring[86] , user_project.\core.mac.ring[87] , user_project.\core.mac.ring[88] , user_project.\core.mac.ring[89] , user_project.\core.mac.ring[90] , user_project.\core.mac.ring[91] , user_project.\core.mac.ring[92] , user_project.\core.mac.ring[93] , user_project.\core.mac.ring[94] , user_project.\core.mac.ring[95] , user_project.\core.mac.ring[96] , user_project.\core.mac.ring[97] , user_project.\core.mac.ring[98] , user_project.\core.mac.ring[99] , user_project.\core.mac.ring[100] , user_project.\core.mac.ring[101] , user_project.\core.mac.ring[102] , user_project.\core.mac.ring[103] , user_project.\core.mac.ring[104] , user_project.\core.mac.ring[105] , user_project.\core.mac.ring[106] , user_project.\core.mac.ring[107] , user_project.\core.mac.ring[108] , user_project.\core.mac.ring[109] , user_project.\core.mac.ring[110] , user_project.\core.mac.ring[111] , user_project.\core.mac.ring[112] , user_project.\core.mac.ring[113] , user_project.\core.mac.ring[114] , user_project.\core.mac.ring[115] , user_project.\core.mac.ring[116] , user_project.\core.mac.ring[117] , user_project.\core.mac.ring[118] , user_project.\core.mac.ring[119] , user_project.\core.mac.ring[120] , user_project.\core.mac.ring[121] , user_project.\core.mac.ring[122] , user_project.\core.mac.ring[123] , user_project.\core.mac.ring[124] , user_project.\core.mac.ring[125] , user_project.\core.mac.ring[126] , user_project.\core.mac.ring[127] , user_project.\core.mac.ring[128] , user_project.\core.mac.ring[129] , user_project.\core.mac.ring[130] , user_project.\core.mac.ring[131] , user_project.\core.mac.ring[132] , user_project.\core.mac.ring[133] , user_project.\core.mac.ring[134] , user_project.\core.mac.ring[135] , user_project.\core.mac.ring[136] , user_project.\core.mac.ring[137] , user_project.\core.mac.ring[138] , user_project.\core.mac.ring[139] , user_project.\core.mac.ring[140] , user_project.\core.mac.ring[141] , user_project.\core.mac.ring[142] , user_project.\core.mac.ring[143] , user_project.\core.mac.ring[144] , user_project.\core.mac.ring[145] , user_project.\core.mac.ring[146] , user_project.\core.mac.ring[147] , user_project.\core.mac.ring[148] , user_project.\core.mac.ring[149] , user_project.\core.mac.ring[150] , user_project.\core.mac.ring[151] , user_project.\core.mac.ring[152] , user_project.\core.mac.ring[153] , user_project.\core.mac.ring[154] , user_project.\core.mac.ring[155] , user_project.\core.mac.ring[156] , user_project.\core.mac.ring[157] , user_project.\core.mac.ring[158] , user_project.\core.mac.ring[159] , user_project.\core.output_index[0] , user_project.\core.output_index[1] , user_project.\core.output_index[2] };
  function integer gv_nx(input [328:0] v); integer i; begin gv_nx = 0; for (i = 0; i < 329; i = i + 1) if (v[i] !== 1'b0 && v[i] !== 1'b1) gv_nx = gv_nx + 1; end endfunction
  initial begin #0.6 $display("GVX %0t xflops=%0d of 329 mode=%0d seed=%0d", $time, gv_nx(gv_allq), gv_mode, gv_seed); end
  always @(posedge rst_n) #0.6 $display("GVX %0t (reset release) xflops=%0d", $time, gv_nx(gv_allq));
endmodule
