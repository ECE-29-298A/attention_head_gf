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
