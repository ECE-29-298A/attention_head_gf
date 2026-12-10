# tb_controller.sv and run.py

Integrated RTL test of `src/attention_controller.sv` with the real datapath blocks:
`mac_unit`, `ripple_add`, `max_reg`, `exp_lut` and `divider`. Only the outside world is
modelled: the quad-SPI flash that holds the tape, and the host that reads the results.

Run it with `python test/controller/run.py`. That runs OUTPUTS = 8 (the chip), 4 and 2.
`--outputs 8` picks one. Verilator is required. CI runs it in the "Run integrated RTL
controller test" step of `.github/workflows/test.yaml`.

## How the testbench is built

### `run.py`: the vector generator

For each test case, `encode_case()` calls the Python model `python/src/attention_model.py`
and writes one line:

- the token count N, the score shift, the number of runs, and the tape length;
- the tape bytes from `tape(query, keys, values, chunks, outputs)`, as the flash would hold them;
- the N pass-1 scores ($q \cdot k_t$) and the N weights from `exp_weight(max, score, shift)`;
- then, for each run (chunk), the OUTPUTS expected accumulator sums $\sum_t W_t v_{t,c}$ and
  the OUTPUTS expected 12-bit results from `chip_attention`.

The first chunk of a case is a fresh run. The rest are continue runs, which reuse pass 1.

`run.py` then builds `tb_controller` with Verilator, with `-GOUTPUTS=<n>`. It runs the binary
three times, with Verilator seeds 298, 2026 and 16. The Python inputs are the same each time;
the seed changes the host's random read pace.

### `tb_controller.sv`: the testbench

**Flash model (0x6B, Fast Read Quad Output).**

- `bits` counts SCK rises since CS# fell.
- While `bits < 32`, it shifts IO0 into `command`.
- From rise 40 on (after 8 dummy clocks), nibble n is driven on IO3..IO0 after SCK fall
  40 + n, high nibble first.
- Undriven lines carry random junk every clock.

**Host model** (at falling edges, while not stalled):

- When `out_valid` is low, it sends random `out_shift` pulses, and random `out_ready` (CS#
  rise) pulses while busy. The controller must ignore both.
- When `out_valid` is high, at a random pace (1 in 4 clocks), it reads a 16-bit frame:
  16 shifts, checking every `out_bit` against the expected value (12-bit result, MSB first,
  then 4 zeros), then `out_ready`.
- `start` is `start_request ∨ out_ready`, as in the top, where one CS# rise is both.

**Checks on every rising edge** (after the first reset):

- **IO0:**
  - never driven by both the chip and the flash;
  - released when CS# is high and after command bit 32;
  - driven for the whole command;
  - not changing at an SCK rise during the command.
- **SPI mode 0:** SCK is never high while CS# is high or falling.
- **The command:** the 32 command and address bits are `0x6B000000`.
- **Stalled output:** while the host stalls, `out_valid` and `out_bit` stay stable.
- **Internal probes**, at the `score_done` cycle and at divider starts:
  - **pass 1:** `dut.score` equals score t, and `max_unit.en` is high;
  - **pass 2:** `dut.maximum` equals the expected max, `dut.score` equals $M - S_t$, and
    `dut.weight` equals $W_t$;
  - **max_reg:** updated exactly N times (`max_updates`);
  - **each divider start:** fewer than OUTPUTS calls so far, pass 2 complete,
    `dut.o0 = expected sum`, and `dut.weight_sum = ΣW`;
  - **outputs:** received in order 0 … OUTPUTS − 1, each after its own division.

**Checks at the end of each run:**

- idle;
- OUTPUTS outputs received and OUTPUTS divider calls;
- pass 1 and pass 2 both saw N rows;
- N max updates;
- CS# still low and SCK low;
- the SCK rise count is exactly $40 + 2N\,(128\,(2 + r) + \text{OUTPUTS}\,(1 + r))$ for run r.
  So the chip clocks exactly the tape it needs, and never more.

After the last run of a case: `bits == 40 + 2·tape_len`, so the whole tape was read. At the
end of the file: the case count equals `+CASES`.

A watchdog stops the run after 10 s of simulated time.

## Test cases

### A. Reset in every phase (once, before the first case)

The host is stalled, and 10 fresh runs are started. Each is reset at a different point:

| Phase | Reset when |
|---|---|
| 0 | right after start, CS# still high |
| 1 | inside the command (SCK rise 7) |
| 2 | at the first data nibble (rise 41) |
| 3 | in a pass-2 score row, at `pos = 500` |
| 4 | in a V block, at `pos = 9` |
| 5 | divider busy, step 3 |
| 6 | divider busy, step 20 |
| 7 | output 0 valid, waiting for the host |
| 8 | the last output (OUTPUTS − 1) valid; earlier outputs are let through one at a time |
| 9 | in the dummy clocks (rise 36) |

After each reset, the chip must stay idle for 30 cycles: CS# high, `out_valid` low.

### B. Python cases (79 per OUTPUTS value, 237 in total)

Directed cases put 4 chosen values at components 4g … 4g+3 of each V row ("group g"). The
rest of the row is random, so reading the wrong chunk shows up. Each directed case runs every
chunk that holds those 4 components. At OUTPUTS = 2 that is two runs, the second a continue
run.

| # | Query | Keys | V at group g | Shift | g | What it checks |
|---|---|---|---|---|---|---|
| 1 | unit (1, 0, …) | 1 token: −128 | (−128, −1, 0, 127) | 0 | 0 | a single token, signed extremes |
| 2 | all −128 | 16 × all −128 | all −128 | 15 | 15 | the largest score ($2^{20}$); all scores equal |
| 3 | all −128 | 16 × all 127 | all 127 | 0 | 7 | the smallest score |
| 4–6 | all −128 | all −128, all 127 | (1, 2, 3, 4), (−128, 127, −1, 1) | 0, 14, 15 | 3 | the largest possible gap D = 2,088,960; only shift 15 brings it near the table |
| 7 | all 0 | 2 × all 0 | (0, 0, 0, 0), (1, 1, 1, 1) | 0 | 1 | zero scores |
| 8 | unit | 7, then 15 × −18 | (−128 × 4), then 15 × (127 × 4) | 0 | 2 | D = 25 at shift 0: the tail tokens get weight 0 |
| 9 | unit | −8 … 7 (16 tokens) | alternating patterns | 0 | 9 | the maximum is the last key, so no exponent may run early |
| 10 | unit | 0, −19, −20, −21 | (1, 2, 3, 4) and three tie patterns | 3 | 4 | rounded shift: D = 19, 20, 21 give D' = 2, 3 (a tie, rounded up), 3; truncation would give 2, 2, 2 |
| 11 | all 1 | 0, then 48, 47 and 49 components of −1 | (5, −5, 100, −100) and the tie patterns | 5 | 12 | the same ties, spread over all 64 components |
| 12 | unit | 7, −15 | (0 × 4), (8, −8, 7, −9) | 0 | 6 | weights (255, 1), so L = 256 and the output is O/16: O = ±8 are output ties |
| 13 | unit | 7, −15 | (1, −1, 1, −1), (9, −9, 10, −10) | 0 | 14 | O = ±264 are ties; the neighbours test both sides |
| 14–45 | random INT8 | N = 1 … 16 random INT8 keys, 2 cases per N | random INT8 | random 10 … 15 | — | full-range scores (gaps up to about $10^5$); 3 random chunks each (a fresh run and 2 continue runs) |
| 46–77 | random in [−40, 40] | N = 1 … 16 keys in [−40, 40], 2 cases per N | random INT8 | random 4 … 12 | — | SmolLM-like small activations; 1 random chunk |
| 78 | all 0 | 16 × all 0 | all 0 | 0 | chunk 0 | all zero |
| 79 | random | 16 random | 16 random | 13 | every chunk | a whole head: all 64/OUTPUTS chunks from one pass 1 |

All randomness comes from `random.Random(298)` in `run.py`.

## Formal verification

The controller's state machine, SPI pins and output protocol were proven with SymbiYosys,
with the golden datapath blocks in place. The files are in
`test/formal/attention_controller/verif/formal/` (run with `test/formal/run_formal.sh attention_controller`):

- `ctrl_int_props.vh` (internal invariants);
- `ref_ctrl.v` (an independent pin reference);
- `ctrl_miter.sv` and `seq_eq.sby` (equivalence);
- `cover_top.sv` (cover driver);
- `top_props.vh` (the Tiny Tapeout top).

`attention_controller.sv` on this branch differs from the proven RTL in the `exp_lut` instance
and in one removed dead wire. The internal proofs (`fv_int_P`, the covers) run only on a file
whose hash matches the golden. They carry over to this branch through the equivalence check,
**which was rerun on 2026-12-09 and is proven**; see "Status on this branch" below.

### Setup

- **No assumptions.** No `assume`, `restrict` or `anyconst` anywhere. Every input is free at
  every step.
