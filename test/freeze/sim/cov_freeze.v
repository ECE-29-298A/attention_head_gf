// Tier B coverage and reference-model monitor (golden build only; it never
// drives anything and writes only <trace>.cov, so the golden trace is unchanged).
// It reads golden internal names (tb_freeze.dut.core.*), which never change.
//
// Per scenario it counts accepted run starts (fresh / continue), DRDY results
// read, completed runs (all 8 results read), the distinct N, shift and chunk
// index (continue runs since the fresh run) of completed runs, the exp_lut
// table indices used in pass 2, and checks every result of a documented run
// against the docs/info.md arithmetic computed from the flash contents:
//   S[t] = sum Q*K, M = max over pass 1, D = M - S, D' = round_half_up(D / 2^shift),
//   W = EXP_TABLE[D'] (0 if D' >= 25), L = sum W, O[i] = sum W*V[t][i],
//   R[i] = round(16 * O[i] / L), ties away from 0.
// A run is "documented" (model-checked) if it is a fresh run, or a continue run
// with the same N and shift that directly follows a completed run of the same
// chain, with no reset or ena drop in between, every pass-2 score <= M, and the
// flash model (not random pins, tb_freeze.raw_mode) feeds the chip.
`timescale 1ns / 1ps
`default_nettype none

