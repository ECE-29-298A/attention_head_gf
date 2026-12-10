# test_top_qspi.py

End-to-end test of the Tiny Tapeout top `tt_um_attention_head_gf` (`src/project.v`), driven
only through its pins. An asynchronous SPI host and a bit-accurate quad-SPI flash model drive
the chip. Every result is compared with the Python model `chip_attention()`.

## How to run it

| Command | What it builds | Where it runs |
|---|---|---|
| `cd test && make` | the RTL, wrapped in `tb.v` (see [../README.md](../README.md)) | CI `test.yaml`, "Run tests" |
| `cd test && make GATES=yes` | the gate-level netlist `gate_level_netlist.v` with the GF180 cell models, `-DGL_TEST -DFUNCTIONAL -DUNIT_DELAY=#1` | CI `gds.yaml`, `gl_test` job (Tiny Tapeout action) |
| `python test/top/run.py [--outputs 2\|4\|8]` | the RTL without `tb.v`, at any ring depth | by hand |
| `python test/top/run.py --netlist N --cell-models C` | any mapped or routed netlist (OUTPUTS = 8) | by hand |

## How the testbench is built

### Flash model: `Flash`

A W25Q128JV in Fast Read Quad Output mode (0x6B). It is clocked by the chip's `clk`, and acts
on the SCK and CS# edges it sees. On CS# falling it resets its counters. Then:

- **SCK rises 0–31:** it shifts in the command and address from IO0. It requires IO0 to be
  driven and unchanged since the previous clock. After rise 32, it requires the word to be
  `0x6B000000`.
- **Each SCK fall from rise 40 on:** it drives the next nibble of `memory` on IO3..IO0, high
  nibble first. Past the end of the tape it drives random junk.
- **Every clock**, it asserts:
  - mode 0: SCK is never high while CS# is high or falling;
  - IO0 is released when CS# is high or after command bit 32;
  - the chip and the flash never drive IO0 at the same time.

### Pin checks: `Harness.check_pins_every_clock`

The harness drives `uio_in` with the flash's nibble, and junk on the other bits, at every
falling edge. 1 ns after every rising edge it asserts:

- the pin directions: `uio_oe & 0xFD == 0xC9` (CS0#, SCK, CS1# and CS2# are outputs; IO1..IO3
  are inputs; IO0 is checked by the flash);
- the RAM chip selects `uio_out[7:6]` are high;
- the unused outputs `uo_out[7:2]` are 0.

It then passes the pins to the flash model.

### SPI host

