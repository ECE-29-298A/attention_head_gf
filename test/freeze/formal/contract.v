// The freeze contract's host-behaviour monitor (see README, "Contract").
// One instance watches one GOLDEN copy. Its inputs are golden internals (the
// golden is frozen, so these names never change) and the pins. Lemma A3 proves
// that its outputs do not depend on the golden's power-up state, so the
// contract is a property of the input sequence alone.
//
//   cyc0     cycle 0 (power-up state still visible: every register is a
//            synchronous-reset or unreset flop)
//   ok       no unsupported host behaviour since power-up or since the last
//            core reset that followed one (registered: the offending start
//            cycle itself is still compared). Unsupported = a run start
//              (a) before 9 config bits were shifted in (from cycle 3 on, or
//                  since that reset; config_chain has no reset), or
//              (b) with cont = 1 before any pass-1 maximum was loaded (since
//                  power-up, or since that reset; max_reg has no reset).
//            While ok is 0 nothing but the constant pins is compared. A core
//            reset (rst_n or ena low at a clock edge) puts every reset register
//            back, so comparison resumes in the next cycle with cfgn, mok and
//            started cleared (docs/info.md: a reset ends any run; the next run
//            must be a fresh run).
//   started  a run has started since power-up or since that resume (core.pos
//            has no reset and drives uio_out[1] = IO0 output value)
module freeze_contract (
    input  wire       clk,
    input  wire       ena,
    input  wire       rst_n,        // the effective rst_n given to the design
    input  wire       cs_rise,      // golden internals, see a3_signals.txt
    input  wire       sck_rise,
    input  wire       cs_low,
    input  wire       core_idle,
    input  wire       cont,         // config_chain[8]
    input  wire       score_done,
    input  wire       second_pass,
    input  wire [3:0] token,
    output wire       cyc0,
    output wire       after_reset,  // cycle >= 3
    output reg        ok,
    output reg        started,
    output reg  [3:0] cfgn,         // config bits shifted from cycle 3 on (saturates at 9)
    output reg        mok,          // a pass-1 maximum was loaded since power-up
    output wire [1:0] cyc_o         // cycle count, saturating at 3
);
    reg [1:0] cyc = 2'd0;           // monitor registers: the only initialised ones
    initial begin ok = 1'b1; started = 1'b0; cfgn = 4'd0; mok = 1'b0; end
    assign cyc_o = cyc;
    assign cyc0 = cyc == 2'd0;
    assign after_reset = cyc == 2'd3;
    wire start_acc = rst_n && ena && cs_rise && core_idle;
    wire cfg_shift = after_reset && sck_rise && cs_low && core_idle;
    wire max_load = !cyc0 && score_done && !second_pass && token == 4'd0;
    wire bad = start_acc && (cfgn != 4'd9 || (cont && !mok));
    wire core_rst = !(rst_n && ena);
    always @(posedge clk) begin
        if (!after_reset) cyc <= cyc + 2'd1;
        if (ok) begin
            if (cfg_shift && cfgn != 4'd9) cfgn <= cfgn + 4'd1;
            mok <= mok | max_load;
            ok <= !bad;
            started <= started | start_acc;
        end else if (core_rst) begin
            // resume after the reset edge: start over as after power-up
            ok <= 1'b1;
            cfgn <= 4'd0;
            mok <= 1'b0;
            started <= 1'b0;
        end
    end
endmodule