module cov_freeze;
    `define CORE tb_freeze.dut.core
    integer fd;
    reg [8*256-1:0] cov_file;

    integer starts_fresh, starts_cont, results, runs_done, aborts;
    integer checked, matched, unchecked_runs, checked_runs;
    reg [15:0] n_seen, shift_seen, n_checked, shift_checked;
    reg [7:0] chunk_seen, chunk_checked;
    reg [31:0] widx_seen; // bit 25 = out of range (weight 0)

    // chain state
    reg chain_ok, run_ok, run_checkable;
    integer chain_n, chain_shift, chain_chunk, run_chunk, chain_ptr;
    reg signed [31:0] chain_M;
    reg signed [31:0] exp_R [0:7];

    function [7:0] tape; input integer a; begin tape = (a >= 0 && a < 32768) ? tb_freeze.mem[a] : 8'h00; end endfunction
    function signed [31:0] dot; input integer a; integer d; reg signed [31:0] s; begin
        s = 0;
        for (d = 0; d < 64; d = d + 1) s = s + $signed(tape(a + 2 * d)) * $signed(tape(a + 2 * d + 1));
        dot = s;
    end endfunction
    function [7:0] exp_w; input integer dp; begin
        case (dp)
            0: exp_w = 255; 1: exp_w = 199; 2: exp_w = 155; 3: exp_w = 120; 4: exp_w = 94;
            5: exp_w = 73; 6: exp_w = 57; 7: exp_w = 44; 8: exp_w = 35; 9: exp_w = 27;
            10: exp_w = 21; 11: exp_w = 16; 12: exp_w = 13; 13: exp_w = 10; 14: exp_w = 8;
            15: exp_w = 6; 16: exp_w = 5; 17: exp_w = 4; 18: exp_w = 3; 19: exp_w = 2;
            20: exp_w = 2; 21: exp_w = 1; 22: exp_w = 1; 23: exp_w = 1; 24: exp_w = 1;
            default: exp_w = 0;
        endcase
    end endfunction

    // expected results of one pass-2 chunk at tape address p (N tokens), max M
    task model; input integer p; input integer n; input integer sh; input signed [31:0] M;
        integer t, c, j, dp, L;
        reg signed [31:0] S, D, O [0:7];
        reg signed [7:0] v;
        reg signed [63:0] num, q;
        reg [7:0] by;
        begin
            run_checkable = 1'b1; L = 0;
            for (c = 0; c < 8; c = c + 1) O[c] = 0;
            for (t = 0; t < n; t = t + 1) begin
                S = dot(p + 136 * t);
                D = M - S;
                if (D < 0) run_checkable = 1'b0;
                dp = sh == 0 ? D : (D + (1 << (sh - 1))) >>> sh;
                L = L + exp_w(dp);
                for (c = 0; c < 8; c = c + 1) begin
                    for (j = 0; j < 8; j = j + 1) begin by = tape(p + 136 * t + 128 + j); v[7 - j] = by[7 - c]; end
                    O[c] = O[c] + $signed({1'b0, exp_w(dp)}) * v;
                end
            end
            if (L == 0) run_checkable = 1'b0;
            for (c = 0; c < 8; c = c + 1) begin
                num = 16 * O[c];
                q = ((num < 0 ? -num : num) * 2 + L) / (2 * L); // half away from 0
                exp_R[c] = num < 0 ? -q : q;
            end
        end
    endtask

    integer i, k;
    initial begin
        starts_fresh = 0; starts_cont = 0; results = 0; runs_done = 0; aborts = 0;
        checked = 0; matched = 0; unchecked_runs = 0; checked_runs = 0;
        n_seen = 0; shift_seen = 0; n_checked = 0; shift_checked = 0; chunk_seen = 0; chunk_checked = 0;
        widx_seen = 0; chain_ok = 0; run_ok = 0; run_checkable = 0; chain_chunk = 0; run_chunk = 0;
        if (!$value$plusargs("trace=%s", cov_file)) cov_file = "trace.txt";
    end

    reg [2:0] prev_state;
    always @(posedge tb_freeze.clk) begin
        if (!`CORE.rst_n) begin
            if (`CORE.state != 0) aborts = aborts + 1;
            chain_ok = 0; run_ok = 0;
        end else begin
            if (`CORE.state == 0 && `CORE.start) begin
                if (`CORE.cont) begin
                    starts_cont = starts_cont + 1;
                    chain_chunk = chain_chunk + 1;
                    run_ok = chain_ok && `CORE.last + 1 == chain_n && `CORE.score_shift == chain_shift;
                end else begin
                    starts_fresh = starts_fresh + 1;
                    chain_n = `CORE.last + 1; chain_shift = `CORE.score_shift; chain_chunk = 0;
                    // M = max over pass 1
                    chain_M = dot(0);
                    for (k = 1; k < chain_n; k = k + 1) if (dot(128 * k) > chain_M) chain_M = dot(128 * k);
                    chain_ptr = 128 * chain_n;
                    run_ok = 1;
                end
                run_chunk = chain_chunk;
                chain_ok = 0;
                if (tb_freeze.raw_mode) run_ok = 0; // random pins, not the flash model
                if (run_ok) begin
                    model(chain_ptr, chain_n, chain_shift, chain_M);
                    run_ok = run_checkable;
                end
                chain_ptr = chain_ptr + 136 * (`CORE.last + 1);
            end
            if (`CORE.state == 3) begin // VALUE: the exp_lut weight in use
                if (`CORE.exponent_unit.out_of_range) widx_seen[25] = 1'b1;
                else widx_seen[`CORE.exponent_unit.index[4:0] > 25 ? 25 : `CORE.exponent_unit.index[4:0]] = 1'b1;
            end
            if (`CORE.state == 5 && `CORE.div_done && run_ok) begin // DIV_WAIT -> OUTPUT
                checked = checked + 1;
                if (`CORE.result == exp_R[`CORE.token[2:0]][11:0]) matched = matched + 1;
                else $display("cov: model mismatch, component %0d: chip %0d model %0d",
                              `CORE.token[2:0], $signed(`CORE.result), exp_R[`CORE.token[2:0]]);
            end
            if (`CORE.state == 4 && `CORE.out_ready) begin
                results = results + 1;
                if (&`CORE.token[2:0]) begin
                    runs_done = runs_done + 1;
                    n_seen[`CORE.last] = 1'b1; shift_seen[`CORE.score_shift] = 1'b1;
                    if (run_chunk < 8) chunk_seen[run_chunk] = 1'b1;
                    if (run_ok) begin
                        checked_runs = checked_runs + 1;
                        n_checked[`CORE.last] = 1'b1; shift_checked[`CORE.score_shift] = 1'b1;
                        if (run_chunk < 8) chunk_checked[run_chunk] = 1'b1;
                    end else unchecked_runs = unchecked_runs + 1;
                    chain_ok = 1'b1; // a continue run may follow
                end
            end
        end
    end

    function integer popc; input [31:0] x; integer b; begin popc = 0; for (b = 0; b < 32; b = b + 1) popc = popc + x[b]; end endfunction

    // tb_freeze calls $finish; final blocks run then (iverilog -g2012)
    final begin
        fd = $fopen({cov_file, ".cov"}, "w");
        $fdisplay(fd, "starts %0d fresh + %0d continue, aborted runs %0d, runs completed %0d (model-checked %0d), DRDY results %0d, results checked %0d/%0d match",
                  starts_fresh, starts_cont, aborts, runs_done, checked_runs, results, matched, checked);
        $fdisplay(fd, "distinct N %0d/16 (checked %0d) shift %0d/16 (checked %0d) chunk %0d/8 (checked %0d) exp index %0d/26",
                  popc(n_seen), popc(n_checked), popc(shift_seen), popc(shift_checked), popc(chunk_seen), popc(chunk_checked), popc(widx_seen));
        $fdisplay(fd, "N mask %h shift mask %h chunk mask %h exp-index mask %h", n_seen, shift_seen, chunk_seen, widx_seen);
        $fdisplay(fd, "kv %0d %0d %0d %0d %0d %h %h %h %h", runs_done, checked_runs, results, checked, matched,
                  n_seen, shift_seen, chunk_seen, widx_seen);
        $fclose(fd);
    end
    `undef CORE
endmodule

`default_nettype wire
