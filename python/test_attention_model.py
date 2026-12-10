"""Self-checks for the generalized chip model.

Run: pytest python/

The model in python/src/attention_model.py is the reference that every
RTL test compares against, so these tests check the tester. Each test
compares a model function with a second formulation, hand-computed
constants, or the register widths in src/. All seeds are fixed.
"""
import random
import sys
from pathlib import Path

import numpy as np

# Make the model in python/src importable.
sys.path.insert(0, str(Path(__file__).parent / "src"))
from attention_model import (  # noqa: E402 (needs the path above)
    chip_attention, chip_attention_np, config_frame, decode_result_frame,
    exp_table, exp_weight, quantize, reg_widths, tape, v_planes)


def test_widths_match_rtl():
    """Check that the model's register widths equal those in src/."""
    # Must match src/: mac_unit S, L and O, divider quotient.
    # D is the value range of M - S; mac_unit's pass-2 S register
    # holds it.
    assert reg_widths(64, 16) == {
        "S": 22, "D": 21, "L": 12, "O": 20, "Z": 19}


def test_numpy_matches_python():
    """Check the numpy model against the scalar model, case by case.

    Covers head sizes 4 and 64, three score shifts, three model
    settings, and every token count from 1 to 16.
    """
    random_generator = random.Random(298)
    for dimension in (4, 64):

        def random_row():
            """Return a row of random INT8 values."""
            return [random_generator.randint(-128, 127)
                    for _ in range(dimension)]

        for shift in (0, 3, 9):
            # (LUT resolution, output fraction bits, rounded shift).
            for lut_res, out_frac, score_round in ((2, 0, False),
                                                   (4, 4, False),
                                                   (4, 4, True)):
                # Every token count, then ten more full 16-token heads.
                for token_count in list(range(1, 17)) + [16] * 10:
                    query = random_row()
                    keys = [random_row() for _ in range(token_count)]
                    values = [random_row() for _ in range(token_count)]
                    options = dict(score_shift=shift, lut_res=lut_res,
                                   out_frac=out_frac,
                                   score_round=score_round)
                    expected = chip_attention(query, keys, values,
                                              **options)
                    actual = chip_attention_np(np.array(query),
                                               np.array(keys),
                                               np.array(values), **options)
                    assert actual.tolist() == expected, (
                        dimension, shift, lut_res, out_frac, token_count)


def test_numpy_batches_and_extremes():
    """Check a batch of heads, including the extremes, with numpy."""
    random_generator = np.random.default_rng(298)
    # 3 batches of 5 heads, each with 16 tokens of 64 components.
    query = random_generator.integers(-128, 128, size=(3, 5, 64))
    keys = random_generator.integers(-128, 128, size=(3, 5, 16, 64))
    values = random_generator.integers(-128, 128, size=(3, 5, 16, 64))
    # Largest score and |O|.
    keys[0, 0], values[0, 0], query[0, 0] = -128, -128, -128
    output = chip_attention_np(query, keys, values, score_shift=4)
    assert output.shape == (3, 5, 64)
    # Every head must equal the scalar model.
    for batch in range(3):
        for head in range(5):
            assert output[batch, head].tolist() == chip_attention(
                query[batch, head].tolist(), keys[batch, head].tolist(),
                values[batch, head].tolist(), score_shift=4)


def test_exp_tables():
    """Check both exponent tables against hand values and e^x."""
    # lut_res = 2 was the original chip; 4 is the finer table
    # exp_lut.v stores now (fix 2).
    assert exp_table(2) == [255, 155, 94, 57, 35, 21, 13, 8, 5, 3, 2, 1, 1]
    fine = exp_table(4)
    # The fine table has twice the resolution: its even entries are
    # round(255 * e^(-D/2)), the same steps as lut_res = 2.
    assert len(fine) == 25
    assert fine[::2] == [round(255 * np.exp(-difference / 2))
                         for difference in range(13)]


def test_out_frac_extremes():
    """Check that the INT12 output extremes fit (fix 3).

    With 4 fractional bits the outputs are INT12.
    """
    # One token, so the output is each value times 16.
    keys, values = [[1, 0, 0, 0]], [[-128, 127, 0, 1]]
    assert chip_attention([1, 0, 0, 0], keys, values, out_frac=4) == [
        -2048, 2032, 0, 16]


def test_per_channel_quantize():
    """Check per-channel quantization of V (fix 1).

    An outlier column no longer flattens the others.
    """
    values = np.array([[18.0, 0.5], [-9.0, -0.25]])
    # Per-channel: each column gets its own power-of-two scale, and
    # the round trip is exact.
    values_int8, exponents = quantize(values, axis=-2)
    assert values_int8[:, 1].tolist() == [64, -32]
    assert np.allclose(values_int8 * 2.0**-exponents, values)
    # One shared scale for the whole matrix.
    shared, _ = quantize(values, axis=(-2, -1))
    assert shared[:, 1].tolist() == [2, -1]  # 32x coarser