The host runs on its own timers, unrelated to `clk`. Its pins are `ui_in[0]` (SCK),
`ui_in[1]` (MOSI) and `ui_in[2]` (CS#). The other `ui_in` bits are junk.

- `transfer_frame(word)` sends one 16-bit mode-0 frame, MSB first, and returns the bits read
  on MISO (`uo_out[0]`). MOSI changes at the SCK falling edge, and is junk after the last bit.
  The frame ends with CS# high for one half period.
- **Timing profiles**, in rotation, one per run:

  | Profile | SCK half period |
  |---|---|
  | `limit` | exactly 4 clk (SCK = clk/8, the documented limit) |
  | `aligned` | the same, with every pin change on a clk edge |
  | `jitter` | random, 4–7 clk, non-integer; random extra delay before CS# rises |
  | `slow` | 10.37 clk |

### One run: `Harness.run`

1. Send a config frame: `config_frame(N, shift, cont)`.
2. With probability 1/2, send a second config frame while the chip is busy. It must be
   ignored, and DRDY (`uo_out[1]`) must stay low.
3. For each of the OUTPUTS components:
   1. Wait for DRDY.
   2. Toggle SCK 0–2 times with CS# high. The chip must ignore these.
   3. Read a frame and decode it with `decode_result_frame`.
   4. Require DRDY low again.
4. Require DRDY low for 40 more clocks: no extra division.
5. Compare the results with `chip_attention(...)` for that chunk.

### One head: `Harness.run_head`

Loads the flash with `tape(query, keys, values, chunks, OUTPUTS)`. It runs the first chunk as
a fresh run and the rest as continue runs. Chunk numbers are taken mod 64/OUTPUTS, so the same
tests run at every ring depth.

After every run, the nibbles read must equal exactly
$2 \cdot \big(128N(2 + r) + \text{OUTPUTS} \cdot N(1 + r)\big)$ for run r. At the end, the whole
tape must have been consumed.

### Aborts

`abort(signal)` holds `rst_n` or `ena` low for 3 clocks with CS# high. The flash must be
released.

### Power-up: `start_harness`

The harness holds `rst_n` low with CS# high for **3 real rising clock edges**, the documented
minimum, then releases it. The clock starts high, so its first level is not counted as an edge.

At gate level only, `power_up()` gives each PDK flop that is still X a random 0 or 1, as
silicon would. It does this once, in the first test, and then asserts that no flop has X on D
or Q. In later tests, an X flop fails the test instead of being replaced.
`COCOTB_RANDOM_SEED` reproduces the state. The reasoning is the formal proof below: under the
documented protocol, every power-up state gives the same pins.

Seeds: `random.Random(8)` for host timing and junk, and `random.Random(9)` for the flash's
junk.

## Test cases

Short rows below are zero-padded to 64 components.

### 1. `end_to_end_flash_and_host`

| # | Query | Keys | Values | Shift | Chunk | What it checks |
|---|---|---|---|---|---|---|
| 1 | (1, 0, 0, 0) | (−128) | (−128, −1, 0, 127) | 0 | 0 | one token, signed extremes |
| 2 | the same | the same | the same | 0 | 1 | another chunk of the same head |
| 3 | (1, 0, 0, 0) | (0), (1) | (−128, 0, 127, 1), (127, 1, −128, −1) | 0 | 0 | two tokens |
| 4 | (1, 0, 0, 0) | (t − 8) for t = 0 … 15 | 16 random 64-wide rows (seed 298) | 1 | 31 | the maximum is the last token |
| 5 | abort: config (1, 0, 0), wait for flash rise 12, `rst_n` low | | | | | reset during the command releases the flash |
| 6 | (0, …) | (0) | (127, −128, 1, −1) | 0 | 0 | a clean run after the reset |
| 7 | abort: config (1, 0, 0), wait for rise 12, `ena` low | | | | | `ena` acts as a reset |
| 8 | (0, …) | (0) | (−1, 0, 1, 127) | 0 | 0 | a clean run after the `ena` abort |
| 9 | abort: config (1, 0, 0), wait for rise 36, `rst_n` low | | | | | a reset in the dummy clocks |
| 10 | (3, 0, 0, 0) | (5) | (−7, 9, 11, −13) | 0 | 0 | a clean run after it |
| 11 | abort: config (1, 0, 0), wait for rise 41, `rst_n` low | | | | | a reset just after the flash starts driving data |
| 12 | (3, 0, 0, 0) | (5) | (−7, 9, 11, −13) | 0 | 0 | a clean run after it |

Chunk numbers are taken mod 64/OUTPUTS, so chunk 31 is chunk 7 at OUTPUTS = 8.

### 2. `hardware_matches_python_model`

| # | Name | Query | Keys | Values | Shift | Chunk |
|---|---|---|---|---|---|---|
| 1 | single token with signed extremes | (127, −128, 37, −9) | (−128, 127, 11, 3) | (−128, 127, −1, 0) | 0 | 0 |
| 2 | equal scores with positive and negative rounding ties | 0 | (1, −2, 3, −4), (−5, 6, −7, 8) | (0, 0, 127, −128), (1, −1, 126, −127) | 0 | 0 |
| 3 | negative scores at the LUT cut-off: gaps 24, 1, 25, 0, so weight 1 at gap 24 and 0 at gap 25 | (1) | (−25), (−2), (−26), (−1) | (−128, 0, −128, 127), (0, 0, 127, −128), (0, −128, 127, −128), (1, 1, −128, 127) | 0 | 0 |
| 4 | largest INT8 dot-product gap (2,088,960) | all −128 | all 127, all −128 | (127, −128, 7, −11), (−1, 3, −9, 42) | 15 | 0 |
| 5 | rounded score-shift ties: D = 19, 20, 21 | (1) | (0), (−19), (−20), (−21) | (1, 2, 3, 4), (−128, 127, 0, 0), (0, 0, −128, 127), (64, −64, 32, −32) | 3 | 0 |
| 6 | seeded 64-dim mixed weights | random in [−40, 40] | 8 random in [−40, 40] | 8 random INT8 | 8 | 27 |
| 7 | sixteen maximum weights with extreme values | all −128 | 16 × all −128 | 16 rows of (−128, 127, −1, 1) repeated to 64 | 15 | 30 |

Rows 6 and 7 use seed 2026.

### 3. `continue_runs_share_pass_one`

All random rows use seed 64.

| # | Head | Tokens | Shift | Chunks | What it checks |
|---|---|---|---|---|---|
| 1 | random INT8 | 16 | 13 | 0, 31, 17, 5 | a fresh run, then 3 continue runs reusing M and the open flash read |
| 2 | query in [−40, 40], random keys and values | 5 | 9 | 0, 31, 17, 5 | the same with small activations |
| 3 | random INT8 | 1 | 0 | 0, 31, 17, 5 | the same with one token |
| 4 | "restart": random INT8 | 3 | 12 | 9, 10 | a fresh run after continue runs restarts the flash read |
| 5 | a continue config (3, 12, cont = 1), then `rst_n` low after more than 64 SCK rises | | | | the continue run keeps CS# low until the reset releases it |
| 6 | "after abort": random INT8 | 2 | 14 | 3 | a clean run after a mid-head reset |

### 4. `real_smollm_head`

- **Skipped** (not failed) unless `build/smollm_attention.npz` exists. Create it once with
  `python/smollm_extract.py`.
- **Data:** SmolLM-135M, prompt 0, layer 14, head 4 (KV head 1, grouped-query attention), the
  last of 16 tokens, chunk 5 mod 64/OUTPUTS.
- **Quantization:** the host side uses `quantize()`:
  - Q per row, power of two;
  - K per tensor;
  - V per channel;
  - shift $= e_q + e_k + 1$, so one LUT step is 0.25 nat.
- **Assertion:** the chip output must equal `chip_attention` exactly, as in every run. The
  float reference and the chip's dequantized estimate are only logged; that comparison is not
  asserted.

## Formal verification

The top test itself is a simulation. Two formal proofs cover the top's own behaviour. The first is in
`test/formal/attention_controller/`; the second is on branch `physical-design`.

### 1. Tiny Tapeout wrapper properties (`fv_top_8`, E1–E3)

**Files:** `test/formal/attention_controller/verif/formal/top_props.vh`, included into
`project.v`.

**Method:** no assumptions, every pin free, k-induction, at OUTPUTS = 8.

`tp_pins` (E1), at every clock:

- `uio_oe[7:6] = 11`, `uio_oe[5:4] = 00`, `uio_oe[3] = 1`, `uio_oe[2] = 0`, `uio_oe[0] = 1`;
- `uio_out[7:6] = 11`, `uio_out[5:4] = 00`, `uio_out[2] = 0`, `uo_out[7:2] = 0`;
- the core signals map straight to pins: $uio\_oe[1] = spi\_mosi\_oe$,
  $uio\_out[0] = CS\#$, $uio\_out[3] = SCK$, $uio\_out[1] = MOSI$, $uo\_out[1] = DRDY$, and
  $uo\_out[0] = MISO$.

`tp_reset` (E2):

$$
(\lnot rst\_n \lor \lnot ena)^- \Rightarrow core\_idle \land CS0\# = 1 \land SCK = 0 \land \lnot uio\_oe[1] \land DRDY = 0
$$

`tp_held` (E3):

$$
(\lnot core\_idle)^- \lor (core\_idle \land cs\_rise)^- \Rightarrow config\_chain = config\_chain^-
$$

`tp_noshift` (E3):

$$
cs\_rise^- \Rightarrow config\_chain = config\_chain^-
$$

E3 discharges the controller's "held inputs" condition (see
[../controller/tb_controller.md](../controller/tb_controller.md)).

