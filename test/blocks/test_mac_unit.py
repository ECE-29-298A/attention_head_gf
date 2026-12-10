"""Clock-by-clock tests for the shared score MAC and accumulator.

The accumulator is the weighted sum of value rows.

Score mode (accum_mode = 0): S starts at 0 (subtract = 0) or M
(subtract = 1) and adds or subtracts qi * ki one bit of ki per cycle.
The O ring keeps rotating, bypassing the shared adder.

Accumulate mode (accum_mode = 1): the OUTPUTS-entry O ring adds W * v
one bit of v per cycle, MSB first, and L sums the weights. The ring
head O0 is checked every cycle, so every entry is checked as it passes.

OUTPUTS (default 8) must match the build: OUTPUTS=4 make mac_unit.
"""

import os
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer


# Ring depth; the Makefile passes the same value to the build.
OUTPUTS = int(os.environ.get("OUTPUTS", "8"))
# Extremes of a 64-component INT8 dot product.
SCORE_MIN = -1040384  # 64 * (-128 * 127)
SCORE_MAX = 1048576   # 64 * (-128 * -128)
DIMENSION = 64        # components per query and key row
MAX_TOKENS = 16       # the most tokens one run accumulates
# Register widths in src/mac_unit.v; the model wraps to the same widths.
SCORE_BITS = 22
ACCUMULATOR_BITS = 20
SIGN_BIT = 7          # bit index of the sign in an INT8 value


def wrap_signed(number, bits):
    """Wrap `number` to a two's-complement integer of `bits` bits."""
    offset = 2**(bits - 1)
    return (number + offset) % 2**bits - offset


def bit_weight(bit_index):
    """Place value of an INT8 bit: the sign bit counts -128."""
    return -128 if bit_index == SIGN_BIT else 1 << bit_index


def random_int8(random_generator):
    """Return a uniformly random signed 8-bit integer."""
    return random_generator.randint(-128, 127)


