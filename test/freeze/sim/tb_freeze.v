// Tier B: 4-state smoke testbench for the behavioural freeze (golden ca67175f).
// The same testbench is compiled once against the golden RTL and once against
// the candidate; both write a per-cycle trace and the traces are compared.
// Stimulus is deterministic (own xorshift generator, no $random) and reacts
// only to DUT outputs, so identical outputs imply identical stimulus.
//
// Pins (docs/info.md): host SPI target ui[0] SCK, ui[1] MOSI, ui[2] CS#,
// uo[0] MISO, uo[1] DRDY. TT QSPI Pmod on uio: [0] flash CS#, [1] IO0,
// [2] IO1, [3] SCK, [4] IO2, [5] IO3, [7:6] RAM CS#.
//
// Trace: one line whenever any pin (input or output) changes, from cycle 1:
//   <cycle> <ui_in> <uio_in> <ena> <rst_n> | <uo_out> <uio_out> <uio_oe>
// Outputs are printed bit by bit (%b) so x/z must match exactly (=== semantics).
// Cycle 0 is not traced (the power-up state is still on the registered pins;
// see README, contract). uio_out[1] (IO0 value, from the unreset core.pos) is
// printed as "-" until the DUT's own flash CS# (uio_out[0]) has been seen 0.
// Every scenario keeps to the contract's supported host behaviour: rst_n low
// for the first 3 cycles, a full config frame before the first run, and
// cont = 1 only after a pass-1 maximum was loaded (a fresh run that got past
// its first score row; it may have been aborted since).
// Plusargs: +scenario=<name> +trace=<file> [+max_cycles=<n>]
`timescale 1ns / 1ps
`default_nettype none