**Negative control:** `fv_sanity_top_8` claims the config chain never shifts, even while idle.
It must fail, and does.

### 2. Power-up independence of the whole chip (two-copy miter)

**Files:** `pd_flow/postsignoff/gl_test/formal/` (`chip_miter.sv`, `chip_proto.sv`,
`window.sby`, `proto.sby`, `proto_mut.sby`, `run_formal.sh`). The results are in
`logs/SUMMARY`.

**Why it exists.** The gate-level run of this test once failed at 31 ns. The cause was the
test: it gave only 2 real reset edges, and the PDK flop models power up X. This proof is the
basis for the 3-edge reset and the random power-up values used above.

**Setup.**

- Two copies, a and b, of the `src/` top.
- Both get **the same pins** at every clock.
- They start in **free, independent power-up states**: neither copy has an initial value.
- Unlike the module proofs, these proofs do use assumptions: the documented host protocol.

| Assumption | Meaning |
|---|---|
| A1 (reset) | $rst\_n = 0 \land CS\# = 1$ at the first 3 clock edges |
| A2 (config) | the chip accepts a start only after at least 9 config bits were clocked since the reset window |
| H1 (continue, task `m` only) | `cont = 1` at a start only if a run was started since the last core reset |

**Invariants proven** (k-induction; "pins" means `uo_out`, `uio_oe`, and `uio_out` where
`uio_oe = 1`):