@cocotb.test()
async def mac_unit_directed_and_random(dut):
    """Compare S, L and O0 with a Python model after every cycle."""
    # Fixed seed, so every run checks the same cases.
    random_generator = random.Random(29801)
    # Start with every input at 0, then start the 10 ns clock.
    for input_name in ("accum_mode", "load", "subtract", "M", "score_en",
                       "qi", "ki", "first", "accum_en", "W", "sel", "v",
                       "bit_sel"):
        getattr(dut, input_name).value = 0
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    # No register has a reset; None marks a value not yet loaded (X).
    model = {
        "score": None,          # S
        "weight_sum": None,     # L
        "ring": [None] * OUTPUTS,  # O ring; ring[0] is the head O0
        "phase": 0,             # ring position driven on sel
    }

    async def cycle(*, accum_mode=1, load=0, subtract=0, maximum=0,
                    score_enable=0, query_component=0, key_component=0,
                    first=0, accum_enable=0, weight=0, value_component=0,
                    bit_index=0):
        """Run one clock cycle and check the outputs after it.

        The inputs are driven at the falling edge, the model is
        updated with the same inputs, and S, O0 and L are compared
        just after the next rising edge. Inputs not given are 0, in
        accumulate mode.
        """
        # The controller never enables a mode's datapath in the other
        # mode; keep the test inside the same rules.
        assert not (score_enable and accum_mode)
        assert not (accum_enable and not accum_mode)
        await FallingEdge(dut.clk)
        dut.accum_mode.value = accum_mode
        dut.load.value = load
        dut.subtract.value = subtract
        dut.M.value = maximum
        dut.score_en.value = score_enable
        dut.qi.value = query_component
        dut.ki.value = key_component
        dut.first.value = first
        dut.accum_en.value = accum_enable
        dut.W.value = weight
        dut.sel.value = model["phase"]
        dut.v.value = value_component
        dut.bit_sel.value = bit_index

        # Model of S: load sets it to 0 or M; otherwise, when enabled,
        # add or subtract qi times one bit of ki.
        if load:
            model["score"] = maximum if subtract else 0
        elif score_enable and model["score"] is not None:
            if (key_component >> bit_index) & 1:
                product = query_component * bit_weight(bit_index)
            else:
                product = 0
            if subtract:
                new_score = model["score"] - product
            else:
                new_score = model["score"] + product
            model["score"] = wrap_signed(new_score, SCORE_BITS)
        # Model of the ring: in accumulate mode the head adds W times
        # one bit of v, starting from 0 at the first token's MSB. Then
        # the ring rotates by one slot (in both modes), so the updated
        # head moves to the tail.
        ring = model["ring"]
        head = ring[0]
        if accum_mode:
            if accum_enable and first and bit_index == SIGN_BIT:
                head = 0
            if (head is not None and accum_enable
                    and (value_component >> bit_index) & 1):
                head = wrap_signed(head + weight * bit_weight(bit_index),
                                   ACCUMULATOR_BITS)
        model["ring"] = ring[1:] + [head]
        # Model of L: one weight per token, taken at phase 0 of the
        # bit-0 plane, which comes once per token.
        if accum_enable and model["phase"] == 0 and bit_index == 0:
            if first:
                model["weight_sum"] = weight
            elif model["weight_sum"] is not None:
                model["weight_sum"] += weight
        model["phase"] = (model["phase"] + 1) % OUTPUTS

        # Compare after the rising edge; values still unknown (None)
        # are skipped.
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        if model["score"] is not None:
            assert dut.S.value.to_signed() == model["score"], (
                f"S={dut.S.value.to_signed()}, expected={model['score']}")
        if model["ring"][0] is not None:
            ring_head = dut.O0.value.to_signed()
            assert ring_head == model["ring"][0], (
                f"O0={ring_head}, expected {model['ring'][0]}; "
                f"ring={model['ring']}")
        if model["weight_sum"] is not None:
            assert int(dut.L.value) == model["weight_sum"], (
                f"L={int(dut.L.value)}, expected {model['weight_sum']}")

    async def score_pass(query, key, *, subtract=0, maximum=0):
        """Load S, then feed one bit of each key component per cycle."""
        await cycle(accum_mode=0, load=1, subtract=subtract, maximum=maximum)
        for query_component, key_component in zip(query, key):
            for bit_index in range(8):
                await cycle(accum_mode=0, subtract=subtract, score_enable=1,
                            query_component=query_component,
                            key_component=key_component, bit_index=bit_index)

    async def idle(cycle_count):
        """Accumulate-mode cycles with random inputs but no enable."""
        for _ in range(cycle_count):
            await cycle(weight=random_generator.randint(0, 255),
                        bit_index=random_generator.randrange(8),
                        value_component=random_int8(random_generator))

    async def accumulate_token(weight, values, first):
        """Add weight * values into the ring, MSB first.

        Waits for ring phase 0, so that component c is added into the
        slot for output c. Then each bit plane, from bit 7 down to
        bit 0, takes OUTPUTS cycles: one per component.
        """
        while model["phase"] != 0:
            await idle(1)
        for bit_index in reversed(range(8)):
            for component in range(OUTPUTS):
                await cycle(accum_enable=1, first=first, weight=weight,
                            bit_index=bit_index,
                            value_component=values[component])

    # Directed score cases: load, hold while disabled, then a full
    # -128 * -128 product (bit 7 has place value -128).
    await cycle(accum_mode=0, load=1, score_enable=0, query_component=-128,
                key_component=-128, bit_index=7)
    await cycle(accum_mode=0, score_enable=0, query_component=127,
                key_component=127, bit_index=1)  # hold
    for bit_index in range(8):
        await cycle(accum_mode=0, score_enable=1, query_component=-128,
                    key_component=-128, bit_index=bit_index)

    # Full 64-dim scores: pass 1 adds from 0, pass 2 subtracts from M
    # and must give D = M - S. Every intermediate edge is checked.
    score_cases = [
        ([-128] * DIMENSION, [-128] * DIMENSION),  # largest score
        ([-128] * DIMENSION, [127] * DIMENSION),   # smallest score
        ([127] * DIMENSION, [127] * DIMENSION),
        ([0] * DIMENSION, [-128, -1, 1, 127] * 16),
    ]
    # Plus 60 random (query, key) pairs.
    for _ in range(60):
        query = []
        for _ in range(DIMENSION):
            query.append(random_int8(random_generator))
        key = []
        for _ in range(DIMENSION):
            key.append(random_int8(random_generator))
        score_cases.append((query, key))
    for query, key in score_cases:
        score = 0
        for query_component, key_component in zip(query, key):
            score += query_component * key_component
        await score_pass(query, key)
        assert model["score"] == score
        # Any M at or above the score, as the maximum register gives.
        maximum = random_generator.randint(score, SCORE_MAX)
        await score_pass(query, key, subtract=1, maximum=maximum)
        assert model["score"] == maximum - score
    await score_pass([-128] * DIMENSION, [127] * DIMENSION, subtract=1,
                     maximum=SCORE_MAX)
    assert model["score"] == SCORE_MAX - SCORE_MIN  # largest D

    # Weighted sums, with score traffic between tokens as in the
    # controller: the ring must keep its sums while the shared adder
    # serves the score.
    half = OUTPUTS // 2
    accumulate_cases = [  # each case: a list of (weight, values) tokens
        [(255, (-128,) * OUTPUTS)] * MAX_TOKENS,  # minimum signed O
        [(255, (127,) * OUTPUTS)] * MAX_TOKENS,   # maximum positive O
        [(0, (127, -128) * half)] * MAX_TOKENS,
        [(255, (-128, 127) * half), (255, (127, -128) * half)],
        [(255, (-1, 1) * half), (255, (1, -1) * half)],
    ]
    # Plus 150 random cases of 1 to 16 tokens.
    for _ in range(150):
        tokens = []
        for _ in range(random_generator.randint(1, MAX_TOKENS)):
            weight = random_generator.randint(0, 255)
            values = []
            for _ in range(OUTPUTS):
                values.append(random_int8(random_generator))
            tokens.append((weight, tuple(values)))
        accumulate_cases.append(tokens)
    for tokens in accumulate_cases:
        # Arbitrary phase and stale sums before token 0.
        await idle(random_generator.randrange(6))
        for token_index, (weight, values) in enumerate(tokens):
            # About one token in three is preceded by a short score
            # pass of 1 to 3 components.
            if random_generator.randrange(3) == 0:
                query = []
                for _ in range(random_generator.randint(1, 3)):
                    query.append(random_int8(random_generator))
                key = []
                for _ in query:
                    key.append(random_int8(random_generator))
                await score_pass(
                    query, key, subtract=random_generator.randrange(2),
                    maximum=random_generator.randint(SCORE_MIN, SCORE_MAX))
            await accumulate_token(weight, values, first=token_index == 0)
            await idle(random_generator.randrange(3))
        # Every sum passes the checked head.
        await idle(random_generator.randrange(9) + OUTPUTS)
        # The model must hold the exact sums: L = sum of the weights,
        # and output c = sum of weight * values[c]. The ring has moved
        # on by `phase` slots since phase 0, so output c is in slot
        # (c - phase) mod OUTPUTS.
        weight_sum = 0
        for weight, _ in tokens:
            weight_sum += weight
        assert model["weight_sum"] == weight_sum
        sums = []
        expected_sums = []
        for component in range(OUTPUTS):
            sums.append(model["ring"][(component - model["phase"]) % OUTPUTS])
            expected_sum = 0
            for weight, values in tokens:
                expected_sum += weight * values[component]
            expected_sums.append(expected_sum)
        assert sums == expected_sums