- **Reset-anchored.** Every invariant is guarded by "a reset edge has been seen", so it holds
  from an arbitrary power-up state.
- **Three conditions, stated in the assertions instead of assumed:**
  - **held inputs** `f_h`: `last`, `score_shift` and `cont` are unchanged since the accepted
    start. The top proves that it always holds them (`tp_held`, see
    [../top/test_top_qspi.md](../top/test_top_qspi.md)).
  - **tape assumption T1:** some token of the run has $W \ge 1$.
  - **host rule H1:** a continue run comes only right after a completed run.
- **Engine:** `fv_int_P` is 54 assertions, proven with k-induction at depth 3, for P = 8, 4
  and 2.

### Invariants proven (`fv_int_P`)

Write $P$ for OUTPUTS, $B = \log_2 P$, and $x^-$ for the value at the previous edge.

**The state machine (T1–T10).** These are transition assertions. Each holds after an ordinary
edge that follows a reset.

- `t_reset`: after a reset edge, the state is IDLE, CS# is high, SCK is low, `score_done = 0`,
  the divider is idle and `result = 0`.
- `t_idle_hold`, `t_idle_fresh`, `t_idle_cont`: IDLE without start holds. A start with
  `cont = 0` goes to RESTART with `pos = 0`, token 0 and pass 1. A start with `cont = 1` goes
  straight to SCORE in pass 2, with SCK high and the flash still open.
- `t_restart`: RESTART goes to CMD with `pos = 1` and the flash open.
- `t_cmd_step`, `t_cmd_end`: CMD counts `pos` from 1 to 161, then goes to SCORE with `pos = 0`.
- `t_score_step`, `t_score_value`: a score row is 1024 clocks, with $score\_done = (pos^- = 1023)$.
  In pass 2, the row end goes to VALUE with the score held.
- `t_p1_tok`: at a pass-1 row end, the token becomes $(token^- = last)\ ?\ 0 : token^- + 1$, and
  pass 2 begins exactly when $token^- = last$.
- `t_value_step`, `t_value_next`, `t_value_div`: a V block is $8P$ clocks, during which S, and
  so D, is held. At its end the token goes up by 1, or the machine goes to DIV_START with
  `output_index = 0`.
- `t_ds_wait`, `t_ds_go`: DIV_START waits until $pos \bmod P = output\_index$ (the ring head is
  the component), then starts the divider and goes to DIV_WAIT.
- `t_dw_wait`, `t_dw_done`: DIV_WAIT goes to OUTPUT on `div_done`.
- `t_out_hold`, `t_out_next`: OUTPUT holds until `out_ready`. Then $output\_index + 1$, and back
  to DIV_START, or to IDLE after component P − 1.
- `t_load`: after the 8 load clocks of a row, $S = (second\_pass^-\ ?\ M : 0)$ and M is unchanged.

**The ring phase stays aligned (T9, C3).** In every state except IDLE, RESTART and CMD:

$$
pos \bmod P = (pos^- \bmod P) + 1 \pmod P \qquad \text{(q\_phase)}
$$

A row is 1024 clocks and a V block $8P$ clocks, both multiples of P, so the head of the ring is
always component $pos \bmod P$.

**The SPI pins (S1–S6), at every clock.** These are combinational invariants.

$$
SCK = \big((\text{SCORE} \lor \text{VALUE}) \land pos \equiv 0 \!\!\pmod 4\big) \lor \big(\text{CMD} \land pos \equiv 2 \!\!\pmod 4\big) \qquad \text{(s\_sck)}
$$

$$
IO0_{oe} = \text{CMD} \land pos < 128, \qquad IO0_{oe} \Rightarrow IO0 = \texttt{0x6B000000}\,[31 - \lfloor pos/4 \rfloor] \qquad \text{(s\_oe, s\_mosi)}
$$

$$
CS\# = \lnot flash\_open, \qquad out\_valid = \text{OUTPUT},\quad idle = \text{IDLE},\quad out\_bit = result[11] \qquad \text{(s\_cs, s\_out)}
$$

- `s_cap`: in SCORE and VALUE, the serial bit is the nibble captured at the last SCK rise,
  MSB first, one bit per clock.
- `a_ports`: the pins `idle`, `CS#`, `SCK`, `IO0_oe`, `out_valid`, and `IO0` while driven
  equal the independent segment reference `ref_ctrl.v` at every clock. The relational
  invariants `r_map`, `r_cnt`, `r_tokp`, `r_rend`, `r_ph`, `r_oi` and `r_dw` close its induction.

