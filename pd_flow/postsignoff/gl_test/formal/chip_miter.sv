// Chip-level two-copy miter of the shipped top tt_um_attention_head_gf (src/ RTL), for the
// gate-level test investigation (pd_flow/postsignoff/gl_test/REPORT.md).
//
// Copies a and b get the SAME inputs at every clock and start in free, independent power-up
// states: neither copy carries an initial value (checked in the .sby script); only the harness
// registers below have one. The only assumption is the documented power-up reset
// (docs/pin-protocol.md, "Reset: rst_n low, with CS# high: 3 clk"): rst_n = 0 and CS# = 1 at
// the first RST_CYCLES clock edges. Every other input is free at every clock, including ena.
//
// Observed pins: uo_out, uio_oe, and uio_out where uio_oe = 1 (a released uio pad is an
// input; its uio_out value is not visible).
//
// Properties (step k = after k clock edges; the reset edges are steps 0..RST_CYCLES-1):
//   w_eq    from step 1 until the host's first CS# rise after the reset, the observed pins
//           of a and b are equal;
//   w_idle  in the same window, copy a's pins are the idle values: flash CS0#, CS1#, CS2#
//           high, flash SCK low, IO0 released, DRDY low, MISO low, uo_out[7:2] = 0;
//   w_sync  from step 3 on, the SCK and CS# synchronizer chains of a and b are equal (three
//           shifts of a shared pin; with a reset this long the chain is flushed before release).
// -DRST_CYCLES=3 is the documented reset; -DRST_CYCLES=2 is what test_top_qspi.py at HEAD gives
// the gate-level models (its t = 0 clock "edge" is not an edge for the PDK flop UDP), and must
// fail. -DCOVER_IO0 (with 2) adds the cover c_io0 and holds CS# high at every clock.
`default_nettype none
`ifndef RST_CYCLES
`define RST_CYCLES 3
`endif
module chip_miter (
    input wire       clk,
    input wire       rst_n,
    input wire       ena,
    input wire [7:0] ui_in,
    input wire [7:0] uio_in
);
    localparam integer R = `RST_CYCLES;
    wire [7:0] a_uo, a_uio_out, a_uio_oe, b_uo, b_uio_out, b_uio_oe;
    tt_um_attention_head_gf a (.ui_in(ui_in), .uo_out(a_uo), .uio_in(uio_in), .uio_out(a_uio_out),
        .uio_oe(a_uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n));
    tt_um_attention_head_gf b (.ui_in(ui_in), .uo_out(b_uo), .uio_in(uio_in), .uio_out(b_uio_out),
        .uio_oe(b_uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n));
    wire [23:0] a_pins = {a_uo, a_uio_oe, a_uio_out & a_uio_oe};
    wire [23:0] b_pins = {b_uo, b_uio_oe, b_uio_out & b_uio_oe};

    // synchronizer chains, tied to a.sck_sync etc. by connect in chip_miter_taps.ys (read-only)
    wire [2:0] a_sck_sync, b_sck_sync, a_cs_sync, b_cs_sync;
`ifdef WLEMMAS
    wire [2:0] a_state, b_state;
    wire a_open, b_open, a_sck, b_sck, a_sdone, b_sdone, a_ddone, b_ddone;
    wire [4:0] a_dstep, b_dstep;
    wire [11:0] a_dres, b_dres;
`endif

    // harness (the only registers with an initial value)
    reg [2:0] cyc = 3'd0;          // clock edges so far, saturating at 7
    reg cs_prev = 1'b1;            // CS# pin at the previous step
    reg host_rise = 1'b0;          // the host has raised CS# since the reset ended
    always @(posedge clk) begin
        if (cyc != 3'd7) cyc <= cyc + 3'd1;
        cs_prev <= ui_in[2];
        if (cyc >= R && ui_in[2] && !cs_prev) host_rise <= 1'b1;
    end

    always @* begin
        if (cyc < R) assume (!rst_n && ui_in[2]);
        if (cyc >= 1 && !host_rise) begin
            w_eq:   assert (a_pins == b_pins);
            w_idle: assert (a_uo == 8'd0 && a_uio_oe == 8'b1100_1001
                            && (a_uio_out & a_uio_oe) == 8'b1100_0001);
        end
        if (cyc >= 3) w_sync: assert (a_sck_sync == b_sck_sync && a_cs_sync == b_cs_sync);
`ifdef WLEMMAS
        // helper lemmas for k-induction (ASSERTED and proven with w_*, never assumed):
        // CS# history since the reset is non-increasing until the host raises it, and
        // both cores keep their reset values (IDLE, flash closed, divider idle, result 0)
        if (cyc >= 1) l_prev: assert (a_cs_sync[0] == cs_prev && b_cs_sync[0] == cs_prev);
        if (cyc >= 3 && !host_rise)
            l_mono: assert ((a_cs_sync[2] || !a_cs_sync[1]) && (a_cs_sync[1] || !a_cs_sync[0]));
        if (cyc >= 1 && !host_rise) begin
            l_ra: assert (a_state == 3'd0 && !a_open && !a_sck && !a_sdone && a_dstep == 5'd24
                          && !a_ddone && a_dres == 12'd0);
            l_rb: assert (b_state == 3'd0 && !b_open && !b_sck && !b_sdone && b_dstep == 5'd24
                          && !b_ddone && b_dres == 12'd0);
        end
`endif
`ifdef COVER_IO0
        // the host keeps CS# high all the time (it never starts anything), yet the chip opens a
        // flash read: CS0# low and IO0 driven
        assume (ui_in[2]);
        if (cyc >= 1) c_io0: cover (a_uio_oe[1] && !a_uio_out[0]);
`endif
    end
endmodule
`default_nettype wire
