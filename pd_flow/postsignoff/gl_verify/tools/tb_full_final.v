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
`ifdef GL_TEST
  wire pm_idle = (st === 3'b000);
`endif
  wire pm_cs1 = cs_s[1], pm_cs2 = cs_s[2], pm_sck1 = sck_s[1], pm_sck2 = sck_s[2], pm_cont = cfg[8];
  // gl_verify protocol monitor: the assumptions of pd_flow/postsignoff/gl_test/formal/chip_proto.sv
  // checked on the simulated chip (copy "a" = this netlist), sampled 0.1 ns before each rising edge.
  //   A1  the first 3 rising edges after power-up (+PM_T0=<ns>, default 6: after the deposit) have
  //       rst_n = 0 and CS# (ui_in[2]) = 1
  //   A2  at an accepted start, >= 9 config shifts have happened since cycle 3 (f_cfg all ones)
  //   H1  at an accepted start with cont (config_chain[8]) = 1, a start was accepted since the last
  //       core reset (rst_n && ena low at an edge)
  // Needs pm_idle, pm_cs1, pm_cs2, pm_sck1, pm_sck2, pm_cont defined by the including tb.
  integer pm_cyc = -1, pm_accepts = 0, pm_cont_accepts = 0, pm_a1_bad = 0, pm_a2_bad = 0, pm_h1_bad = 0, pm_x = 0;
  reg [8:0] pm_fcfg = 9'd0;
  reg pm_frun = 1'b0;
  real pm_t0 = 6.0;
  initial if (!$value$plusargs("PM_T0=%f", pm_t0)) pm_t0 = 6.0;
  wire pm_crst_n = rst_n && ena;
  wire pm_cs_rise = pm_cs1 && !pm_cs2;
  wire pm_shift = pm_sck1 && !pm_sck2 && !pm_cs1 && pm_idle;
  wire pm_accept = pm_crst_n && pm_idle && pm_cs_rise;
  always @(negedge clk) begin
    #4.9;
    if ($realtime > pm_t0) begin
      pm_cyc = pm_cyc + 1;
      if (pm_cyc < 3) begin
        if (rst_n !== 1'b0 || ui_in[2] !== 1'b1) begin
          pm_a1_bad = pm_a1_bad + 1; $display("PM_A1_VIOLATION %0t cyc %0d rst_n=%b cs=%b", $realtime, pm_cyc, rst_n, ui_in[2]);
        end
      end
      if ((^{pm_accept, pm_shift, pm_cont}) === 1'bx) begin
        pm_x = pm_x + 1; if (pm_x < 5) $display("PM_X %0t accept=%b shift=%b cont=%b", $realtime, pm_accept, pm_shift, pm_cont);
      end
      if (pm_accept === 1'b1) begin
        pm_accepts = pm_accepts + 1;
        if (!(&pm_fcfg)) begin pm_a2_bad = pm_a2_bad + 1; $display("PM_A2_VIOLATION %0t fcfg=%b", $realtime, pm_fcfg); end
        if (pm_cont === 1'b1) begin
          pm_cont_accepts = pm_cont_accepts + 1;
          if (!pm_frun) begin pm_h1_bad = pm_h1_bad + 1; $display("PM_H1_VIOLATION %0t cont start without a run since the last reset", $realtime); end
        end
      end
      // next-state of the observers (as chip_proto.sv)
      if (pm_cyc < 3) pm_fcfg = 9'd0;
      else if (pm_shift === 1'b1) pm_fcfg = {pm_fcfg[7:0], 1'b1};
      if (pm_crst_n !== 1'b1) pm_frun = 1'b0;
      else if (pm_accept === 1'b1) pm_frun = 1'b1;
    end
  end
  final $display("PMFINAL cycles=%0d accepts=%0d cont_accepts=%0d A1_bad=%0d A2_bad=%0d H1_bad=%0d X_samples=%0d",
                 pm_cyc + 1, pm_accepts, pm_cont_accepts, pm_a1_bad, pm_a2_bad, pm_h1_bad, pm_x);
  // gl_verify readback: every flop must act as a D flop from the power-up state
  wire [313:0] rb_d = {user_project._0039_, user_project._0040_, user_project._0041_, user_project._0042_, user_project._0043_, user_project._0044_, user_project._0045_, user_project._0046_, user_project._0047_, user_project._0048_, user_project._0049_, user_project._0050_, user_project._0051_, user_project._0052_, user_project._0053_, user_project._0054_, user_project._0055_, user_project._0056_, user_project._0057_, user_project._0058_, user_project._0059_, user_project._0060_, user_project._0061_, user_project._0062_, user_project._0063_, user_project._0064_, user_project._0065_, user_project._0066_, user_project._0067_, user_project._0068_, user_project._0069_, user_project._0070_, user_project._0071_, user_project._0072_, user_project._0073_, user_project._0074_, user_project._0075_, user_project._0076_, user_project._0077_, user_project._0078_, user_project._0079_, user_project._0080_, user_project._0081_, user_project._0082_, user_project._0083_, user_project._0084_, user_project._0085_, user_project._0086_, user_project._0087_, user_project._0088_, user_project._0089_, user_project._0090_, user_project._0091_, user_project._0092_, user_project._0093_, user_project._0094_, user_project._0095_, user_project._0096_, user_project._0097_, user_project._0098_, user_project._0099_, user_project._0100_, user_project._0101_, user_project._0102_, user_project._0103_, user_project._0104_, user_project._0105_, user_project._0106_, user_project._0107_, user_project._0108_, user_project._0109_, user_project._0110_, user_project._0111_, user_project._0112_, user_project._0113_, user_project._0114_, user_project._0115_, user_project._0116_, user_project._0117_, user_project._0118_, user_project._0119_, user_project._0120_, user_project._0121_, user_project._0122_, user_project._0123_, user_project._0124_, user_project._0125_, user_project._0126_, user_project._0127_, user_project._0128_, user_project._0129_, user_project._0130_, user_project._0131_, user_project._0132_, user_project._0133_, user_project._0134_, user_project._0135_, user_project._0136_, user_project._0137_, user_project._0138_, user_project._0139_, user_project._0140_, user_project._0141_, user_project._0142_, user_project._0143_, user_project._0144_, user_project._0145_, user_project._0146_, user_project._0147_, user_project._0148_, user_project._0149_, user_project._0150_, user_project._0151_, user_project._0152_, user_project._0153_, user_project._0154_, user_project._0155_, user_project._0156_, user_project._0157_, user_project._0158_, user_project._0159_, user_project._0160_, user_project._0161_, user_project._0162_, user_project._0163_, user_project.ui_in[0], user_project.\sck_sync[0] , user_project.\sck_sync[1] , user_project.ui_in[2], user_project.\cs_sync[0] , user_project.\cs_sync[1] , user_project._0000_, user_project._0010_, user_project._0011_, user_project._0012_, user_project._0013_, user_project._0014_, user_project._0015_, user_project._0016_, user_project._0017_, user_project._0018_, user_project._0001_, user_project._0002_, user_project._0003_, user_project._0004_, user_project._0005_, user_project._0006_, user_project._0007_, user_project._0008_, user_project._0009_, user_project.\core.mac.ring[20] , user_project.\core.mac.ring[21] , user_project.\core.mac.ring[22] , user_project.\core.mac.ring[23] , user_project.\core.mac.ring[24] , user_project.\core.mac.ring[25] , user_project.\core.mac.ring[26] , user_project.\core.mac.ring[27] , user_project.\core.mac.ring[28] , user_project.\core.mac.ring[29] , user_project.\core.mac.ring[30] , user_project.\core.mac.ring[31] , user_project.\core.mac.ring[32] , user_project.\core.mac.ring[33] , user_project.\core.mac.ring[34] , user_project.\core.mac.ring[35] , user_project.\core.mac.ring[36] , user_project.\core.mac.ring[37] , user_project.\core.mac.ring[38] , user_project.\core.mac.ring[39] , user_project.\core.mac.ring[40] , user_project.\core.mac.ring[41] , user_project.\core.mac.ring[42] , user_project.\core.mac.ring[43] , user_project.\core.mac.ring[44] , user_project.\core.mac.ring[45] , user_project.\core.mac.ring[46] , user_project.\core.mac.ring[47] , user_project.\core.mac.ring[48] , user_project.\core.mac.ring[49] , user_project.\core.mac.ring[50] , user_project.\core.mac.ring[51] , user_project.\core.mac.ring[52] , user_project.\core.mac.ring[53] , user_project.\core.mac.ring[54] , user_project.\core.mac.ring[55] , user_project.\core.mac.ring[56] , user_project.\core.mac.ring[57] , user_project.\core.mac.ring[58] , user_project.\core.mac.ring[59] , user_project.\core.mac.ring[60] , user_project.\core.mac.ring[61] , user_project.\core.mac.ring[62] , user_project.\core.mac.ring[63] , user_project.\core.mac.ring[64] , user_project.\core.mac.ring[65] , user_project.\core.mac.ring[66] , user_project.\core.mac.ring[67] , user_project.\core.mac.ring[68] , user_project.\core.mac.ring[69] , user_project.\core.mac.ring[70] , user_project.\core.mac.ring[71] , user_project.\core.mac.ring[72] , user_project.\core.mac.ring[73] , user_project.\core.mac.ring[74] , user_project.\core.mac.ring[75] , user_project.\core.mac.ring[76] , user_project.\core.mac.ring[77] , user_project.\core.mac.ring[78] , user_project.\core.mac.ring[79] , user_project.\core.mac.ring[80] , user_project.\core.mac.ring[81] , user_project.\core.mac.ring[82] , user_project.\core.mac.ring[83] , user_project.\core.mac.ring[84] , user_project.\core.mac.ring[85] , user_project.\core.mac.ring[86] , user_project.\core.mac.ring[87] , user_project.\core.mac.ring[88] , user_project.\core.mac.ring[89] , user_project.\core.mac.ring[90] , user_project.\core.mac.ring[91] , user_project.\core.mac.ring[92] , user_project.\core.mac.ring[93] , user_project.\core.mac.ring[94] , user_project.\core.mac.ring[95] , user_project.\core.mac.ring[96] , user_project.\core.mac.ring[97] , user_project.\core.mac.ring[98] , user_project.\core.mac.ring[99] , user_project.\core.mac.ring[100] , user_project.\core.mac.ring[101] , user_project.\core.mac.ring[102] , user_project.\core.mac.ring[103] , user_project.\core.mac.ring[104] , user_project.\core.mac.ring[105] , user_project.\core.mac.ring[106] , user_project.\core.mac.ring[107] , user_project.\core.mac.ring[108] , user_project.\core.mac.ring[109] , user_project.\core.mac.ring[110] , user_project.\core.mac.ring[111] , user_project.\core.mac.ring[112] , user_project.\core.mac.ring[113] , user_project.\core.mac.ring[114] , user_project.\core.mac.ring[115] , user_project.\core.mac.ring[116] , user_project.\core.mac.ring[117] , user_project.\core.mac.ring[118] , user_project.\core.mac.ring[119] , user_project.\core.mac.ring[120] , user_project.\core.mac.ring[121] , user_project.\core.mac.ring[122] , user_project.\core.mac.ring[123] , user_project.\core.mac.ring[124] , user_project.\core.mac.ring[125] , user_project.\core.mac.ring[126] , user_project.\core.mac.ring[127] , user_project.\core.mac.ring[128] , user_project.\core.mac.ring[129] , user_project.\core.mac.ring[130] , user_project.\core.mac.ring[131] , user_project.\core.mac.ring[132] , user_project.\core.mac.ring[133] , user_project.\core.mac.ring[134] , user_project.\core.mac.ring[135] , user_project.\core.mac.ring[136] , user_project.\core.mac.ring[137] , user_project.\core.mac.ring[138] , user_project.\core.mac.ring[139] , user_project.\core.mac.ring[140] , user_project.\core.mac.ring[141] , user_project.\core.mac.ring[142] , user_project.\core.mac.ring[143] , user_project.\core.mac.ring[144] , user_project.\core.mac.ring[145] , user_project.\core.mac.ring[146] , user_project.\core.mac.ring[147] , user_project.\core.mac.ring[148] , user_project.\core.mac.ring[149] , user_project.\core.mac.ring[150] , user_project.\core.mac.ring[151] , user_project.\core.mac.ring[152] , user_project.\core.mac.ring[153] , user_project.\core.mac.ring[154] , user_project.\core.mac.ring[155] , user_project.\core.mac.ring[156] , user_project.\core.mac.ring[157] , user_project.\core.mac.ring[158] , user_project.\core.mac.ring[159] , user_project._0019_, user_project._0020_, user_project._0021_, user_project._0022_, user_project._0023_, user_project._0024_, user_project._0025_, user_project._0026_, user_project._0027_, user_project._0028_, user_project._0029_, user_project._0030_, user_project._0031_, user_project._0032_, user_project._0033_, user_project._0034_, user_project._0035_, user_project._0036_, user_project._0037_, user_project._0038_, user_project._0164_, user_project._0165_, user_project._0166_, user_project._0167_};
  wire [313:0] rb_q = {user_project.\core.flash_open , user_project.\core.nibble[0] , user_project.\core.nibble[1] , user_project.\core.nibble[2] , user_project.\core.mac.ki[0] , user_project.\core.mac.sel[0] , user_project.\core.mac.sel[1] , user_project.\core.mac.sel[2] , user_project.\core.pos[3] , user_project.\core.pos[4] , user_project.\core.pos[5] , user_project.\core.pos[6] , user_project.\core.pos[7] , user_project.\core.pos[8] , user_project.\core.pos[9] , user_project.\core.mac.qi[0] , user_project.\core.mac.qi[1] , user_project.\core.mac.qi[2] , user_project.\core.mac.qi[3] , user_project.\core.mac.qi[4] , user_project.\core.mac.qi[5] , user_project.\core.mac.qi[6] , user_project.\core.mac.qi[7] , user_project.\core.output_index[0] , user_project.\core.output_index[1] , user_project.\core.output_index[2] , user_project.\core.token[3] , user_project.\core.mac.subtract , user_project.\core.score_done , user_project.\core.divider_unit.result[0] , user_project.\core.divider_unit.result[1] , user_project.\core.divider_unit.result[2] , user_project.\core.divider_unit.result[3] , user_project.\core.divider_unit.result[4] , user_project.\core.divider_unit.result[5] , user_project.\core.divider_unit.result[6] , user_project.\core.divider_unit.result[7] , user_project.\core.divider_unit.result[8] , user_project.\core.divider_unit.result[9] , user_project.\core.divider_unit.result[10] , user_project.\core.divider_unit.result[11] , user_project.\core.div_done , user_project.\core.divider_unit.step[0] , user_project.\core.divider_unit.step[1] , user_project.\core.divider_unit.step[2] , user_project.\core.divider_unit.step[3] , user_project.\core.divider_unit.step[4] , user_project.\core.divider_unit.remainder_value[0] , user_project.\core.divider_unit.remainder_value[1] , user_project.\core.divider_unit.remainder_value[2] , user_project.\core.divider_unit.remainder_value[3] , user_project.\core.divider_unit.remainder_value[4] , user_project.\core.divider_unit.remainder_value[5] , user_project.\core.divider_unit.remainder_value[6] , user_project.\core.divider_unit.remainder_value[7] , user_project.\core.divider_unit.remainder_value[8] , user_project.\core.divider_unit.remainder_value[9] , user_project.\core.divider_unit.remainder_value[10] , user_project.\core.divider_unit.remainder_value[11] , user_project.\core.divider_unit.negative , user_project.\core.divider_unit.denominator[0] , user_project.\core.divider_unit.denominator[1] , user_project.\core.divider_unit.denominator[2] , user_project.\core.divider_unit.denominator[3] , user_project.\core.divider_unit.denominator[4] , user_project.\core.divider_unit.denominator[5] , user_project.\core.divider_unit.denominator[6] , user_project.\core.divider_unit.denominator[7] , user_project.\core.divider_unit.denominator[8] , user_project.\core.divider_unit.denominator[9] , user_project.\core.divider_unit.denominator[10] , user_project.\core.divider_unit.denominator[11] , user_project.\core.exponent_unit.D[0] , user_project.\core.exponent_unit.D[1] , user_project.\core.exponent_unit.D[2] , user_project.\core.exponent_unit.D[3] , user_project.\core.exponent_unit.D[4] , user_project.\core.exponent_unit.D[5] , user_project.\core.exponent_unit.D[6] , user_project.\core.exponent_unit.D[7] , user_project.\core.exponent_unit.D[8] , user_project.\core.exponent_unit.D[9] , user_project.\core.exponent_unit.D[10] , user_project.\core.exponent_unit.D[11] , user_project.\core.exponent_unit.D[12] , user_project.\core.exponent_unit.D[13] , user_project.\core.exponent_unit.D[14] , user_project.\core.exponent_unit.D[15] , user_project.\core.exponent_unit.D[16] , user_project.\core.exponent_unit.D[17] , user_project.\core.exponent_unit.D[18] , user_project.\core.exponent_unit.D[19] , user_project.\core.exponent_unit.D[20] , user_project.\core.exponent_unit.D[21] , user_project.\core.mac.M[0] , user_project.\core.mac.M[1] , user_project.\core.mac.M[2] , user_project.\core.mac.M[3] , user_project.\core.mac.M[4] , user_project.\core.mac.M[5] , user_project.\core.mac.M[6] , user_project.\core.mac.M[7] , user_project.\core.mac.M[8] , user_project.\core.mac.M[9] , user_project.\core.mac.M[10] , user_project.\core.mac.M[11] , user_project.\core.mac.M[12] , user_project.\core.mac.M[13] , user_project.\core.mac.M[14] , user_project.\core.mac.M[15] , user_project.\core.mac.M[16] , user_project.\core.mac.M[17] , user_project.\core.mac.M[18] , user_project.\core.mac.M[19] , user_project.\core.mac.M[20] , user_project.\core.mac.M[21] , user_project.\config_chain[0] , user_project.\config_chain[1] , user_project.\config_chain[2] , user_project.\config_chain[3] , user_project.\config_chain[4] , user_project.\config_chain[5] , user_project.\config_chain[6] , user_project.\config_chain[7] , user_project.\config_chain[8] , user_project.\sck_sync[0] , user_project.\sck_sync[1] , user_project.\sck_sync[2] , user_project.\cs_sync[0] , user_project.\cs_sync[1] , user_project.\cs_sync[2] , user_project.\core.divider_unit.dq[0] , user_project.\core.divider_unit.dq[1] , user_project.\core.divider_unit.dq[2] , user_project.\core.divider_unit.dq[3] , user_project.\core.divider_unit.dq[4] , user_project.\core.divider_unit.dq[5] , user_project.\core.divider_unit.dq[6] , user_project.\core.divider_unit.dq[7] , user_project.\core.divider_unit.dq[8] , user_project.\core.divider_unit.dq[9] , user_project.\core.divider_unit.dq[10] , user_project.\core.divider_unit.dq[11] , user_project.\core.divider_unit.dq[12] , user_project.\core.divider_unit.dq[13] , user_project.\core.divider_unit.dq[14] , user_project.\core.divider_unit.dq[15] , user_project.\core.divider_unit.dq[16] , user_project.\core.divider_unit.dq[17] , user_project.\core.divider_unit.dq[18] , user_project.\core.divider_unit.magnitude[0] , user_project.\core.divider_unit.sum_in[1] , user_project.\core.divider_unit.sum_in[2] , user_project.\core.divider_unit.sum_in[3] , user_project.\core.divider_unit.sum_in[4] , user_project.\core.divider_unit.sum_in[5] , user_project.\core.divider_unit.sum_in[6] , user_project.\core.divider_unit.sum_in[7] , user_project.\core.divider_unit.sum_in[8] , user_project.\core.divider_unit.sum_in[9] , user_project.\core.divider_unit.sum_in[10] , user_project.\core.divider_unit.sum_in[11] , user_project.\core.divider_unit.sum_in[12] , user_project.\core.divider_unit.sum_in[13] , user_project.\core.divider_unit.sum_in[14] , user_project.\core.divider_unit.sum_in[15] , user_project.\core.divider_unit.sum_in[16] , user_project.\core.divider_unit.sum_in[17] , user_project.\core.divider_unit.sum_in[18] , user_project.\core.divider_unit.sum_in[19] , user_project.\core.mac.ring[20] , user_project.\core.mac.ring[21] , user_project.\core.mac.ring[22] , user_project.\core.mac.ring[23] , user_project.\core.mac.ring[24] , user_project.\core.mac.ring[25] , user_project.\core.mac.ring[26] , user_project.\core.mac.ring[27] , user_project.\core.mac.ring[28] , user_project.\core.mac.ring[29] , user_project.\core.mac.ring[30] , user_project.\core.mac.ring[31] , user_project.\core.mac.ring[32] , user_project.\core.mac.ring[33] , user_project.\core.mac.ring[34] , user_project.\core.mac.ring[35] , user_project.\core.mac.ring[36] , user_project.\core.mac.ring[37] , user_project.\core.mac.ring[38] , user_project.\core.mac.ring[39] , user_project.\core.mac.ring[40] , user_project.\core.mac.ring[41] , user_project.\core.mac.ring[42] , user_project.\core.mac.ring[43] , user_project.\core.mac.ring[44] , user_project.\core.mac.ring[45] , user_project.\core.mac.ring[46] , user_project.\core.mac.ring[47] , user_project.\core.mac.ring[48] , user_project.\core.mac.ring[49] , user_project.\core.mac.ring[50] , user_project.\core.mac.ring[51] , user_project.\core.mac.ring[52] , user_project.\core.mac.ring[53] , user_project.\core.mac.ring[54] , user_project.\core.mac.ring[55] , user_project.\core.mac.ring[56] , user_project.\core.mac.ring[57] , user_project.\core.mac.ring[58] , user_project.\core.mac.ring[59] , user_project.\core.mac.ring[60] , user_project.\core.mac.ring[61] , user_project.\core.mac.ring[62] , user_project.\core.mac.ring[63] , user_project.\core.mac.ring[64] , user_project.\core.mac.ring[65] , user_project.\core.mac.ring[66] , user_project.\core.mac.ring[67] , user_project.\core.mac.ring[68] , user_project.\core.mac.ring[69] , user_project.\core.mac.ring[70] , user_project.\core.mac.ring[71] , user_project.\core.mac.ring[72] , user_project.\core.mac.ring[73] , user_project.\core.mac.ring[74] , user_project.\core.mac.ring[75] , user_project.\core.mac.ring[76] , user_project.\core.mac.ring[77] , user_project.\core.mac.ring[78] , user_project.\core.mac.ring[79] , user_project.\core.mac.ring[80] , user_project.\core.mac.ring[81] , user_project.\core.mac.ring[82] , user_project.\core.mac.ring[83] , user_project.\core.mac.ring[84] , user_project.\core.mac.ring[85] , user_project.\core.mac.ring[86] , user_project.\core.mac.ring[87] , user_project.\core.mac.ring[88] , user_project.\core.mac.ring[89] , user_project.\core.mac.ring[90] , user_project.\core.mac.ring[91] , user_project.\core.mac.ring[92] , user_project.\core.mac.ring[93] , user_project.\core.mac.ring[94] , user_project.\core.mac.ring[95] , user_project.\core.mac.ring[96] , user_project.\core.mac.ring[97] , user_project.\core.mac.ring[98] , user_project.\core.mac.ring[99] , user_project.\core.mac.ring[100] , user_project.\core.mac.ring[101] , user_project.\core.mac.ring[102] , user_project.\core.mac.ring[103] , user_project.\core.mac.ring[104] , user_project.\core.mac.ring[105] , user_project.\core.mac.ring[106] , user_project.\core.mac.ring[107] , user_project.\core.mac.ring[108] , user_project.\core.mac.ring[109] , user_project.\core.mac.ring[110] , user_project.\core.mac.ring[111] , user_project.\core.mac.ring[112] , user_project.\core.mac.ring[113] , user_project.\core.mac.ring[114] , user_project.\core.mac.ring[115] , user_project.\core.mac.ring[116] , user_project.\core.mac.ring[117] , user_project.\core.mac.ring[118] , user_project.\core.mac.ring[119] , user_project.\core.mac.ring[120] , user_project.\core.mac.ring[121] , user_project.\core.mac.ring[122] , user_project.\core.mac.ring[123] , user_project.\core.mac.ring[124] , user_project.\core.mac.ring[125] , user_project.\core.mac.ring[126] , user_project.\core.mac.ring[127] , user_project.\core.mac.ring[128] , user_project.\core.mac.ring[129] , user_project.\core.mac.ring[130] , user_project.\core.mac.ring[131] , user_project.\core.mac.ring[132] , user_project.\core.mac.ring[133] , user_project.\core.mac.ring[134] , user_project.\core.mac.ring[135] , user_project.\core.mac.ring[136] , user_project.\core.mac.ring[137] , user_project.\core.mac.ring[138] , user_project.\core.mac.ring[139] , user_project.\core.mac.ring[140] , user_project.\core.mac.ring[141] , user_project.\core.mac.ring[142] , user_project.\core.mac.ring[143] , user_project.\core.mac.ring[144] , user_project.\core.mac.ring[145] , user_project.\core.mac.ring[146] , user_project.\core.mac.ring[147] , user_project.\core.mac.ring[148] , user_project.\core.mac.ring[149] , user_project.\core.mac.ring[150] , user_project.\core.mac.ring[151] , user_project.\core.mac.ring[152] , user_project.\core.mac.ring[153] , user_project.\core.mac.ring[154] , user_project.\core.mac.ring[155] , user_project.\core.mac.ring[156] , user_project.\core.mac.ring[157] , user_project.\core.mac.ring[158] , user_project.\core.mac.ring[159] , user_project.\core.spi_sck , user_project.\core.state[0] , user_project.\core.state[1] , user_project.\core.state[2] };
  wire [313:0] rb_iq = {user_project._1942_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1943_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1944_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1945_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1946_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1947_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1948_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1949_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1950_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1951_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1952_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1953_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1954_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1955_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1956_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1957_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1958_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1959_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1960_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1961_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1962_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1963_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1964_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1965_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1966_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1967_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1968_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1969_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1970_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1971_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1972_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1973_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1974_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1975_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1976_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1977_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1978_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1979_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1980_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1981_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1982_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1983_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1984_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1985_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1986_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1987_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1988_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1989_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1990_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1991_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1992_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1993_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1994_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1995_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1996_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1997_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1998_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._1999_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2000_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2001_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2002_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2003_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2004_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2005_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2006_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2007_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2008_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2009_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2010_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2011_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2012_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2013_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2014_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2015_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2016_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2017_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2018_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2019_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2020_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2021_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2022_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2023_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2024_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2025_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2026_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2027_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2028_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2029_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2030_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2031_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2032_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2033_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2034_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2035_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2036_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2037_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2038_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2039_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2040_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2041_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2042_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2043_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2044_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2045_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2046_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2047_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2048_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2049_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2050_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2051_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2052_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2053_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2054_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2055_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2056_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2057_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2058_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2059_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2060_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2061_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2062_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2063_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2064_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2065_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2066_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2067_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2068_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2069_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2070_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2071_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2072_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2073_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2074_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2075_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2076_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2077_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2078_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2079_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2080_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2081_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2082_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2083_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2084_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2085_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2086_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2087_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2088_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2089_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2090_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2091_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2092_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2093_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2094_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2095_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2096_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2097_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2098_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2099_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2100_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2101_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2102_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2103_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2104_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2105_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2106_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2107_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2108_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2109_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2110_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2111_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2112_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2113_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2114_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2115_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2116_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2117_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2118_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2119_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2120_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2121_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2122_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2123_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2124_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2125_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2126_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2127_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2128_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2129_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2130_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2131_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2132_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2133_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2134_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2135_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2136_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2137_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2138_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2139_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2140_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2141_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2142_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2143_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2144_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2145_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2146_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2147_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2148_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2149_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2150_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2151_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2152_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2153_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2154_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2155_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2156_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2157_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2158_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2159_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2160_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2161_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2162_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2163_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2164_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2165_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2166_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2167_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2168_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2169_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2170_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2171_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2172_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2173_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2174_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2175_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2176_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2177_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2178_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2179_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2180_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2181_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2182_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2183_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2184_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2185_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2186_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2187_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2188_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2189_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2190_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2191_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2192_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2193_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2194_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2195_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2196_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2197_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2198_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2199_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2200_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2201_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2202_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2203_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2204_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2205_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2206_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2207_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2208_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2209_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2210_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2211_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2212_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2213_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2214_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2215_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2216_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2217_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2218_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2219_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2220_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2221_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2222_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2223_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2224_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2225_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2226_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2227_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2228_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2229_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2230_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2231_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2232_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2233_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2234_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2235_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2236_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2237_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2238_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2239_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2240_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2241_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2242_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2243_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2244_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2245_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2246_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2247_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2248_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2249_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2250_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2251_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2252_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2253_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2254_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1, user_project._2255_.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1};
  reg [313:0] rb_dpre, rb_qpre;
  reg [8*64-1:0] rb_name [0:313];
  integer rb_edges = 6, rb_n = 0, rb_i, rb_mis, rb_xq, rb_xd, rb_shown, rb_tot_mis = 0;
  real rb_at = 5.9;
  initial begin
    if (!$value$plusargs("RB_EDGES=%d", rb_edges)) rb_edges = 6;
    if (!$value$plusargs("RB_AT=%f", rb_at)) rb_at = 5.9;
    rb_name[313] = "_1942_:core.flash_open";
    rb_name[312] = "_1943_:core.nibble[0]";
    rb_name[311] = "_1944_:core.nibble[1]";
    rb_name[310] = "_1945_:core.nibble[2]";
    rb_name[309] = "_1946_:core.mac.ki[0]";
    rb_name[308] = "_1947_:core.mac.sel[0]";
    rb_name[307] = "_1948_:core.mac.sel[1]";
    rb_name[306] = "_1949_:core.mac.sel[2]";
    rb_name[305] = "_1950_:core.pos[3]";
    rb_name[304] = "_1951_:core.pos[4]";
    rb_name[303] = "_1952_:core.pos[5]";
    rb_name[302] = "_1953_:core.pos[6]";
    rb_name[301] = "_1954_:core.pos[7]";
    rb_name[300] = "_1955_:core.pos[8]";
    rb_name[299] = "_1956_:core.pos[9]";
    rb_name[298] = "_1957_:core.mac.qi[0]";
    rb_name[297] = "_1958_:core.mac.qi[1]";
    rb_name[296] = "_1959_:core.mac.qi[2]";
    rb_name[295] = "_1960_:core.mac.qi[3]";
    rb_name[294] = "_1961_:core.mac.qi[4]";
    rb_name[293] = "_1962_:core.mac.qi[5]";
    rb_name[292] = "_1963_:core.mac.qi[6]";
    rb_name[291] = "_1964_:core.mac.qi[7]";
    rb_name[290] = "_1965_:core.output_index[0]";
    rb_name[289] = "_1966_:core.output_index[1]";
    rb_name[288] = "_1967_:core.output_index[2]";
    rb_name[287] = "_1968_:core.token[3]";
    rb_name[286] = "_1969_:core.mac.subtract";
    rb_name[285] = "_1970_:core.score_done";
    rb_name[284] = "_1971_:core.divider_unit.result[0]";
    rb_name[283] = "_1972_:core.divider_unit.result[1]";
    rb_name[282] = "_1973_:core.divider_unit.result[2]";
    rb_name[281] = "_1974_:core.divider_unit.result[3]";
    rb_name[280] = "_1975_:core.divider_unit.result[4]";
    rb_name[279] = "_1976_:core.divider_unit.result[5]";
    rb_name[278] = "_1977_:core.divider_unit.result[6]";
    rb_name[277] = "_1978_:core.divider_unit.result[7]";
    rb_name[276] = "_1979_:core.divider_unit.result[8]";
    rb_name[275] = "_1980_:core.divider_unit.result[9]";
    rb_name[274] = "_1981_:core.divider_unit.result[10]";
    rb_name[273] = "_1982_:core.divider_unit.result[11]";
    rb_name[272] = "_1983_:core.div_done";
    rb_name[271] = "_1984_:core.divider_unit.step[0]";
    rb_name[270] = "_1985_:core.divider_unit.step[1]";
    rb_name[269] = "_1986_:core.divider_unit.step[2]";
    rb_name[268] = "_1987_:core.divider_unit.step[3]";
    rb_name[267] = "_1988_:core.divider_unit.step[4]";
    rb_name[266] = "_1989_:core.divider_unit.remainder_value[0]";
    rb_name[265] = "_1990_:core.divider_unit.remainder_value[1]";
    rb_name[264] = "_1991_:core.divider_unit.remainder_value[2]";
    rb_name[263] = "_1992_:core.divider_unit.remainder_value[3]";
    rb_name[262] = "_1993_:core.divider_unit.remainder_value[4]";
    rb_name[261] = "_1994_:core.divider_unit.remainder_value[5]";
    rb_name[260] = "_1995_:core.divider_unit.remainder_value[6]";
    rb_name[259] = "_1996_:core.divider_unit.remainder_value[7]";
    rb_name[258] = "_1997_:core.divider_unit.remainder_value[8]";
    rb_name[257] = "_1998_:core.divider_unit.remainder_value[9]";
    rb_name[256] = "_1999_:core.divider_unit.remainder_value[10]";
    rb_name[255] = "_2000_:core.divider_unit.remainder_value[11]";
    rb_name[254] = "_2001_:core.divider_unit.negative";
    rb_name[253] = "_2002_:core.divider_unit.denominator[0]";
    rb_name[252] = "_2003_:core.divider_unit.denominator[1]";
    rb_name[251] = "_2004_:core.divider_unit.denominator[2]";
    rb_name[250] = "_2005_:core.divider_unit.denominator[3]";
    rb_name[249] = "_2006_:core.divider_unit.denominator[4]";
    rb_name[248] = "_2007_:core.divider_unit.denominator[5]";
    rb_name[247] = "_2008_:core.divider_unit.denominator[6]";
    rb_name[246] = "_2009_:core.divider_unit.denominator[7]";
    rb_name[245] = "_2010_:core.divider_unit.denominator[8]";
    rb_name[244] = "_2011_:core.divider_unit.denominator[9]";
    rb_name[243] = "_2012_:core.divider_unit.denominator[10]";
    rb_name[242] = "_2013_:core.divider_unit.denominator[11]";
    rb_name[241] = "_2014_:core.exponent_unit.D[0]";
    rb_name[240] = "_2015_:core.exponent_unit.D[1]";
    rb_name[239] = "_2016_:core.exponent_unit.D[2]";
    rb_name[238] = "_2017_:core.exponent_unit.D[3]";
    rb_name[237] = "_2018_:core.exponent_unit.D[4]";
    rb_name[236] = "_2019_:core.exponent_unit.D[5]";
    rb_name[235] = "_2020_:core.exponent_unit.D[6]";
    rb_name[234] = "_2021_:core.exponent_unit.D[7]";
    rb_name[233] = "_2022_:core.exponent_unit.D[8]";
    rb_name[232] = "_2023_:core.exponent_unit.D[9]";
    rb_name[231] = "_2024_:core.exponent_unit.D[10]";
    rb_name[230] = "_2025_:core.exponent_unit.D[11]";
    rb_name[229] = "_2026_:core.exponent_unit.D[12]";
    rb_name[228] = "_2027_:core.exponent_unit.D[13]";
    rb_name[227] = "_2028_:core.exponent_unit.D[14]";
    rb_name[226] = "_2029_:core.exponent_unit.D[15]";
    rb_name[225] = "_2030_:core.exponent_unit.D[16]";
    rb_name[224] = "_2031_:core.exponent_unit.D[17]";
    rb_name[223] = "_2032_:core.exponent_unit.D[18]";
    rb_name[222] = "_2033_:core.exponent_unit.D[19]";
    rb_name[221] = "_2034_:core.exponent_unit.D[20]";
    rb_name[220] = "_2035_:core.exponent_unit.D[21]";
    rb_name[219] = "_2036_:core.mac.M[0]";
    rb_name[218] = "_2037_:core.mac.M[1]";
    rb_name[217] = "_2038_:core.mac.M[2]";
    rb_name[216] = "_2039_:core.mac.M[3]";
    rb_name[215] = "_2040_:core.mac.M[4]";
    rb_name[214] = "_2041_:core.mac.M[5]";
    rb_name[213] = "_2042_:core.mac.M[6]";
    rb_name[212] = "_2043_:core.mac.M[7]";
    rb_name[211] = "_2044_:core.mac.M[8]";
    rb_name[210] = "_2045_:core.mac.M[9]";
    rb_name[209] = "_2046_:core.mac.M[10]";
    rb_name[208] = "_2047_:core.mac.M[11]";
    rb_name[207] = "_2048_:core.mac.M[12]";
    rb_name[206] = "_2049_:core.mac.M[13]";
    rb_name[205] = "_2050_:core.mac.M[14]";
    rb_name[204] = "_2051_:core.mac.M[15]";
    rb_name[203] = "_2052_:core.mac.M[16]";
    rb_name[202] = "_2053_:core.mac.M[17]";
    rb_name[201] = "_2054_:core.mac.M[18]";
    rb_name[200] = "_2055_:core.mac.M[19]";
    rb_name[199] = "_2056_:core.mac.M[20]";
    rb_name[198] = "_2057_:core.mac.M[21]";
    rb_name[197] = "_2058_:config_chain[0]";
    rb_name[196] = "_2059_:config_chain[1]";
    rb_name[195] = "_2060_:config_chain[2]";
    rb_name[194] = "_2061_:config_chain[3]";
    rb_name[193] = "_2062_:config_chain[4]";
    rb_name[192] = "_2063_:config_chain[5]";
    rb_name[191] = "_2064_:config_chain[6]";
    rb_name[190] = "_2065_:config_chain[7]";
    rb_name[189] = "_2066_:config_chain[8]";
    rb_name[188] = "_2067_:sck_sync[0]";
    rb_name[187] = "_2068_:sck_sync[1]";
    rb_name[186] = "_2069_:sck_sync[2]";
    rb_name[185] = "_2070_:cs_sync[0]";
    rb_name[184] = "_2071_:cs_sync[1]";
    rb_name[183] = "_2072_:cs_sync[2]";
    rb_name[182] = "_2073_:core.divider_unit.dq[0]";
    rb_name[181] = "_2074_:core.divider_unit.dq[1]";
    rb_name[180] = "_2075_:core.divider_unit.dq[2]";
    rb_name[179] = "_2076_:core.divider_unit.dq[3]";
    rb_name[178] = "_2077_:core.divider_unit.dq[4]";
    rb_name[177] = "_2078_:core.divider_unit.dq[5]";
    rb_name[176] = "_2079_:core.divider_unit.dq[6]";
    rb_name[175] = "_2080_:core.divider_unit.dq[7]";
    rb_name[174] = "_2081_:core.divider_unit.dq[8]";
    rb_name[173] = "_2082_:core.divider_unit.dq[9]";
    rb_name[172] = "_2083_:core.divider_unit.dq[10]";
    rb_name[171] = "_2084_:core.divider_unit.dq[11]";
    rb_name[170] = "_2085_:core.divider_unit.dq[12]";
    rb_name[169] = "_2086_:core.divider_unit.dq[13]";
    rb_name[168] = "_2087_:core.divider_unit.dq[14]";
    rb_name[167] = "_2088_:core.divider_unit.dq[15]";
    rb_name[166] = "_2089_:core.divider_unit.dq[16]";
    rb_name[165] = "_2090_:core.divider_unit.dq[17]";
    rb_name[164] = "_2091_:core.divider_unit.dq[18]";
    rb_name[163] = "_2092_:core.divider_unit.magnitude[0]";
    rb_name[162] = "_2093_:core.divider_unit.sum_in[1]";
    rb_name[161] = "_2094_:core.divider_unit.sum_in[2]";
    rb_name[160] = "_2095_:core.divider_unit.sum_in[3]";
    rb_name[159] = "_2096_:core.divider_unit.sum_in[4]";
    rb_name[158] = "_2097_:core.divider_unit.sum_in[5]";
    rb_name[157] = "_2098_:core.divider_unit.sum_in[6]";
    rb_name[156] = "_2099_:core.divider_unit.sum_in[7]";
    rb_name[155] = "_2100_:core.divider_unit.sum_in[8]";
    rb_name[154] = "_2101_:core.divider_unit.sum_in[9]";
    rb_name[153] = "_2102_:core.divider_unit.sum_in[10]";
    rb_name[152] = "_2103_:core.divider_unit.sum_in[11]";
    rb_name[151] = "_2104_:core.divider_unit.sum_in[12]";
    rb_name[150] = "_2105_:core.divider_unit.sum_in[13]";
    rb_name[149] = "_2106_:core.divider_unit.sum_in[14]";
    rb_name[148] = "_2107_:core.divider_unit.sum_in[15]";
    rb_name[147] = "_2108_:core.divider_unit.sum_in[16]";
    rb_name[146] = "_2109_:core.divider_unit.sum_in[17]";
    rb_name[145] = "_2110_:core.divider_unit.sum_in[18]";
    rb_name[144] = "_2111_:core.divider_unit.sum_in[19]";
    rb_name[143] = "_2112_:core.mac.ring[20]";
    rb_name[142] = "_2113_:core.mac.ring[21]";
    rb_name[141] = "_2114_:core.mac.ring[22]";
    rb_name[140] = "_2115_:core.mac.ring[23]";
    rb_name[139] = "_2116_:core.mac.ring[24]";
    rb_name[138] = "_2117_:core.mac.ring[25]";
    rb_name[137] = "_2118_:core.mac.ring[26]";
    rb_name[136] = "_2119_:core.mac.ring[27]";
    rb_name[135] = "_2120_:core.mac.ring[28]";
    rb_name[134] = "_2121_:core.mac.ring[29]";
    rb_name[133] = "_2122_:core.mac.ring[30]";
    rb_name[132] = "_2123_:core.mac.ring[31]";
    rb_name[131] = "_2124_:core.mac.ring[32]";
    rb_name[130] = "_2125_:core.mac.ring[33]";
    rb_name[129] = "_2126_:core.mac.ring[34]";
    rb_name[128] = "_2127_:core.mac.ring[35]";
    rb_name[127] = "_2128_:core.mac.ring[36]";
    rb_name[126] = "_2129_:core.mac.ring[37]";
    rb_name[125] = "_2130_:core.mac.ring[38]";
    rb_name[124] = "_2131_:core.mac.ring[39]";
    rb_name[123] = "_2132_:core.mac.ring[40]";
    rb_name[122] = "_2133_:core.mac.ring[41]";
    rb_name[121] = "_2134_:core.mac.ring[42]";
    rb_name[120] = "_2135_:core.mac.ring[43]";
    rb_name[119] = "_2136_:core.mac.ring[44]";
    rb_name[118] = "_2137_:core.mac.ring[45]";
    rb_name[117] = "_2138_:core.mac.ring[46]";
    rb_name[116] = "_2139_:core.mac.ring[47]";
    rb_name[115] = "_2140_:core.mac.ring[48]";
    rb_name[114] = "_2141_:core.mac.ring[49]";
    rb_name[113] = "_2142_:core.mac.ring[50]";
    rb_name[112] = "_2143_:core.mac.ring[51]";
    rb_name[111] = "_2144_:core.mac.ring[52]";
    rb_name[110] = "_2145_:core.mac.ring[53]";
    rb_name[109] = "_2146_:core.mac.ring[54]";
    rb_name[108] = "_2147_:core.mac.ring[55]";
    rb_name[107] = "_2148_:core.mac.ring[56]";
    rb_name[106] = "_2149_:core.mac.ring[57]";
    rb_name[105] = "_2150_:core.mac.ring[58]";
    rb_name[104] = "_2151_:core.mac.ring[59]";
    rb_name[103] = "_2152_:core.mac.ring[60]";
    rb_name[102] = "_2153_:core.mac.ring[61]";
    rb_name[101] = "_2154_:core.mac.ring[62]";
    rb_name[100] = "_2155_:core.mac.ring[63]";
    rb_name[99] = "_2156_:core.mac.ring[64]";
    rb_name[98] = "_2157_:core.mac.ring[65]";
    rb_name[97] = "_2158_:core.mac.ring[66]";
    rb_name[96] = "_2159_:core.mac.ring[67]";
    rb_name[95] = "_2160_:core.mac.ring[68]";
    rb_name[94] = "_2161_:core.mac.ring[69]";
    rb_name[93] = "_2162_:core.mac.ring[70]";
    rb_name[92] = "_2163_:core.mac.ring[71]";
    rb_name[91] = "_2164_:core.mac.ring[72]";
    rb_name[90] = "_2165_:core.mac.ring[73]";
    rb_name[89] = "_2166_:core.mac.ring[74]";
    rb_name[88] = "_2167_:core.mac.ring[75]";
    rb_name[87] = "_2168_:core.mac.ring[76]";
    rb_name[86] = "_2169_:core.mac.ring[77]";
    rb_name[85] = "_2170_:core.mac.ring[78]";
    rb_name[84] = "_2171_:core.mac.ring[79]";
    rb_name[83] = "_2172_:core.mac.ring[80]";
    rb_name[82] = "_2173_:core.mac.ring[81]";
    rb_name[81] = "_2174_:core.mac.ring[82]";
    rb_name[80] = "_2175_:core.mac.ring[83]";
    rb_name[79] = "_2176_:core.mac.ring[84]";
    rb_name[78] = "_2177_:core.mac.ring[85]";
    rb_name[77] = "_2178_:core.mac.ring[86]";
    rb_name[76] = "_2179_:core.mac.ring[87]";
    rb_name[75] = "_2180_:core.mac.ring[88]";
    rb_name[74] = "_2181_:core.mac.ring[89]";
    rb_name[73] = "_2182_:core.mac.ring[90]";
    rb_name[72] = "_2183_:core.mac.ring[91]";
    rb_name[71] = "_2184_:core.mac.ring[92]";
    rb_name[70] = "_2185_:core.mac.ring[93]";
    rb_name[69] = "_2186_:core.mac.ring[94]";
    rb_name[68] = "_2187_:core.mac.ring[95]";
    rb_name[67] = "_2188_:core.mac.ring[96]";
    rb_name[66] = "_2189_:core.mac.ring[97]";
    rb_name[65] = "_2190_:core.mac.ring[98]";
    rb_name[64] = "_2191_:core.mac.ring[99]";
    rb_name[63] = "_2192_:core.mac.ring[100]";
    rb_name[62] = "_2193_:core.mac.ring[101]";
    rb_name[61] = "_2194_:core.mac.ring[102]";
    rb_name[60] = "_2195_:core.mac.ring[103]";
    rb_name[59] = "_2196_:core.mac.ring[104]";
    rb_name[58] = "_2197_:core.mac.ring[105]";
    rb_name[57] = "_2198_:core.mac.ring[106]";
    rb_name[56] = "_2199_:core.mac.ring[107]";
    rb_name[55] = "_2200_:core.mac.ring[108]";
    rb_name[54] = "_2201_:core.mac.ring[109]";
    rb_name[53] = "_2202_:core.mac.ring[110]";
    rb_name[52] = "_2203_:core.mac.ring[111]";
    rb_name[51] = "_2204_:core.mac.ring[112]";
    rb_name[50] = "_2205_:core.mac.ring[113]";
    rb_name[49] = "_2206_:core.mac.ring[114]";
    rb_name[48] = "_2207_:core.mac.ring[115]";
    rb_name[47] = "_2208_:core.mac.ring[116]";
    rb_name[46] = "_2209_:core.mac.ring[117]";
    rb_name[45] = "_2210_:core.mac.ring[118]";
    rb_name[44] = "_2211_:core.mac.ring[119]";
    rb_name[43] = "_2212_:core.mac.ring[120]";
    rb_name[42] = "_2213_:core.mac.ring[121]";
    rb_name[41] = "_2214_:core.mac.ring[122]";
    rb_name[40] = "_2215_:core.mac.ring[123]";
    rb_name[39] = "_2216_:core.mac.ring[124]";
    rb_name[38] = "_2217_:core.mac.ring[125]";
    rb_name[37] = "_2218_:core.mac.ring[126]";
    rb_name[36] = "_2219_:core.mac.ring[127]";
    rb_name[35] = "_2220_:core.mac.ring[128]";
    rb_name[34] = "_2221_:core.mac.ring[129]";
    rb_name[33] = "_2222_:core.mac.ring[130]";
    rb_name[32] = "_2223_:core.mac.ring[131]";
    rb_name[31] = "_2224_:core.mac.ring[132]";
    rb_name[30] = "_2225_:core.mac.ring[133]";
    rb_name[29] = "_2226_:core.mac.ring[134]";
    rb_name[28] = "_2227_:core.mac.ring[135]";
    rb_name[27] = "_2228_:core.mac.ring[136]";
    rb_name[26] = "_2229_:core.mac.ring[137]";
    rb_name[25] = "_2230_:core.mac.ring[138]";
    rb_name[24] = "_2231_:core.mac.ring[139]";
    rb_name[23] = "_2232_:core.mac.ring[140]";
    rb_name[22] = "_2233_:core.mac.ring[141]";
    rb_name[21] = "_2234_:core.mac.ring[142]";
    rb_name[20] = "_2235_:core.mac.ring[143]";
    rb_name[19] = "_2236_:core.mac.ring[144]";
    rb_name[18] = "_2237_:core.mac.ring[145]";
    rb_name[17] = "_2238_:core.mac.ring[146]";
    rb_name[16] = "_2239_:core.mac.ring[147]";
    rb_name[15] = "_2240_:core.mac.ring[148]";
    rb_name[14] = "_2241_:core.mac.ring[149]";
    rb_name[13] = "_2242_:core.mac.ring[150]";
    rb_name[12] = "_2243_:core.mac.ring[151]";
    rb_name[11] = "_2244_:core.mac.ring[152]";
    rb_name[10] = "_2245_:core.mac.ring[153]";
    rb_name[9] = "_2246_:core.mac.ring[154]";
    rb_name[8] = "_2247_:core.mac.ring[155]";
    rb_name[7] = "_2248_:core.mac.ring[156]";
    rb_name[6] = "_2249_:core.mac.ring[157]";
    rb_name[5] = "_2250_:core.mac.ring[158]";
    rb_name[4] = "_2251_:core.mac.ring[159]";
    rb_name[3] = "_2252_:core.spi_sck";
    rb_name[2] = "_2253_:core.state[0]";
    rb_name[1] = "_2254_:core.state[1]";
    rb_name[0] = "_2255_:core.state[2]";
  end
  function integer rb_nx(input [313:0] v); integer k; begin rb_nx = 0;
    for (k = 0; k < 314; k = k + 1) if (v[k] !== 1'b0 && v[k] !== 1'b1) rb_nx = rb_nx + 1; end endfunction
  initial begin #(rb_at);
    rb_mis = 0; for (rb_i = 0; rb_i < 314; rb_i = rb_i + 1) if (rb_q[rb_i] !== ~rb_iq[rb_i]) rb_mis = rb_mis + 1;
    $display("RBAT %0t Qx=%0d Dx=%0d IQ1x=%0d Q!=~IQ1:%0d", $realtime, rb_nx(rb_q), rb_nx(rb_d), rb_nx(rb_iq), rb_mis);
  end
  always @(negedge clk) begin
    #4.9; rb_dpre = rb_d; rb_qpre = rb_q;
    @(posedge clk); #0.1;
    rb_n = rb_n + 1; rb_mis = 0; rb_shown = 0;
    rb_xq = rb_nx(rb_qpre); rb_xd = rb_nx(rb_dpre);
    for (rb_i = 0; rb_i < 314; rb_i = rb_i + 1)
      if (rb_q[rb_i] !== rb_dpre[rb_i]) begin
        rb_mis = rb_mis + 1;
        if (rb_shown < 4 && (rb_n <= rb_edges || rb_xq == 0)) begin
          $display("RBMIS %0t edge %0d %0s D_pre=%b Q_after=%b", $realtime, rb_n, rb_name[rb_i], rb_dpre[rb_i], rb_q[rb_i]);
          rb_shown = rb_shown + 1;
        end
      end
    rb_tot_mis = rb_tot_mis + rb_mis;
    if (rb_n <= rb_edges || rb_mis != 0 || rb_xq != 0)
      if (rb_n <= rb_edges || rb_n % 1000 == 0 || rb_mis != 0)
        $display("RB %0t edge %0d Qx_pre=%0d Dx_pre=%0d mismatches=%0d rst_n=%b", $realtime, rb_n, rb_xq, rb_xd, rb_mis, rst_n);
  end
  final $display("RBFINAL edges=%0d total_mismatches=%0d", rb_n, rb_tot_mis);
endmodule
