// Signed attention normalization: round(16 * sum_in / denominator), a 12-bit code (INT8
// plus 4 fractional bits), rounded to nearest with ties away from zero. Matches Python
// divide_round (out_frac = 4) on its domain.
//
// Timing: 23 restoring-division steps, then 1 round-and-sign step, after the accepted
// start. Inputs are latched when start && !busy; starts while busy are ignored. done
// pulses for one cycle. result holds until the next request completes, except that
// shift moves it left by one bit, taking in 0 (a serial output, MSB first, on
// result[11]). A completing division overrides a shift in the same cycle.
//
// Invalid requests (zero denominator, sum_in = -524288, or a rounded result outside the
// signed 12-bit range) complete with result = 0 at the normal latency. Valid INT8
// attention cannot produce these requests. This is not saturating arithmetic.
// CHECK_INVALID = 0 drops the invalid and overflow detection. Use it only when the
// caller guarantees denominator > 0, sum_in != -524288 and an in-range result (true for
// the attention controller: L >= 255 and the result is an average of INT8 values).
//
// busy is decoded combinationally from the step register; done and result are
// registered.
//
// Style-guide deviations:
// - Verilog-2001 file (.v): reg/wire and always @ instead of logic and always_ff,
//   because some formal flows read the file in Verilog-2005 mode.
// - The parameters keep their historic ALL_CAPS names, and the generate blocks keep their
//   g_ prefix: formal scripts refer to g_divisor and g_high_quotient.
// - The datapath registers have no reset (see the comment above their block).
`default_nettype none

module divider #(
    parameter integer LATCH_DENOMINATOR = 1,
    parameter integer CHECK_INVALID = 1
) (
    input  wire               clk,
    input  wire               rst_n,       // synchronous, active low; aborts the operation
    input  wire               start,
    input  wire signed [19:0] sum_in,      // weighted sum O_i
    input  wire        [11:0] denominator, // weight sum L; must be positive
    input  wire               shift,
    output wire               busy,
    output reg                done,
    output reg  signed [11:0] result       // weighted average of V, in 1/16 V steps
);
    // step: 0..22 divide steps, 23 round, 24 idle (the reset value; 25..31 are
    // unreachable and decode as idle).
    localparam [4:0] RoundStep = 5'd23;
    localparam [4:0] IdleStep = 5'd24;
    // Steps 0..10 produce the 11 high quotient bits, which must all be zero.
    localparam [4:0] HighQuotientSteps = 5'd11;
    localparam signed [19:0] MostNegativeSum = 20'sh80000; // -524288 has no 19-bit magnitude
    // Largest magnitudes of a signed 12-bit result.
    localparam [12:0] MaxNegativeMagnitude = 13'd2048;
    localparam [12:0] MaxPositiveMagnitude = 13'd2047;

    reg [4:0] step;
    wire idle = step[4] && step[3];
    wire round_step = step == RoundStep;
    // Starts as abs(O): dividend bits leave at the top, quotient bits enter at the bottom.
    reg [18:0] dq;
    reg [11:0] remainder_value;
    wire [11:0] divisor;
    if (LATCH_DENOMINATOR != 0) begin : g_divisor
        reg [11:0] saved_divisor;
        always @(posedge clk) begin
            if (idle) begin
                saved_divisor <= denominator;
            end
        end
        assign divisor = saved_divisor;
    end else begin : g_direct_divisor
        // Integration contract: denominator stays stable from start to done.
        assign divisor = denominator;
    end
    reg negative;
    reg invalid_r;
    wire invalid = (CHECK_INVALID != 0) ? invalid_r : 1'b0;

    wire [18:0] magnitude = sum_in[19] ? (~sum_in[18:0] + 19'd1) : sum_in[18:0];
    // The round step uses the same subtractor to compare 2 * remainder with L.
    // Steps 19..22 take the four zero LSBs of 16 * abs(O); the round step (23) takes 0 too.
    wire dividend_done = step[4] && (step[2] || (step[1] && step[0]));
    wire [12:0] trial = {remainder_value, !dividend_done && dq[18]};
    wire [13:0] difference = {1'b0, trial} - {2'd0, divisor};
    wire subtract = !difference[13];
    wire [11:0] next_remainder = subtract ? difference[11:0] : trial[11:0];
    // Quotient bits enter pre-complemented when negative (they are never read back as
    // dividend bits).
    wire [18:0] next_dq = {dq[17:0], subtract ^ negative};
    // Overflow (CHECK_INVALID only): the 11 high quotient bits do not stay in dq, so a
    // flag records whether any of them was 1.
    wire high_quotient;
    if (CHECK_INVALID != 0) begin : g_high_quotient
        reg seen;
        always @(posedge clk) begin
            seen <= idle ? 1'b0 : (seen || (subtract && step < HighQuotientSteps));
        end
        assign high_quotient = seen;
    end else begin : g_no_high_quotient
        assign high_quotient = 1'b0;
    end
    wire [12:0] rounded = {1'b0, dq[11:0] ^ {12{negative}}} + {12'd0, subtract};
    // -(q + s) = ~q + !s, so one incrementer rounds and applies the sign.
    wire [11:0] signed_result = dq[11:0] + {11'd0, subtract ^ negative};
    wire overflow = (CHECK_INVALID != 0) ?
        (high_quotient ||
         (negative ? (rounded > MaxNegativeMagnitude) : (rounded > MaxPositiveMagnitude))) :
        1'b0;
    assign busy = !idle;

    // Only the round step consumes these registers. Idle overwrites them on the same
    // edge that accepts start, so idle and reset need no hold or reset logic.
    always @(posedge clk) begin
        dq <= idle ? magnitude : next_dq;
        remainder_value <= idle ? 12'd0 : next_remainder;
        if (idle) begin
            negative <= sum_in[19];
            invalid_r <= (denominator == 12'd0) || (sum_in == MostNegativeSum);
        end
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            step <= IdleStep;
            done <= 1'b0;
            result <= 12'sd0;
        end else begin
            step <= idle ? {!start, !start, 3'd0} : step + 5'd1;
            done <= round_step;
            if (round_step) begin
                if (invalid || overflow) begin
                    result <= 12'sd0;
                end else begin
                    result <= signed_result;
                end
            end else if (shift) begin
                result <= {result[10:0], 1'b0};
            end
        end
    end
endmodule

`default_nettype wire