**Structural invariants of a run:**

- `j_restart`, `j_cmd`, `j_value`, `j_dio`, `j_sdone`: the counters and pass flag allowed in
  each state.
- `j_div` (T10): $(div\_busy \lor div\_done) \iff \text{DIV\_WAIT}$.

**The divider's caller guarantees (discharging divider A1–A2):**

$$
div\_busy \Rightarrow L = L_{\text{accept}} \qquad \text{(a1\_stable: proven with no conditions)}
$$

$$
f_h \land accept \Rightarrow L = \sum_{t=0}^{last} W_t \ \land\ L \ge \max_t W_t \ \land\ \#\text{V blocks} = last + 1 \qquad \text{(a2a\_sum)}
$$

There is no 12-bit wrap: during pass 2 and the V blocks, $\sum W \le 255\,(token + 1) < 4096$
(`l_mirror`, `l_p2`, `l_after`). With tape assumption T1 this gives $L \ge 1$. A3, which says
$\lvert O \rvert \le 16 \cdot 255 \cdot 128 < 2^{19}$, and A4, which says the result is in range,
follow by composing these facts with the proven mac_unit equations. They are not a single
formal item.

**Run bookkeeping under held inputs:**

- `v_tok_le`: $token \le last$;
- `v_cnt_p1`, `v_cnt_p2`, `v_cnt_end`: the V-block count matches the token;
- `v_tok_end`: the token is `last` when the divider starts.

**Weight and output:**

- `q_weight`: W is constant across a V block when the shift is held.
- `o_shift`: with no division completing,
  $result = (out\_shift^- \land \text{OUTPUT}^-)\ ?\ \{result^-[10:0], 0\} : result^-$.

### Equivalence (`seq_eq_P`, `equiv_P`)

The golden and the candidate start in free, independent states. From the first reset they
must have equal `idle`, `CS#`, `SCK`, `IO0_oe` and `out_valid`, equal `IO0` while it is driven,
and equal `out_bit` whenever the golden's divider result is "fresh". `equiv_P` passes if
either EQY or `seq_eq` is proven.

### Negative controls (each must fail, and does)

| Task | Wrong claim |
|---|---|
| `fv_sanity_mosi_8` | the command is 0xEB instead of 0x6B |
| `fv_sanity_cap_8` | the serial bit is IO0 of the nibble instead of IO3 |
| `fv_sanity_sck_8` | SCK is also high at phase 2 of the data clocks |
| `fv_sanity_seq_P` | the miter compares IO0 even while it is released |

### Covers (30, in 9 groups, all reached after a reset)

They were run with abc bmc3 and a deterministic host driver (`cover_top.sv`):

| Group | Scenario | Covers |
|---|---|---|
| g1 | a continue run with all P results | `c_idle_hold`, `c_idle_cont`, `c_score_step`, `c_score_value`, `c_value_step`, `c_value_div`, `c_ds_wait`, `c_ds_go`, `c_dw_wait`, `c_dw_done`, `c_out_hold`, `c_out_next`, `c_out_idle`, `c_out_shift` |
| g2 | a fresh run | `c_idle_fresh`, `c_restart`, `c_cmd_step`, `c_cmd_end`, `c_p1_next`, `c_cs_fall` |
| g3 | pass 1 to pass 2 | `c_p1_last` |
| g4 | the next pass-2 token | `c_value_next` |
| g5 | CS# rise, and resets early in a run | `c_cs_rise`, `c_rst_restart`, `c_rst_cmd`, `c_rst_score` |
| g6 | a reset in VALUE | `c_rst_value` |
| g7 | a reset in DIV_START | `c_rst_ds` |
| g8 | a reset in DIV_WAIT | `c_rst_dw` |
| g9 | a reset in OUTPUT | `c_rst_out` |

### Not proven formally

- The numeric value of each output. It is pinned to the golden by `equiv_P` and checked
  against the Python model by simulation: this testbench, and the contract's `e2e_P`.

### Status on this branch: rerun, and proven

The contract was rerun on 2026-12-09 on this branch's `attention_controller.sv` and
`exp_lut.v`, with the golden datapath snapshot linked in, as the final-assembly run did. The
result is the same as the submission run (rc = 0):

- lint: pass with the existing waiver;
- `e2e_P`: pass at P = 8, 4 and 2;
- `fv_top_8`: proven;
- `seq_eq_P`: proven at P = 8, 4 and 2 (28, 24 and 22 assertions, all lemmas asserted);
- so `equiv_P`: proven at each P;
- `fv_sanity_seq_P`: fails, as it must;
- `eqy_rtl_P`: fails, which is non-gating and the same as in the submission run.

