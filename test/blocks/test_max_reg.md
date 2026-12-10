# test_max_reg.py

Block test for `src/max_reg.v`, the 22-bit signed running-maximum register that holds M, the
largest score of a query.

Run it with `cd test/blocks && make max_reg`. CI runs it in the "Run block tests" step of
`.github/workflows/test.yaml`.

## What the block does

At each rising edge of `clk`:

$$
M \leftarrow \begin{cases} S_{in} & \text{if } en \land (first \lor S_{in} >_s M) \\ M & \text{otherwise} \end{cases}
$$

Here $>_s$ is a signed 22-bit compare. There is no reset: `first` loads the first score of a
query unconditionally, so no sentinel value is needed. Before the first load, M is unknown.

## How the testbench is built

- **Simulator:** cocotb on Icarus. The top level is `max_reg` itself, with no `tb.v` wrapper.
  The block Makefile also compiles `ripple_add.v`; it is not used here.
- **Clock:** 10 ns. Each `cycle()` drives `first`, `en` and `S_in` at a falling edge, waits for
  the rising edge, waits 1 ns more, and then checks M.
- **Reference model:** a Python variable `expected_maximum`. It starts as `None`, because the
  register has no reset and is unknown (X) until it is first loaded. The model applies the
  equation above in the same cycle as the DUT. After the first load, every cycle checks
  `M.to_signed() == expected_maximum`.
- **Score range:** the range of real 64-dimension INT8 dot products:
  - `SCORE_MIN = −1,040,384` $= 64 \cdot (-128 \cdot 127)$;
  - `SCORE_MAX = 1,048,576` $= 64 \cdot (-128)^2$.
- **Seed:** `random.Random(29802)`, so every run is the same.

## Test cases

There is one cocotb test, `max_reg_directed_and_random`, which runs three groups in order.

### 1. Directed sequence (9 cycles)

| # | first | en | S_in | Expected M | What it checks |
|---|---|---|---|---|---|
| 1 | 1 | 0 | SCORE_MAX | (unknown) | `first` without `en` does nothing. See the note below. |
| 2 | 1 | 1 | SCORE_MIN | SCORE_MIN | first load of the most negative score |
| 3 | 0 | 1 | −30,000 | −30,000 | a larger score replaces M |
| 4 | 0 | 0 | SCORE_MAX | −30,000 | hold when `en = 0`, even with a larger input |
| 5 | 0 | 1 | −30,000 | −30,000 | a tie keeps M |
| 6 | 0 | 1 | SCORE_MAX | SCORE_MAX | the largest score |
| 7 | 0 | 1 | −60,000 | SCORE_MAX | M never decreases |
| 8 | 1 | 1 | SCORE_MIN | SCORE_MIN | `first` loads even a smaller score |
| 9 | 0 | 1 | 0 | 0 | the update works after a reload |

Note on case 1: M is still unknown in that cycle, so the test checks nothing there. Its claim
("first without enable does nothing") is not actually observed by this test. The formal proof
covers it (`a_hold`, cover `c_en0_first`).

### 2. Random queries (800 queries)

For every query length N = 1 … 16, there are 50 queries:

1. N scores, each uniform in [SCORE_MIN, SCORE_MAX], one per cycle, with `en = 1` and
   `first = 1` on the first score only.
2. One idle cycle (`en = 0`, `S_in = SCORE_MAX`), in which M must hold.
3. A model self-check: `expected_maximum == max(scores)`.

The DUT is compared with the model on every cycle.

### 3. Random cycles (1,000 cycles)

Each cycle has `first` with probability 1/13, `en` with probability 1/2, and a uniform score.
This mixes loads, updates, holds and ties without following any controller pattern.

## Formal verification

`max_reg` is sequential, so it was proven with SymbiYosys. The harness is
`test/formal/max_reg/verif/formal/max_reg_props.sv` (and `max_reg.sby`); run it with
`test/formal/run_formal.sh max_reg`. **The full contract was rerun on this branch's `src/max_reg.v` on
2026-12-09: 17 items, all ok** (see [../README.md](../README.md)).

### Setup

- **No assumptions.** `clk`, `first`, `en` and `S_in` are free at every step.
- **Free power-up state.** The DUT's M has no initial value. The `.sby` script rejects any
  `init` attribute outside the harness, so the solver picks an arbitrary 22-bit power-up M.
- **Two independent compare references.** Neither uses the RTL's `S_in > M`:
  - offset binary: $a >_s b \iff (a \oplus 2^{21}) >_u (b \oplus 2^{21})$;
  - sign of the 23-bit difference: $a >_s b \iff \operatorname{sign}\big(\operatorname{sext}_{23}(b) - \operatorname{sext}_{23}(a)\big) = 1$.
- **Engines.** Each group is proven twice: by k-induction (smtbmc/Z3, depth 4) and by abc pdr (IC3).

### Invariants proven

Write $M_t$ for M after $t$ edges, and $f_t, e_t, s_t$ for the inputs sampled at edge $t$.

**Group STEP (R1 to R6): the next-state relation, from any $M_t$.**

$$
M_{t+1} = \begin{cases} s_t & e_t \land (f_t \lor s_t >_s M_t) \\ M_t & \text{otherwise} \end{cases}
\qquad \text{(a\_step)}
$$

