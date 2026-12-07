# Design notes

Notes on the datapath RTL: `mac_unit.v`, `max_reg.v`, `exp_lut.v` and `ripple_add.v`.
For what the chip computes and how to use it, see [info.md](info.md).

The comments in each file explain the code itself. This file holds the rest:
what the blocks compute together, what the host has to do for them, and why
some designs were picked over others.

## mac_unit.v

### What it computes

```
Pass 1:             S = Q * K, store 22 bits
Pass 2:             S = M - Q * K, store in the same 22 bits
Weighted Values:    Oi <- Oi + WVi, store 160 bits
Weighted Sum:       L <- L + W, 12 bits.
```

### Storage

We have 3 types of storage.

```
S: 22 bits -> score, score difference
L: 12 bits -> sum of exp. weights
Ring: 160 bits
Total 194 bits of storage
```

Important to note that the Q, K, V are not stored here, rather they are stored
externally and streamed in.

The ring is 20 bits per output component, so 160 bits is for OUTPUTS = 8.

### Why a ring instead of stationary registers?

Why not just use eight stationary registers and an index?

That would require selecting one of 8 20 bit values, feeding it to adder and routing the updated value back.
The ring removes much of that selection logic by making the next accumulator automatically arrive at the adder.
The trade-off is that all 160 ring bits are clocked every cycle, even when their mathematical values are unchanged.

### V layout (the host has to do this)

To make the ring work, v is not stored as consecutive INT8 elements. Instead the host has to do work to arrange them into planes

```
v0[7] v1[7] ... v7[7]
v0[6] v1[6] ... v7[6]
.
.
.
v0[0] v1[0] ... v7[0]
```

Where each row is streamed left to right.
Whenever the next bit arrives, its corresponding accumulator is already at the head of the ring.

With OUTPUTS = 8 each row is one tape byte, with v0 in the top bit. For example,
the worked example in [info.md](info.md) has V[0] = (-128, 0, 127, 1, 0, ...),
which goes on the tape as `80 20 20 20 20 20 20 30`.

## exp_lut.v

### How the host picks shift

The scores are raw 64 dimension INT8 dot products which is way bigger than this table.
The host picks shifts (from 0 to 15) from the Q/K scale so one step of D' is 0.25 of real (float) attention score

- Each time D' goes up by 1, the real score gap between token and max grows by 0.25 (Since D'/4)
- With shift = 0, D is as is

The host therefore supplies a shift that converts raw integer score differences into appropriate exponential indices.

For host picking shift:

1. The host turns Q and K into INT8
2. Attention real score is q * k / sqrt(d), in this case q * k / 8
3. The chip shifts right by shift, so one step of D' is 2^shift raw units. This is worth 2^(shift - eq - ek - 3) of real score

This means that the host (after some calculations) should calculate shift = eq + ek + 1

For example, if both Q and K were quantized by multiplying their original floating-point values by 32, then eq = ek = 5
and the host should configure shift = 11 here

## max_reg.v

### Compare options

max_reg uses the plain `S_in > M`. Two smaller alternatives were measured but are not used:
a hand-built ripple compare (about 450-510 um2 smaller in GF180), and reusing the MAC adder
for the compare (slightly smaller again, but the critical path gets 14% longer).

Measured on the whole design, before placement (Yosys + ABC, GF180 7-track library, typical corner,
two different area scripts):

| Compare | Area (script A) | Area (script B) | Longest path |
|---|---|---|---|
| `S_in > M` (used) | 40,464 um2 | 39,852 um2 | 17.8 ns |
| Hand-built ripple | 39,953 um2 | 39,408 um2 | 18.3 ns |
| Reuse the MAC adder | 39,698 um2 | 39,367 um2 | 20.4 ns |

The ripple compare walks up from bit 0: wherever S_in and M differ, that bit decides who is
bigger, and a higher differing bit overrides any lower one. Flipping the sign bit turns the
signed compare into an unsigned one.

The MAC version did the compare in pass 1's `score_done` cycle, when the adder is idle,
so it took no extra clocks. But it put a mux in front of the adder, which is already
the longest path, and it tied max_reg to the adder's timing across 4 files.
The clock is 100 ns, so all three meet timing.

## Python model

The Python in `python/` is the reference the RTL is tested against.

| File | What it is | Run |
|---|---|---|
| `python/src/attention_model.py` | Bit-exact model of the chip. `chip_attention()` computes the expected outputs, `tape()` lays out the flash data, `config_frame()` and `decode_result_frame()` build and read the SPI frames, `quantize()` turns floats into INT8 the way the host should. | imported by the tests |
| `python/test_attention_model.py` | Checks the model itself: the plain and numpy versions agree, the register widths match the RTL, and the LUT table, rounding, quantization, SPI frames and tape layout are right. | `pytest python/` |
| `python/smollm_extract.py` | Runs SmolLM-135M on 4 prompts and saves real Q, K, V and the model's float attention output. | `.venv/bin/python python/smollm_extract.py` (needs torch and transformers) |

Which tests use it:

- `test/controller/run.py` and `test/top/test_top_qspi.py` compare every RTL output
  with `chip_attention()`. If you change what the chip computes, change the model too.
- `real_smollm_head` in `test/top/test_top_qspi.py` reads `build/smollm_attention.npz`
  from `smollm_extract.py`. `build/` is not in git, so on a fresh clone this test is
  **skipped** (not failed) until you run the extract script once.
