`timescale 1ns/1ps
module tb_divider;
    logic clk = 0;
    always #5 clk = ~clk;
    logic rst_n = 0, start = 0, shift = 0;
    logic signed [19:0] sum_in = 0;
    logic [11:0] denominator = 1;
    wire busy, done;
    wire signed [11:0] result;
    divider dut (.*);

    task automatic reset_block;
        rst_n = 0; start = 0;
        repeat (2) @(negedge clk);
        assert (!busy && !done && result == 0) else $fatal(1, "Reset failed");
        rst_n = 1;
    endtask

    task automatic check(input int value, divisor, expected, input bit disturb);
        logic signed [11:0] previous_result;
        // Called at a falling edge; next rising edge accepts start.
        assert (!busy) else $fatal(1, "Previous division still busy");
        previous_result = result;
        sum_in = 20'(value); denominator = 12'(divisor); start = 1;
        @(negedge clk);
        assert (busy && !done) else $fatal(1, "Start was not accepted");
        start = 0;
        // Test input latching and ignore-start-while-busy without altering the answer.
        for (int cycle = 1; cycle <= 24; cycle++) begin
            sum_in = 20'h01234; denominator = 12'd3;
            start = disturb && (cycle == 3 || cycle == 23 || cycle == 24);
            shift = disturb && cycle == 24; // the completing division wins over a shift
            @(negedge clk);
            if (cycle < 24) begin
                assert (busy && !done && result == previous_result)
                    else $fatal(1, "Early completion/result change at cycle %0d", cycle);
            end else begin
                assert (!busy && done && result == 12'(expected))
                    else $fatal(1, "O=%0d L=%0d: got %0d expected %0d", value, divisor, result, expected);
            end
        end
        start = 0; shift = 0;
    endtask

    string path;
    int fd, value, divisor, expected, checked = 0, status, count;
    bit [31:0] digest = 0, expected_digest;
    initial begin
        reset_block();
        // Abort at every divider stage, including the rounding state.
        for (int delay_cycles = 0; delay_cycles < 24; delay_cycles++) begin
            start = 1; sum_in = -522240; denominator = 4080;
            @(negedge clk); start = 0;
            repeat (delay_cycles) @(negedge clk);
            reset_block();
            repeat (26) begin
                @(negedge clk);
                assert (!busy && !done && result == 0) else $fatal(1, "Stale completion after reset");
            end
            check(-1, 2, -8, 0);  // -1/2 = -0.5 = -8 sixteenths
        end
        assert ($value$plusargs("VECTORS=%s", path)) else $fatal(1, "Missing vectors");
        // run.py passes the exact number of vectors it wrote and their hash.
        assert ($value$plusargs("COUNT=%d", count) && count > 100000)
            else $fatal(1, "Missing or too small +COUNT");
        assert ($value$plusargs("DIGEST=%d", expected_digest)) else $fatal(1, "Missing +DIGEST");
        fd = $fopen(path, "r");
        assert (fd != 0) else $fatal(1, "Cannot read vectors");
        status = $fscanf(fd, "%d %d %d", value, divisor, expected);
        while (status == 3) begin
            check(value, divisor, expected, (checked % 97) == 0);
            // Most cases start immediately after done. Other cases test idle hold.
            if (checked % 101 == 0) begin
                repeat (4) begin
                    @(negedge clk);
                    assert (!busy && !done && result == 12'(expected))
                        else $fatal(1, "Result not held or done not a pulse");
                end
            end
            // Serial output: each shift moves the result left by one, taking in 0.
            if (checked % 103 == 0) begin
                for (int k = 1; k <= 13; k++) begin
                    shift = 1; @(negedge clk); shift = 0;
                    assert (!busy && !done && result == 12'(expected << k))
                        else $fatal(1, "Shift %0d of result %0d", k, expected);
                end
            end
            digest = ((digest * 31 + value) * 31 + divisor) * 31 + expected;
            checked++;
            status = $fscanf(fd, "%d %d %d", value, divisor, expected);
        end
        // Completeness does not rely on $fscanf's end-of-file return value, which
        // is 0 in Verilator 5.020 and -1 in 5.046. Every line must have been read
        // as a full vector up to the end of the file, and the vectors read must be
        // exactly the ones run.py generated.
        assert ($feof(fd) && checked == count && digest == expected_digest)
            else $fatal(1, "Incomplete vector file: read %0d of %0d vectors (status %0d, eof %0d), digest %0d expected %0d",
                        checked, count, status, $feof(fd), digest, expected_digest);
        $fclose(fd);
        $display("PASS: divider %0d vectors; 24-cycle latency, 12-bit signed rounding, result shift, invalid inputs, input latching, busy starts, resets and consecutive operations", checked);
        $finish;
    end
    initial begin #1000000000; $fatal(1, "Divider timeout"); end
endmodule