| Task | Assumptions | Invariant | Result |
|---|---|---|---|
| `window w3k` | A1 | from step 1 until the host's first CS# rise: $pins^a = pins^b$ (`w_eq`), and copy a shows the idle pins (`w_idle`: `uo_out = 0`, `uio_oe = 0b1100_1001`, CS0#, CS1# and CS2# high, SCK low); from step 3: the SCK and CS# synchronizer chains are equal (`w_sync`) | proven |
| `proto c` | A1, A2 | from cycle 1: every pin except MISO is equal (`p_ctl`), and $f_{res} \Rightarrow MISO^a = MISO^b$ (`p_miso_f`) | proven |
| `proto m` | A1, A2, H1 | from cycle 1: every pin is equal, MISO included (`p_ctl`, `p_miso`) | proven |

The induction is closed by helper lemmas. All of them are asserted and proven, never assumed.

- **Freshness lemmas.** Per register: the two copies agree on a register once it has been
  written from fresh data.

  $$
  f_X \Rightarrow X^a = X^b \quad \text{for } X \in \{S, M, L, \text{ring}_0 \dots \text{ring}_7, \text{divider quotient and remainder}, \text{result}\}
  $$

  The bit-masked forms cover the config chain, the nibble and q. The control registers are
  covered too (`pos`, `token`, `second_pass` while $f_{ctl}$).
- **Run lemmas** (`j_*`): what each state of an accepted run has already made fresh.

**Counterexamples and controls** (each must fail or be reached, and does):

| Task | What it shows | Result |
|---|---|---|
| `window w2` | with only **2** reset edges, the copies' pins differ | fails at step 3 |
| `window c2` | with 2 reset edges and CS# held high, a power-up state opens a flash read by itself | cover reached at step 4 |
| `proto nocfg` | drop A2: no config frame before the first start | `p_ctl` fails at step 7 |
| `proto io0` | compare IO0 while it is released; it depends on the unreset `pos` counter | fails at step 1 |
| `proto cov` | covers `c_cmd` (flash command with IO0 driven) and `c_cont` (a continue run) | both reached |
| `proto covm` | the same covers under H1: `c_cont` needs a completed earlier run, which is beyond the cover depth of 40 | `c_cmd` reached, `c_cont` unreached, as expected |
| `proto_mut mut_m`, `mut_mb` | mutant: the divider's result register loses its reset | `l_res` and `p_miso` fail at step 1 |

