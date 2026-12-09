"""Clock-by-clock maximum register tests for the INT8 score range."""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer


SCORE_MIN = -1040384  # 64 * (-128 * 127)
SCORE_MAX = 1048576   # 64 * (-128 * -128)
MAX_TOKENS = 16


@cocotb.test()
async def max_reg_directed_and_random(dut):
    random_generator = random.Random(29802)
    dut.first.value = 0
    dut.en.value = 0
    dut.S_in.value = 0
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    # No reset: M is undefined until the first score loads it.
    expected_maximum = None

    async def cycle(*, first=0, enable=0, score=0):
        nonlocal expected_maximum
        await FallingEdge(dut.clk)
        dut.first.value = first
        dut.en.value = enable
        dut.S_in.value = score
        if enable and (first or (expected_maximum is not None
                                 and score > expected_maximum)):
            expected_maximum = score
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        if expected_maximum is not None:
            assert dut.M.value.to_signed() == expected_maximum, (
                f"M={dut.M.value.to_signed()}, expected={expected_maximum}; "
                f"first={first}, en={enable}, score={score}"
            )

    # First without enable does nothing.
    await cycle(first=1, enable=0, score=SCORE_MAX)
    await cycle(first=1, enable=1, score=SCORE_MIN)
    await cycle(enable=1, score=-30000)
    await cycle(enable=0, score=SCORE_MAX)  # hold despite larger input
    await cycle(enable=1, score=-30000)  # equality
    await cycle(enable=1, score=SCORE_MAX)
    await cycle(enable=1, score=-60000)  # cannot decrease
    # First loads even a smaller score.
    await cycle(first=1, enable=1, score=SCORE_MIN)
    await cycle(enable=1, score=0)

    for token_count in range(1, MAX_TOKENS + 1):
        for _ in range(50):
            scores = [random_generator.randint(SCORE_MIN, SCORE_MAX)
                      for _ in range(token_count)]
            for token_index, score in enumerate(scores):
                await cycle(first=token_index == 0, enable=1, score=score)
            await cycle(score=SCORE_MAX)
            assert expected_maximum == max(scores)

    for _ in range(1000):
        await cycle(first=random_generator.randrange(13) == 0,
                    enable=random_generator.choice([0, 1]),
                    score=random_generator.randint(SCORE_MIN, SCORE_MAX))