def test_score_round():
    """Check the rounded score shift against truncation."""
    # D = 6 >> 2: down gives 1, nearest gives 2 (1.5 rounds up);
    # D = 5 >> 2 = 1.25 -> 1.
    assert exp_weight(6, 0, score_shift=2, score_round=False) == (
        exp_weight(1, 0))
    assert exp_weight(6, 0, score_shift=2, score_round=True) == (
        exp_weight(2, 0))
    assert exp_weight(5, 0, score_shift=2, score_round=True) == (
        exp_weight(1, 0))
    # No-op without a shift.
    assert exp_weight(6, 0, score_round=True) == exp_weight(6, 0)


def test_narrow_v():
    """Check that one 8-wide V chunk equals 8 components of a full V.

    The chip: 64-dim Q/K, one 8-wide V chunk; equals the same chunk
    of a 64-wide V.
    """
    random_generator = np.random.default_rng(64)
    query = random_generator.integers(-128, 128, 64)
    keys = random_generator.integers(-128, 128, (16, 64))
    values = random_generator.integers(-128, 128, (16, 64))
    full = chip_attention_np(query, keys, values, score_shift=12)
    for chunk in (0, 3, 7):
        chunk_values = values[:, 8 * chunk:8 * chunk + 8]
        assert chip_attention(
            query.tolist(), keys.tolist(), chunk_values.tolist(),
            score_shift=12) == full[8 * chunk:8 * chunk + 8].tolist()


def test_spi_frames():
    """Check config frame encoding and result frame decoding."""
    # config_frame(token count, shift, continue) against hand values.
    assert config_frame(16, 15, 1) == 0x01FF
    assert config_frame(1, 0, 0) == 0
    assert config_frame(5, 9, 0) == 0x0094
    # A result frame holds the 12-bit result in its top 12 bits.
    for value in range(-2048, 2048):
        assert decode_result_frame((value & 0xFFF) << 4) == value


def test_v_planes_bit_order():
    """Check the bit order of the V bit planes sent to the chip."""
    # 2 components: a7 b7 a6 b6 ... a0 b0.
    assert v_planes([-128, 0]) == [0x80, 0x00]
    assert v_planes([0, -1]) == [0x55, 0x55]
    # a = 0000_1111, b = 1111_0000.
    assert v_planes([0x0F, -16]) == [0x55, 0xAA]
    # 8 components: one byte per bit plane, component 0 in the MSB.
    assert v_planes([-128] + [0] * 7) == [0x80] + [0] * 7
    assert v_planes([0] * 7 + [1]) == [0] * 7 + [0x01]
    assert v_planes([-1, 0, 0, 0, 0, 0, 0, 0]) == [0x80] * 8
    # Random values: rebuild each component from the bit stream.
    random_generator = random.Random(8)
    for component_count in (2, 4, 8):
        for _ in range(200):
            components = [random_generator.randint(-128, 127)
                          for _ in range(component_count)]
            word = int.from_bytes(bytes(v_planes(components)), "big")
            bit_count = 8 * component_count
            bits = [word >> (bit_count - 1 - index) & 1
                    for index in range(bit_count)]
            # Bit i of the stream is bit 7 - i // n of component
            # i % n.
            for component, value in enumerate(components):
                component_bits = bits[component::component_count]
                assert sum(bit << (7 - index)
                           for index, bit in enumerate(component_bits)
                           ) == value & 0xFF


def test_tape_layout():
    """Check the flash image byte by byte for 3 tokens.

    Pass 1 comes first: one 128-byte score row (Q and K interleaved)
    per token. Then each chunk has a block of, for every token, the
    score row followed by OUTPUTS bytes of V bit planes.
    """
    random_generator = random.Random(3)
    token_count = 3
    query = [random_generator.randint(-128, 127) for _ in range(64)]
    keys = [[random_generator.randint(-128, 127) for _ in range(64)]
            for _ in range(token_count)]
    values = [[random_generator.randint(-128, 127) for _ in range(64)]
              for _ in range(token_count)]
    # Each token's score row: Q[0], K[t][0], Q[1], K[t][1], ... as
    # unsigned bytes.
    rows = [[component & 0xFF
             for pair in zip(query, key) for component in pair]
            for key in keys]
    for outputs in (2, 4, 8):
        image = tape(query, keys, values, outputs=outputs)
        chunks = 64 // outputs
        pass_one_length = 128 * token_count
        assert len(image) == (128 * token_count * (1 + chunks)
                              + outputs * token_count * chunks)
        assert image[:pass_one_length] == sum(rows, [])
        # Check the first and the last chunk block.
        block = 128 * token_count + token_count * outputs
        for chunk in (0, chunks - 1):
            for token in range(token_count):
                at = pass_one_length + chunk * block + token * (128 + outputs)
                assert image[at:at + 128] == rows[token]
                assert image[at + 128:at + 128 + outputs] == v_planes(
                    values[token][outputs * chunk:outputs * (chunk + 1)])
        # Chunks [2, 0]: pass 1, then block 2, then block 0.
        assert tape(query, keys, values, [2, 0], outputs) == (
            image[:pass_one_length]
            + image[pass_one_length + 2 * block:pass_one_length + 3 * block]
            + image[pass_one_length:pass_one_length + block])
