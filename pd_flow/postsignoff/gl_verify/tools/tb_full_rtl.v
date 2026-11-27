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
  wire pm_idle = (st === 3'b000);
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
endmodule
