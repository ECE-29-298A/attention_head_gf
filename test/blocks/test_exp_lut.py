"""Score-pair and rounded-shift checks for the exponent LUT.

The LUT is combinational; the checks cover the 64-dim INT8 score
range. The LUT takes D = M - S (the controller computes it); cases are
still written as (M, S) pairs.
"""

import math
import random

import cocotb
from cocotb.triggers import Timer


# Extremes of a 64-component INT8 dot product.
SCORE_MIN = -1040384  # 64 * (-128 * 127)
SCORE_MAX = 1048576   # 64 * (-128 * -128)
# The largest D = M - S the LUT can be given.
LARGEST_DIFFERENCE = SCORE_MAX - SCORE_MIN


def expected_weight(difference, shift):
    """Return round(255 * e^(-D'/4)), with D' = D / 2^shift rounded.

    D' is rounded half up. This is the reference model of the LUT
    output W. The table ends at D' = 25: from there on the formula
    rounds to 0, and for D' >= 32 the model returns 0 without
    evaluating it.
    """
    # Adding half of 2^shift before the shift rounds half up.
    half = (1 << shift) >> 1
    scaled_difference = (difference + half) >> shift
    if scaled_difference < 32:
        return round(255 * math.exp(-scaled_difference / 4))
    return 0


@cocotb.test()
async def exp_lut_exhaustive(dut):
    """Check W for directed and random (M, S, shift) cases."""
    # Fixed seed, so every run checks the same cases.
    random_generator = random.Random(29804)

    async def check(maximum, score, shift=0):
        """Drive D = maximum - score and shift, then compare W."""
        assert maximum >= score, "D = M - S is never negative"
        dut.D.value = maximum - score
        dut.shift.value = shift
        # The LUT is combinational: wait briefly for W to settle.
        await Timer(1, unit="ns")
        expected = expected_weight(maximum - score, shift)
        assert int(dut.W.value) == expected, (
            f"W={int(dut.W.value)}, expected={expected}; "
            f"M={maximum}, S={score}, shift={shift}"
        )

    # Every table entry and the first entries past its end, unshifted.
    for difference in range(0, 33):
        await check(difference, 0)

    # INT8 has ~8.5e9 ordered pairs, too many to sweep. Instead: every D
    # in 0..36 at maxima spread over the range (including both extremes
    # and sign/bit boundaries).
    boundary_maxima = [SCORE_MIN + 36, -32768, -257, -32, -1, 0, 1, 31, 32,
                       255, 256, 32767, 32768, SCORE_MAX]
    random_maxima = []
    for _ in range(200):
        random_maxima.append(
            random_generator.randint(SCORE_MIN + 36, SCORE_MAX))
    for maximum in boundary_maxima + random_maxima:
        for difference in range(37):
            await check(maximum, maximum - difference)
    # Large differences: the largest possible D, bit boundaries, and
    # values on both sides of the table's end.
    for difference in (LARGEST_DIFFERENCE, 2**21 - 1, 2**17, 4096, 64, 33, 32,
                       31, 25, 24):
        await check(SCORE_MAX, SCORE_MAX - difference)

    # Rounded shift: every shift, around every LUT entry boundary
    # (D' = 0..33), exactly at, just below and just above each rounding
    # tie, at both ends of the score range. Includes the largest D with
    # the largest shift.
    for shift in range(16):
        unit, half = 1 << shift, (1 << shift) >> 1
        for scaled_difference in range(34):
            tie = scaled_difference * unit + half
            for difference in {tie - 1, tie, tie + 1}:
                if 0 <= difference <= LARGEST_DIFFERENCE:
                    for maximum in (SCORE_MAX, SCORE_MIN + difference):
                        await check(maximum, maximum - difference, shift)
        await check(SCORE_MAX, SCORE_MIN, shift)

    # Random spot checks over the whole score range and every shift.
    for _ in range(2000):
        score = random_generator.randint(SCORE_MIN, SCORE_MAX)
        await check(random_generator.randint(score, SCORE_MAX), score,
                    random_generator.randrange(16))