`fv_int_P` and the 30 covers run on the golden. Because this file is proven equivalent to the
golden at the pins, they carry over to it.

## Coverage

Measured with [../coverage/](../coverage/README.md): the unchanged `run.py` vectors on
Verilator with `--coverage`. Each row merges the three seeds; every run passes.

**Code coverage:**

| OUTPUTS | Line | Branch | Expression | Toggle |
|---|---|---|---|---|
| 8 | 42/43 (97.7%) | 83/86 (96.5%) | 55/58 (94.8%) | 2218/2240 (99.0%) |
| 4 | 42/43 (97.7%) | 83/86 (96.5%) | 53/56 (94.6%) | 2054/2076 (98.9%) |
| 2 | 42/43 (97.7%) | 83/86 (96.5%) | 51/54 (94.4%) | 1970/1992 (98.9%) |

Per file at OUTPUTS = 8:

| File | Line | Branch | Expression | Toggle |
|---|---|---|---|---|
| `attention_controller.sv` | 9/10 | 32/32 | 30/30 | 340/340 |
| `divider.v` | 3/3 | 19/22 | 11/14 | 410/418 |
| `exp_lut.v` | 27/27 | 10/10 | none | 208/210 |
| `mac_unit.v` | 2/2 | 20/20 | 10/10 | 902/902 |
| `max_reg.v` | 1/1 | 2/2 | 4/4 | 94/94 |
| `ripple_add.v` | none | none | none | 264/276 |

Every miss is unreachable in this configuration:

- `attention_controller.sv:163`: the `default: state <= IDLE;` arm. All 8 encodings of the
  3-bit state are used, so no state reaches it.
- `divider.v` (3 branches, 3 expressions, 8 toggles): the chip instantiates the divider with
  `CHECK_INVALID = 0`, so `invalid`, `overflow` and `high_quotient` are constant 0, and so is
  the overflow bit `rounded[12]`. The `CHECK_INVALID` selections (lines 45 and 69), the
  `invalid || overflow` arm (line 92), and the `sum_in == -2^19` term (line 79) can therefore
  never be true. In a run, $|S| < 2^{19}$, so the last cannot be true either.
- `exp_lut.v`: `delta_guard[0]` is constant 0.
- `ripple_add.v` (12 toggles, all in the L adder): `b[11:8]` is the zero extension of W, and
  `cin` and `c[0]` are tied to 0.

**Functional coverage** (contract covers as bins; see [../coverage/README.md](../coverage/README.md)).
The figures are the same at OUTPUTS = 8, 4 and 2 except where noted:

| Block | Bins hit | Not hit, and why |
|---|---|---|
| `attention_controller` | **28/30 (93.3%)** | `c_rst_ds`, `c_rst_restart`: case A has no reset phase in DIV_START, and its phase-0 reset does not land in the one-cycle RESTART state. Both are reached formally (cover groups g5 and g7). |
| chip-level covers | **2/2 (100%)** | |
| `divider` (config 00) | **6/11 (54.5%)** | `c_start_busy`, `c_b2b`, `c_shift_busy`, `c_shift_done`: the controller starts the divider only when it is idle, and shifts the result only in OUTPUT, after `done`. `c_max` (result 2047) is out of range, since the result is a weighted average of INT8 in 1/16 steps, so at most 127·16 = 2032. |
| `mac_unit` | **12/18 (66.7%)** | as at block level; see [../blocks/test_mac_unit.md](../blocks/test_mac_unit.md) |
| `ripple_add` (S adder) | **13/16 (81.2%)** | `c_cin_a_ones`, `c_cin_only`, `c_msb_generate` |
| `ripple_add` (L adder) | 3/16 at P = 8 and 4, 4/16 at P = 2 | `cin` and `b[11:8]` are tied to 0 |
| `max_reg` | **14/21 (66.7%)** | the 22-bit extreme bins, which are out of the score range, and `c_preload_update` |
| `exp_lut` | 46/48 base, 335/416 cross (P = 8) or 338/416 (P = 4, 2) | the vectors use only some shift values (no shift 1 or 2). These bins are counted on every cycle, including pass-1 cycles where W is not used, so the block-level figure (47/48 and 416/416) is the one to rely on. |

The four datapath blocks' contract covers are all reached formally, and their function is
proven for all inputs. The lower figures here reflect what the controller can drive, not
gaps in the blocks' verification.
