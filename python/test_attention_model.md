# test_attention_model.py

Self-checks of the bit-exact Python model `python/src/attention_model.py`. That model is the
reference every RTL test compares against: `test/controller/run.py`, `test/divider/run.py` and
`test/top/test_top_qspi.py`. So this file tests the tester.

Run it with `pytest python/`. **CI does not run it**: `.github/workflows/test.yaml` has no
pytest step.

## How it is built

These are plain pytest functions, with no hardware and no simulator. Each one compares a model
function against one of these:

- a second, independent formulation;
- hand-computed constants;
- the register widths in `src/`.

The seeds are fixed (`random.Random` and `numpy.random.default_rng`), so every run is the
same.

## Test cases

| # | Test | What it checks |
|---|---|---|
| 1 | `test_widths_match_rtl` | `reg_widths(64, 16)` = {S: 22, D: 21, L: 12, O: 20, Z: 19}. These must match the register widths in `mac_unit.v` and `divider.v`. |
| 2 | `test_numpy_matches_python` | The vectorised `chip_attention_np` equals the scalar `chip_attention` for: d ∈ {4, 64}; shift ∈ {0, 3, 9}; (lut_res, out_frac, score_round) ∈ {(2, 0, F), (4, 4, F), (4, 4, T)}; N = 1 … 16 plus ten more cases with N = 16. Inputs are random INT8 (seed 298). That is 468 comparisons. |
| 3 | `test_numpy_batches_and_extremes` | A batch of shape (3, 5) of 64-dim heads, 16 tokens, shift 4. Element [0, 0] has q, K and V all −128, which gives the largest score and the largest output. Every (batch, head) of the numpy output must equal the scalar model. |
| 4 | `test_exp_tables` | `exp_table(2)` equals the original chip's 13-entry table `[255, 155, 94, 57, 35, 21, 13, 8, 5, 3, 2, 1, 1]`. `exp_table(4)`, which `exp_lut.v` stores, has 25 entries, and its even entries equal `round(255·e^(−D/2))` for D = 0 … 12. |
| 5 | `test_out_frac_extremes` | With 4 fractional output bits, one token with v = (−128, 127, 0, 1) gives (−2048, 2032, 0, 16): the INT12 extremes fit. |
| 6 | `test_per_channel_quantize` | Per-channel V quantization (`axis = −2`): a column with an outlier (18, −9) does not flatten the small column (0.5, −0.25), which quantizes to (64, −32). The round trip `vi · 2^(−e)` is exact. A shared scale would give (2, −1), 32 times coarser. |
| 7 | `test_score_round` | Rounded shift: D = 6 at shift 2 gives 1 when truncating and 2 when rounding (1.5 rounds up). D = 5 at shift 2 gives 1 (1.25). At shift 0, rounding changes nothing. |
| 8 | `test_narrow_v` | The chip computes one 8-wide V chunk at a time. For chunks 0, 3 and 7 of a random 16-token head (shift 12), `chip_attention` on the chunk equals the same 8 components of the 64-wide result. |
| 9 | `test_spi_frames` | `config_frame(16, 15, 1) = 0x01FF`, `config_frame(1, 0, 0) = 0`, and `config_frame(5, 9, 0) = 0x0094`. Also `decode_result_frame((v & 0xFFF) << 4) = v` for every v in −2048 … 2047. |
| 10 | `test_v_planes_bit_order` | The V bit-plane layout, MSB plane first, component 0 in the high bit. Hand cases for 2 components: `[−128, 0] → [0x80, 0x00]`, `[0, −1] → [0x55, 0x55]` and `[0x0F, −16] → [0x55, 0xAA]`. Hand cases for 8 components: one-hot −128 and 1, and −1. Then 200 random vectors at each of n = 2, 4 and 8, checking that bit i of the stream is bit 7 − ⌊i/n⌋ of component i mod n. |
| 11 | `test_tape_layout` | The flash image `tape()` for 3 tokens at OUTPUTS = 2, 4 and 8. Its length is $128n(1 + 64/P) + Pn(64/P)$. It starts with the pass-1 rows (q and k interleaved byte by byte). Every chunk block holds each token's 128-byte score row followed by its P V-plane bytes, checked for the first and last chunk. `tape(..., [2, 0])` is pass 1, then block 2, then block 0. |

## Formal verification

None. This is software, and it is the reference model. The RTL is tied to it by simulation:
the controller, divider and top tests above. Inside the formal contracts, each block's own
golden model was also checked against this file's functions (for example, divider R19 against
`divide_round`, and exp_lut R18 against `exp_weight`), but that check is a sampled
simulation, not a proof.

## Coverage

`test/coverage/python_line_coverage.py` runs `pytest python/` under a line tracer from the
standard library. **Line coverage of `attention_model.py` is 119/127 (93.7%).** All 11 tests
pass. The 8 missed lines are two helpers that nothing in the repo calls:

- `signed8` (1 line);
- `float_attention` (7 lines), the floating-point attention used only for comparison.

Every function the RTL tests use as a reference is executed. Functional coverage is not
defined for this file, which is software and not a design.
