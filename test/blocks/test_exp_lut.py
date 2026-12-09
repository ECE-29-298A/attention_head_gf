"""Score-pair and rounded-shift checks for the exponent LUT.

The LUT is combinational; the checks cover the 64-dim INT8 score
range. The LUT takes D = M - S (the controller computes it); cases are
still written as (M, S) pairs.
"""

import math
import random

import cocotb
from cocotb.triggers import Timer


SCORE_MIN = -1040384  # 64 * (-128 * 127)
SCORE_MAX = 1048576   # 64 * (-128 * -128)
LARGEST_DIFFERENCE = SCORE_MAX - SCORE_MIN


def expected_weight(difference, shift):
    """round(255 * e^(-D'/4)) with D' = round-half-up(D / 2^shift).

    The table ends at D' = 25.
    """
    half = (1 << shift) >> 1
    scaled_difference = (difference + half) >> shift
    if scaled_difference < 32:
        return round(255 * math.exp(-scaled_difference / 4))
    return 0


@cocotb.test()
async def exp_lut_exhaustive(dut):
    random_generator = random.Random(29804)

    async def check(maximum, score, shift=0):
        assert maximum >= score, "D = M - S is never negative"
        dut.D.value = maximum - score
        dut.shift.value = shift
        await Timer(1, unit="ns")
        expected = expected_weight(maximum - score, shift)
        assert int(dut.W.value) == expected, (
            f"W={int(dut.W.value)}, expected={expected}; "
            f"M={maximum}, S={score}, shift={shift}"
        )

    for difference in range(0, 33):
        await check(difference, 0)

    # INT8 has ~8.5e9 ordered pairs, too many to sweep. Instead: every D
    # in 0..36 at maxima spread over the range (including both extremes
    # and sign/bit boundaries).
    boundary_maxima = [SCORE_MIN + 36, -32768, -257, -32, -1, 0, 1, 31, 32,
                       255, 256, 32767, 32768, SCORE_MAX]
    random_maxima = [random_generator.randint(SCORE_MIN + 36, SCORE_MAX)
                     for _ in range(200)]
    for maximum in boundary_maxima + random_maxima:
        for difference in range(37):
            await check(maximum, maximum - difference)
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

    for _ in range(2000):
        score = random_generator.randint(SCORE_MIN, SCORE_MAX)
        await check(random_generator.randint(score, SCORE_MAX), score,
                    random_generator.randrange(16))