**From RTL to the shipped netlist.** The proof is about `src/`. The chip-level EQY of the
shipped netlist against `src/` carries the result to the netlist.

**Not proven.** The continue-run rule H1 has no counterexample: the first division comes about
1,100 clocks into a run, beyond BMC reach.

## Status on this branch: rerun

On 2026-12-09 both proofs were rerun on this branch's `src/`:

- `fv_top_8` (in the controller contract): proven.
- The chip-level power-up proof (`run_formal.sh`, input hashes checked against this branch's
  `src/`) gives the same results as the table above:
  - `w3k`, `proto c` and `proto m`: proven;
  - `w2` fails at step 3 and `c2` is reached;
  - `nocfg` fails at step 7 and `io0` at step 1;
  - `cov`: both covers reached; `covm`: `c_cmd` reached, `c_cont` unreached;
  - `mut_m` and `mut_mb` fail at step 1.

## Coverage

Measured with [../coverage/](../coverage/README.md): this test module, unchanged, on Verilator
with `--coverage`, OUTPUTS = 8. 3 tests pass, and `real_smollm_head` is skipped because
`build/smollm_attention.npz` is not present, as in CI.

**Code coverage**, whole chip: line 43/44 (97.7%), branch 85/88 (96.6%), expression 59/62
(95.2%), toggle 2326/2378 (97.8%).

| File | Line | Branch | Expression | Toggle |
|---|---|---|---|---|
| `project.v` | 1/1 | 2/2 | 4/4 | 108/138 (78.3%) |
| `attention_controller.sv` | 9/10 | 32/32 | 30/30 | 340/340 |
| `divider.v` | 3/3 | 19/22 | 11/14 | 410/418 |
| `exp_lut.v` | 27/27 | 10/10 | none | 208/210 |
| `mac_unit.v` | 2/2 | 20/20 | 10/10 | 902/902 |
| `max_reg.v` | 1/1 | 2/2 | 4/4 | 94/94 |
| `ripple_add.v` | none | none | none | 264/276 |

The core's misses are the same unreachable points as in the controller test; see
[../controller/tb_controller.md](../controller/tb_controller.md). All 30 missed toggles in
`project.v` are constant pins:

- `uo_out[7:2]` = 0;
- `uio_out[7:6]` = 1;
- `uio_out[5:4]` and `uio_out[2]` = 0;
- `uio_oe` = `{2'b11, 2'b00, 1, 0, spi_mosi_oe, 1}`.

A constant-1 bit rises once at time 0 and never falls, so it misses one direction.

**Functional coverage:**

| Block | Bins hit | Not hit |
|---|---|---|
| `attention_controller` | **25/30 (83.3%)** | the resets in RESTART, VALUE, DIV_START, DIV_WAIT and OUTPUT. Every reset this test applies mid-run lands in CMD or SCORE. The controller test covers VALUE, DIV_WAIT and OUTPUT. |
| chip-level covers (`c_cmd`, `c_cont`) | **2/2 (100%)** | |
| `divider` (config 00) | 5/11 (45.5%) | the same as in the controller test, plus `c_tie_neg` |
| `mac_unit` | 12/18 (66.7%) | as at block level |
| `max_reg` | 14/21 (66.7%) | as in the controller test |
| `ripple_add` | S adder 13/16, L adder 5/16 | as in the controller test |
| `exp_lut` | 48/48 base, 171/416 cross | counted on every cycle, including pass-1 cycles where W is unused; see the controller document |