module tb_freeze;
    reg  [7:0] ui_in = 8'h04;
    reg  [7:0] uio_in = 8'h00;
    reg        ena = 1'b1;
    reg        rst_n = 1'b0;
    reg        clk = 1'b0;
    wire [7:0] uo_out, uio_out, uio_oe;

    tt_um_attention_head_gf dut (
        .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out),
        .uio_oe(uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n)
    );

    // ------------------------------------------------------------------ trace
    integer fd, cycle, max_cycles;
    reg io_seen;
    reg [8*80-1:0] line, prev_line;
    reg [8*64-1:0] scenario;
    reg [8*256-1:0] trace_file;

    task sample;
        reg [7:0] o;
        begin
            if (uio_out[0] === 1'b0) io_seen = 1'b1;
            if (cycle > 0) begin
                if (io_seen)
                    $sformat(line, "%h %h %b %b | %b %b %b", ui_in, uio_in, ena, rst_n,
                             uo_out, uio_out, uio_oe);
                else
                    $sformat(line, "%h %h %b %b | %b %b%s%b %b", ui_in, uio_in, ena, rst_n,
                             uo_out, uio_out[7:2], "-", uio_out[0], uio_oe);
                if (line != prev_line) $fdisplay(fd, "%0d %0s", cycle, line);
                prev_line = line;
            end
            cycle = cycle + 1;
            if (cycle >= max_cycles) begin // runaway candidate: stop
                $fdisplay(fd, "watchdog: stopped at %0d cycles", cycle);
                $fclose(fd);
                $display("scenario %0s: watchdog stop at %0d cycles", scenario, cycle);
                $finish;
            end
        end
    endtask

    // ------------------------------------------------------------- generator
    reg [31:0] rs;
    task rnd_step; begin rs = rs ^ (rs << 13); rs = rs ^ (rs >> 17); rs = rs ^ (rs << 5); end endtask

    // ------------------------------------------------------------ flash model
    // W25Q128JV Fast Read Quad Output (0x6B): command and 24-bit address on IO0,
    // 8 dummy clocks, then nibbles on IO3..IO0 (high nibble first), changing
    // after each SCK falling edge, until CS# rises. Any other command is not
    // answered (counted in f_badcmd). Undriven IO lines read junk.
    reg [7:0] mem [0:32767];
    reg        raw_mode; // 1 once a scenario drives all pins at random (cov_freeze.v)
    reg        f_prev_cs, f_prev_sck, f_drive;
    integer    f_bits, f_reads, f_badcmd;
    reg [31:0] f_cmd;
    reg [3:0]  f_nib;
    integer    f_addr, f_idx;

    task flash_observe; // after each rising edge, on the registered pins
        reg cs, sck, io0;
        begin
            cs = uio_out[0] !== 1'b0;
            sck = uio_out[3] === 1'b1;
            io0 = (uio_oe[1] === 1'b1) && (uio_out[1] === 1'b1);
            if (f_prev_cs && !cs) begin f_bits = 0; f_cmd = 0; f_reads = f_reads + 1; end
            if (cs) f_drive = 1'b0;
            else if (!f_prev_sck && sck) begin
                if (f_bits < 32) f_cmd = {f_cmd[30:0], io0};
                f_bits = f_bits + 1;
            end else if (f_prev_sck && !sck && f_bits >= 40 && f_cmd[31:24] != 8'h6B) begin
                if (f_bits == 40) f_badcmd = f_badcmd + 1;
            end else if (f_prev_sck && !sck && f_bits >= 40) begin
                f_idx = f_bits - 40;
                f_addr = f_cmd[23:0] + f_idx / 2;
                f_nib = f_addr < 32768 ? (f_idx % 2 ? mem[f_addr][3:0] : mem[f_addr][7:4]) : 4'h0;
                f_drive = 1'b1;
            end
            f_prev_cs = cs;
            f_prev_sck = sck;
        end
    endtask

    function [7:0] flash_pins;
        input [7:0] junk;
        begin
            flash_pins = junk;
            if (f_drive) begin
                flash_pins[1] = f_nib[0]; flash_pins[2] = f_nib[1];
                flash_pins[4] = f_nib[2]; flash_pins[5] = f_nib[3];
            end
        end
    endfunction

    // ----------------------------------------------------------- one cycle
    // Inputs are applied 1 ns after the falling edge, outputs sampled 4 ns
    // later (before the rising edge), the flash observes 1 ns after the edge.
    reg h_sck, h_mosi, h_cs, h_rst, h_ena;
    task tick;
        begin
            rnd_step;
            ui_in = {rs[7:3], h_cs, h_mosi, h_sck};
            rst_n = h_rst;
            ena = h_ena;
            uio_in = flash_pins(rs[15:8]);
            #4;
            sample;
            #1 clk = 1'b1;
            #1 flash_observe;
            #4 clk = 1'b0;
        end
    endtask

    task raw_tick; // fully random pins (flash model only observes)
        input [7:0] data;
        input [7:0] uio;
        input       rst;
        input       en;
        begin
            ui_in = data; uio_in = uio; rst_n = rst; ena = en;
            h_sck = data[0]; h_mosi = data[1]; h_cs = data[2]; h_rst = rst; h_ena = en;
            #4;
            sample;
            #1 clk = 1'b1;
            #1 flash_observe;
            #4 clk = 1'b0;
        end
    endtask

    task hold; input integer n; integer i; begin for (i = 0; i < n; i = i + 1) tick; end endtask

    // ------------------------------------------------------------- SPI host
    // profile 0: every level exactly 4 clk (the documented limit); 1: 4..7 clk;
    // 2: slow (11 clk); 3: below the limit (2..4 clk, out of spec but deterministic).
    integer profile;
    function integer ph;
        input dummy;
        begin
            case (profile)
                0: ph = 4;
                1: ph = 4 + rs[17:16] % 4;
                2: ph = 11;
                default: ph = 2 + rs[18:17] % 3;
            endcase
        end
    endfunction

    reg [15:0] miso_word;
    // one mode-0 frame of `nbits` bits, MSB first (bit nbits-1 of `word` first)
    task frame;
        input [31:0] word;
        input integer nbits;
        integer i;
        begin
            h_cs = 1'b0; h_mosi = word[nbits - 1];
            hold(ph(0));
            miso_word = 0;
            for (i = nbits - 1; i >= 0; i = i - 1) begin
                h_sck = 1'b1;
                miso_word = {miso_word[14:0], uo_out[0] === 1'b1};
                hold(ph(0));
                h_sck = 1'b0;
                h_mosi = i > 0 ? word[i - 1] : rs[20];
                hold(ph(0));
            end
            h_cs = 1'b1;
            hold(ph(0));
        end
    endtask

    function [15:0] cfg_word;
        input integer n;
        input [3:0] shift;
        input cont;
        begin cfg_word = {7'd0, cont, shift, n[3:0] - 4'd1}; end
    endfunction

    task wait_drdy;
        input integer limit;
        integer i;
        begin
            i = 0;
            while (uo_out[1] !== 1'b1 && i < limit) begin tick; i = i + 1; end
        end
    endtask

    // style: 0 read at once; 1 random short delays; 2 long stalls; 3 stalls +
    // SCK pulses while CS# is high + a busy config write
    task run;
        input integer n;
        input [3:0] shift;
        input cont;
        input integer style;
        integer c, k;
        begin
            frame(cfg_word(n, shift, cont), 16);
            if (style >= 1 && rs[3]) begin
                hold(rs[9:4]);
                frame(cfg_word(1 + rs[25:22], rs[29:26], !cont), 16); // busy: ignored
            end
            for (c = 0; c < 8; c = c + 1) begin
                wait_drdy(80000);
                case (style)
                    0: ;
                    1: hold(rs[6:0]);
                    default: hold(rs[3] ? 1500 + rs[11:0] : rs[7:0]);
                endcase
                if (style == 3) for (k = 0; k < rs[5:4]; k = k + 1) begin
                    h_sck = 1'b1; hold(ph(0)); h_sck = 1'b0; hold(ph(0));
                end
                frame({rs[31:16]}, 16);
            end
            hold(rs[5:0]);
        end
    endtask

    // ------------------------------------------------------------ tape data
    reg signed [7:0] Q [0:63];
    reg signed [7:0] K [0:15][0:63];
    reg signed [7:0] V [0:15][0:63];

    // mode 0: full-range random; 1: small values; 2: extremes; 3: one dominant
    // token (scores well separated); 4: all equal tokens; 5: graded scores (a
    // per-token offset scaled to g_shift, so D' = (M - S) / 2^shift spreads over
    // the exp table: about 128 * offset difference / 2^shift)
    integer g_shift, g_off, g_span;
    task make_data;
        input integer mode;
        integer t, d;
        begin
            g_span = (15 << g_shift) >> 7;
            if (g_span < 1) g_span = 1;
            if (g_span > 120) g_span = 120;
            for (d = 0; d < 64; d = d + 1) begin
                rnd_step;
                case (mode)
                    1: Q[d] = $signed(rs[3:0]) - 8;
                    5: Q[d] = 1 + rs[7:0] % 3;
                    2: Q[d] = rs[0] ? 8'sd127 : -8'sd128;
                    default: Q[d] = rs[7:0];
                endcase
            end
            for (t = 0; t < 16; t = t + 1) begin
                rnd_step;
                g_off = $signed({1'b0, rs[15:0]} % (2 * g_span + 1)) - g_span;
                for (d = 0; d < 64; d = d + 1) begin
                    rnd_step;
                    case (mode)
                        1: K[t][d] = $signed({4'd0, rs[3:0]}) - 8;
                        2: K[t][d] = (rs[0] ^ t[0]) ? 8'sd127 : -8'sd128;
                        3: K[t][d] = t == 3 ? Q[d] : $signed(rs[5:0]) - 32;
                        4: K[t][d] = K[0][d];
                        5: K[t][d] = g_off + $signed({1'b0, rs[7:0]} % 7) - 3;
                        default: K[t][d] = rs[7:0];
                    endcase
                    if (mode == 4 && t == 0) K[t][d] = rs[7:0];
                    case (mode)
                        2: V[t][d] = rs[9] ? 8'sd127 : -8'sd128;
                        1: V[t][d] = $signed({4'd0, rs[13:10]}) - 8;
                        default: V[t][d] = rs[15:8];
                    endcase
                end
            end
        end
    endtask

    integer ta;
    task put; input [7:0] b; begin if (ta < 32768) mem[ta] = b; ta = ta + 1; end endtask
    task score_row; input integer t; integer d; begin
        for (d = 0; d < 64; d = d + 1) begin put(Q[d]); put(K[t][d]); end
    end endtask
    // tape: pass 1, then pass-2 chunks c0 .. c0+nchunks-1 (mod 8)
    task build_tape;
        input integer n;
        input integer c0;
        input integer nchunks;
        integer t, c, b, i;
        reg [7:0] by;
        begin
            ta = 0;
            for (t = 0; t < n; t = t + 1) score_row(t);
            for (c = 0; c < nchunks; c = c + 1)
                for (t = 0; t < n; t = t + 1) begin
                    score_row(t);
                    for (b = 7; b >= 0; b = b - 1) begin
                        for (i = 0; i < 8; i = i + 1) by[7 - i] = V[t][8 * ((c0 + c) % 8) + i][b];
                        put(by);
                    end
                end
            while (ta < 32768) begin rnd_step; put(rs[7:0]); end
        end
    endtask

    // one head: a fresh run, then nchunks-1 continue runs
    task head;
        input integer n;
        input [3:0] shift;
        input integer mode;
        input integer nchunks;
        input integer style;
        integer c;
        begin
            g_shift = shift;
            make_data(mode);
            build_tape(n, rs[2:0], nchunks);
            for (c = 0; c < nchunks; c = c + 1) run(n, shift, c > 0, style);
        end
    endtask

    task reset_pulse; // rst_n (sig 0) or ena (sig 1) low for `len` clk, CS# high
        input sig;
        input integer len;
        begin
            h_cs = 1'b1; h_sck = 1'b0;
            if (sig) h_ena = 1'b0; else h_rst = 1'b0;
            hold(len);
            h_ena = 1'b1; h_rst = 1'b1;
            hold(4);
        end
    endtask

    // ------------------------------------------------------------- scenarios
    task sc_basic;
        begin
            profile = 0;
            head(1, 4'd0, 1, 2, 0);
            head(2, 4'd0, 0, 3, 0);
            profile = 1;
            head(3, 4'd7, 3, 1, 1);
            head(4, 4'd15, 1, 8, 1);   // a full head: fresh run + 7 continue runs
            head(2, 4'd5, 4, 2, 0);    // equal scores
        end
    endtask

    task sc_n16;
        begin
            profile = 0;
            head(16, 4'd12, 0, 3, 1);
            head(16, 4'd0, 2, 2, 0);   // extremes: all -128 / 127
            profile = 2;
            head(16, 4'd9, 3, 1, 2);
        end
    endtask

    task sc_mixed;
        integer k;
        begin
            for (k = 0; k < 6; k = k + 1) begin
                profile = k % 3;
                case (k)
                    0: head(8, 4'd6, 0, 2, 1);
                    1: head(3, 4'd2, 3, 2, 3);
                    2: head(5, 4'd11, 1, 1, 2);
                    3: head(1, 4'd1, 2, 3, 0);
                    4: head(15, 4'd8, 3, 1, 1);
                    default: head(7, 4'd3, 4, 2, 3);
                endcase
            end
            // continue runs with a different N and shift than the fresh run
            make_data(0); build_tape(6, 0, 3);
            run(6, 4'd4, 1'b0, 1); run(4, 4'd10, 1'b1, 1); run(9, 4'd4, 1'b1, 0);
            // every weight 0 (L = 0: a division by zero): token 3 sets M, then a
            // continue run over tokens 0..1 only, whose scores are far below M
            make_data(3); build_tape(4, 0, 3);
            run(4, 4'd0, 1'b0, 0); run(2, 4'd0, 1'b1, 0);
            // an inconsistent tape: token 3 scores higher in pass 2 than in
            // pass 1 (M - S < 0 in the exponent table)
            make_data(3); build_tape(4, 0, 1);
            for (k = 0; k < 64; k = k + 1) mem[3 * 128 + 2 * k + 1] = 8'd0;
            run(4, 4'd2, 1'b0, 0);
        end
    endtask

    task sc_abort;
        integer k;
        begin
            profile = 1;
            head(2, 4'd3, 0, 1, 0);            // the first run: config and maximum defined
            for (k = 0; k < 10; k = k + 1) begin
                make_data(k % 4); build_tape(3 + k % 4, k, 2);
                frame(cfg_word(3 + k % 4, k, 1'b0), 16);
                case (k)
                    0: hold(20);                // in CMD
                    1: hold(150);               // end of CMD
                    2: hold(900);               // pass 1
                    3: hold(1300 + 1024 * (3 + k % 4)); // pass 2, score or V
                    4: wait_drdy(80000);        // DRDY high, nothing read
                    5: begin wait_drdy(80000); frame(16'h0, 16); hold(10); end // dividing
                    6: begin wait_drdy(80000); frame(16'h0, 16); frame(16'h0, 16); wait_drdy(80000); hold(2); end
                    7: hold(3);                 // RESTART
                    8: hold(1024 + 160 + 1024 * (3 + k % 4) + 40); // in a V block
                    default: begin wait_drdy(80000); frame(16'hffff, 9); end // short read frame
                endcase
                reset_pulse(k[0], 1 + k % 5);
                if (k == 2 || k == 6) begin
                    // a continue run right after an abort (the flash is released:
                    // the chip reads junk), then a fresh run
                    run(3 + k % 4, k, 1'b1, 0);
                end
                run(3 + k % 4, k, 1'b0, 1);
            end
            // frames of other lengths: the config chain keeps the last 9 bits
            make_data(1); build_tape(4, 0, 2);
            frame({16'hffff, cfg_word(4, 4'd2, 1'b0)}, 25);
            for (k = 0; k < 8; k = k + 1) begin wait_drdy(80000); frame(16'h0, 3 + k); end
            frame(cfg_word(4, 4'd2, 1'b1), 9);
            for (k = 0; k < 8; k = k + 1) begin wait_drdy(80000); frame(16'h0, 20); end
            // SCK pulses while CS# is high, and a config frame while DRDY is high
            make_data(0); build_tape(2, 0, 1);
            run(2, 4'd1, 1'b0, 3);
            frame(cfg_word(2, 4'd1, 1'b0), 16);
            wait_drdy(80000);
            frame(cfg_word(5, 4'd9, 1'b1), 16);     // counts as a result read
            for (k = 0; k < 7; k = k + 1) begin wait_drdy(80000); frame(16'h0, 16); end
            hold(50);
        end
    endtask

    task sc_stall;
        integer c;
        begin
            profile = 1;
            make_data(3); build_tape(16, 0, 2);
            frame(cfg_word(16, 4'd15, 1'b0), 16);
            for (c = 0; c < 8; c = c + 1) begin
                wait_drdy(80000);
                hold(3000 + 977 * c);
                h_cs = 1'b0; hold(500);             // CS# low, no SCK, for a while
                frame(16'h0, 16);
            end
            frame(cfg_word(16, 4'd15, 1'b1), 16);
            for (c = 0; c < 8; c = c + 1) begin
                wait_drdy(80000);
                hold(c * 1234);
                frame(16'h0, 16);
            end
            // very long stalls (more than 2^16 clk): DRDY high and unread with
            // CS# high, then with CS# low and no SCK; idle; then a fresh run
            make_data(0); build_tape(2, 0, 1);
            frame(cfg_word(2, 4'd3, 1'b0), 16);
            wait_drdy(80000);
            hold(70000);
            h_cs = 1'b0; hold(70000);
            frame(16'h0, 16);
            for (c = 1; c < 8; c = c + 1) begin wait_drdy(80000); frame(16'h0, 16); end
            hold(70000);
            run(2, 4'd3, 1'b0, 0);
        end
    endtask

    // Resets in every cycle around the end of a pass-1 score row (the cycle in
    // which max_reg takes the score), each followed by a continue run, which
    // uses the maximum M. N = 2, profile 0: the run timing after the config
    // frame is fixed, so a 12-cycle window per row covers the boundary. Both
    // rows score +P (K = Q) in the row-0 window and -P (K = -Q) in the row-1
    // window, so a lost or extra maximum update changes M; the continue run
    // (flash released: junk data, shift 15) turns M into different weights.
    task sc_rsweep;
        integer k, d;
        begin
            profile = 0;
            head(2, 4'd0, 0, 1, 0);             // the first run: config and maximum defined
            for (k = 0; k < 24; k = k + 1) begin
                make_data(0);
                for (d = 0; d < 64; d = d + 1) begin
                    K[0][d] = k < 12 ? Q[d] : (Q[d] == -8'sd128 ? 8'sd127 : -Q[d]);
                    K[1][d] = K[0][d];
                end
                build_tape(2, 0, 1);
                frame(cfg_word(2, 4'd0, 1'b0), 16);
                hold((k < 12 ? 1180 : 2204) + k % 12); // pass-1 row 0 end, row 1 end
                reset_pulse(k[0], 1 + k % 3);    // rst_n or ena low for 1..3 clk
                run(2, 4'd15, 1'b1, 0);
            end
        end
    endtask

    task sc_random; // after a compliant first run, fully random pins
        input [31:0] seed;
        input integer cycles;
        integer i;
        begin
            rs = seed;
            profile = 1;
            head(1 + seed % 3, seed[7:4], 0, 1, 0);
            raw_mode = 1'b1;
            for (i = 0; i < cycles; i = i + 1) begin
                rnd_step;
                raw_tick(rs[3] ? {rs[31:27], 3'b100} : rs[31:24], rs[23:16],
                         !(rs[15:4] == 12'h000), !(rs[14:3] == 12'hfff));
            end
        end
    endtask

    task sc_random_flash; // random host traffic against the flash model
        input [31:0] seed;
        input integer cycles;
        integer start;
        begin
            rs = seed;
            profile = 1;
            make_data(seed % 5); build_tape(1 + seed % 16, 0, 8);
            run(1 + seed % 16, seed[7:4], 1'b0, 0);
            start = cycle;
            while (cycle - start < cycles) begin
                rnd_step;
                profile = rs[1:0];
                case (rs[6:4])
                    0, 1: frame(rs[31:16], 16);
                    2: frame({rs[31:9]}, 1 + rs[13:9]);
                    3: hold(rs[14:7]);
                    4: wait_drdy(rs[15:8] * 64);
                    5: begin if (rs[20:17] == 0) reset_pulse(rs[21], 1 + rs[23:22]); else hold(3); end
                    6: frame(cfg_word(1 + rs[11:8], rs[15:12], rs[16] & rs[24]), 16);
                    default: begin wait_drdy(80000); frame(16'h0, 16); end
                endcase
            end
        end
    endtask

    // the worked example of docs/info.md (N = 2, shift 0): exact tape and the
    // 8 documented result frames, checked here (printed to the .out file)
    task sc_docs;
        integer a, c, bad;
        reg [15:0] want;
        begin
            profile = 0; bad = 0;
            for (a = 0; a < 32768; a = a + 1) mem[a] = 8'h00;
            mem['h000] = 8'h01; mem['h080] = 8'h01; mem['h081] = 8'h01; mem['h100] = 8'h01;
            mem['h180] = 8'h80; for (a = 'h181; a < 'h187; a = a + 1) mem[a] = 8'h20; mem['h187] = 8'h30;
            mem['h188] = 8'h01; mem['h189] = 8'h01;
            mem['h208] = 8'h30; for (a = 'h209; a < 'h20f; a = a + 1) mem[a] = 8'h90; mem['h20f] = 8'hD0;
            frame(16'h0001, 16);
            for (c = 0; c < 8; c = c + 1) begin
                wait_drdy(80000);
                frame(16'h0000, 16);
                case (c) 0: want = 16'h0F40; 1: want = 16'h0090; 2: want = 16'hEFC0; 3: want = 16'hFFE0; default: want = 16'h0000; endcase
                $display("docs example frame %0d: %h (documented %h)", c, miso_word, want);
                if (miso_word !== want) bad = bad + 1;
            end
            $display("docs example: %0s", bad == 0 ? "OK" : "BAD");
            hold(20);
        end
    endtask

    // the main use case: a full head at N = 16 (a fresh run and 7 continue runs)
    // at the documented minimum timing, with graded scores
    task sc_head16;
        begin
            profile = 0;
            head(16, 4'd8, 5, 8, 0);
            profile = 1;
            head(16, 4'd6, 5, 2, 1);
        end
    endtask

    // every N (1..9 with shift 0..8, 10..14 with shift 11..15; 15 and 16 are in
    // mixed, n16 and head16), a fresh run and a continue run each
    task sc_sweep;
        input integer n0;
        input integer n1;
        integer n;
        begin
            for (n = n0; n <= n1; n = n + 1) begin
                profile = n % 2;
                // graded scores reach the whole table up to shift 10; above it,
                // full-range random scores do
                head(n, n0 == 1 ? n - 1 : n + 1, n0 == 1 ? 5 : 0, 2, n % 2);
            end
        end
    endtask

    // ----------------------------------------------------------------- main
    initial begin
        if (!$value$plusargs("scenario=%s", scenario)) scenario = "basic";
        if (!$value$plusargs("trace=%s", trace_file)) trace_file = "trace.txt";
        if (!$value$plusargs("max_cycles=%d", max_cycles)) max_cycles = 3000000;
        fd = $fopen(trace_file, "w");
        cycle = 0; io_seen = 1'b0; prev_line = 0; profile = 0;
        f_prev_cs = 1'b1; f_prev_sck = 1'b0; f_drive = 1'b0; f_bits = 0; f_cmd = 0; f_reads = 0;
        f_nib = 0; ta = 0; f_badcmd = 0; raw_mode = 1'b0; g_shift = 0;
        rs = 32'h2545_f491;
        h_sck = 1'b0; h_mosi = 1'b0; h_cs = 1'b1; h_rst = 1'b0; h_ena = 1'b1;
        #1;
        // contract: the core in reset for cycles 0..2 (here rst_n low for 4)
        hold(4);
        h_rst = 1'b1;
        hold(5);
        if (scenario == "basic") sc_basic;
        else if (scenario == "n16") sc_n16;
        else if (scenario == "mixed") sc_mixed;
        else if (scenario == "abort") sc_abort;
        else if (scenario == "stall") sc_stall;
        else if (scenario == "rsweep") sc_rsweep;
        else if (scenario == "random1") sc_random(32'h0000_0001, 60000);
        else if (scenario == "random2") sc_random(32'hdead_beef, 60000);
        else if (scenario == "random3") sc_random(32'h1357_9bdf, 60000);
        else if (scenario == "rflash1") sc_random_flash(32'h0246_8ace, 150000);
        else if (scenario == "rflash2") sc_random_flash(32'h0bad_cafe, 150000);
        else if (scenario == "docs") sc_docs;
        else if (scenario == "head16") sc_head16;
        else if (scenario == "sweep_lo") sc_sweep(1, 9);
        else if (scenario == "sweep_hi") sc_sweep(10, 14);
        else begin $display("unknown scenario %0s", scenario); $finish; end
        $fdisplay(fd, "end %0d cycles, %0d flash reads", cycle, f_reads);
        if (f_badcmd) $display("flash: %0d read(s) with a command other than 0x6B were not answered", f_badcmd);
        $fclose(fd);
        $finish;
    end
endmodule

`default_nettype wire