The same relation is also asserted split into cases:

- `a_hold`: $e_t = 0 \Rightarrow M_{t+1} = M_t$;
- `a_first`: $e_t \land f_t \Rightarrow M_{t+1} = s_t$;
- `a_gt`: $e_t \land \lnot f_t \land s_t >_s M_t \Rightarrow M_{t+1} = s_t$;
- `a_le`: $e_t \land \lnot f_t \land s_t \le_s M_t \Rightarrow M_{t+1} = M_t$ (this includes a tie).

Because $M_{t+1}$ depends only on step-$t$ values, this also proves that there is no
combinational path from an input to M.

**Group SEQ (R7): the sequence meaning, against a shadow model.**

Let $\tau$ be the most recent edge with $e_\tau \land f_\tau$. For every $t > \tau$:

$$
M_t = \max_{s}\{\, s_u : \tau \le u < t,\ e_u = 1 \,\}
\qquad \text{(a\_seq)}
$$

$$
\lnot(e_t \land f_t) \Rightarrow M_{t+1} = M_t \ \lor\ (M_{t+1} = s_t \land s_t >_s M_t)
\qquad \text{(a\_mono: M never decreases without a first load)}
$$

$$
M_{t+1} \in \{ M_t,\ s_t \}
\qquad \text{(a\_src: M only ever takes a value from } S_{in}\text{)}
$$

**Group POWERUP (R8): independence from the power-up value.**

Take two copies of the DUT with independent arbitrary power-up values $M^a_0 \ne M^b_0$ and
the same inputs. Then:

$$
t > \tau \Rightarrow M^a_t = M^b_t \qquad \text{(a\_pu)}
$$

### Negative controls (each must fail, and does)

| Task | Wrong claim | Why it must fail |
|---|---|---|
| `sanity_unsigned` | the next state uses an **unsigned** compare | negative scores would order wrongly |
| `sanity_pu` | $M^a = M^b$ from step 0 | the power-up values really are free |

### Covers (23, all reached, depth 10)

These show that every antecedent above can actually happen.

- **One step:**
  - `c_first_lower`: first loads a smaller value;
  - `c_first_equal`: first loads an equal value;
  - `c_gt_update`: a greater score updates M;
  - `c_tie_hold`: a tie holds;
  - `c_lt_hold`: a smaller score holds;
  - `c_en0_greater`: `en = 0` holds against a greater input;
  - `c_en0_first`: `first` with `en = 0` holds.
- **Signed corners:**
  - `c_neg_vs_pos`, `c_pos_vs_neg`;
  - `c_max_over_min`, `c_min_vs_max`;
  - `c_min_tie`, `c_max_tie`;
  - `c_zero_over_m1`, `c_m1_vs_zero`;
  - `c_min_over_max_first`.
- **Sequences:**
  - `c_seq3_not_last`: the max is not the last score;
  - `c_reload_lower`: a second first load with a lower score;
  - `c_hold4`: four held cycles;
  - `c_preload_update`: an update before any first load;
  - `c_ctrl_pattern`: after an `en = 0` gap, a later key raises M.
- **Power-up:**
  - `c_pu_differ`: the two copies start different;
  - `c_pu_converge`: they become equal at a first load.

### Also in the contract (not formal)

- Static checks: ports, 22 positive-edge flops on `clk`, no reset, no latch, Verilator lint clean.
- EQY of the GF180 netlist against the golden RTL.
- Simulation items (`vec`, `sim_ctrl`, `sim_free`, `sim_onestep`, `sim_powerup`).

## Coverage

Measured with [../coverage/](../coverage/README.md) (Verilator, `--coverage`, the test unchanged).

**Code coverage** of `max_reg.v`: line 1/1, branch 2/2, expression 4/4, toggle 94/94 (all 100%).

**Functional coverage: 12/21 bins (57.1%).** The bins are the contract's 23 formal covers,
less the two power-up covers, which need two DUT copies. Hit: `c_first_lower`, `c_gt_update`,
`c_tie_hold`, `c_lt_hold`, `c_en0_greater`, `c_en0_first`, `c_neg_vs_pos`, `c_pos_vs_neg`,
`c_seq3_not_last`, `c_reload_lower`, `c_hold4`, `c_ctrl_pattern`. Not hit:

- five bins need the 22-bit extremes $2^{21}-1$ or $-2^{21}$: `c_max_over_min`,
  `c_min_vs_max`, `c_min_tie`, `c_max_tie`, `c_min_over_max_first`. Every score in this test
  is in [SCORE_MIN, SCORE_MAX], about $\pm 2^{20}$, which is the range a real score can take.
  So these bins cannot be reached in the test or in the chip;
- `c_zero_over_m1` and `c_m1_vs_zero` need the exact pair 0 and −1, and `c_first_equal` needs a
  first load equal to the current M. These can happen, but the uniform random scores make them
  very unlikely;
- `c_preload_update`: an update before any first load. The first `en = 1` cycle of the test
  (directed case 2) already has `first = 1`.

All 23 are reached formally (`fv_cover`), and the compare is proven for all inputs, so these
gaps are in the simulation only. At controller and chip level, 14/21 are hit; see
[../controller/tb_controller.md](../controller/tb_controller.md).
