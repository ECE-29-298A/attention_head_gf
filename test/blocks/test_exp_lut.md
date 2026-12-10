# test_exp_lut.py

Block test for `src/exp_lut.v`, the combinational table that turns a score gap into a softmax
weight.

Run it with `cd test/blocks && make exp_lut`. CI runs it in the "Run block tests" step of
`.github/workflows/test.yaml`.

## What the block computes

The inputs are $D = M - S \ge 0$ (22 bits; below $2^{21}$ for INT8 scores) and a shift
$s \in [0, 15]$. The block rounds the shifted gap half up, then looks up the weight:

$$
D' = \left\lfloor \frac{D + h_s}{2^{s}} \right\rfloor,\qquad
h_s = \begin{cases} 0 & s = 0 \\ 2^{s-1} & s \ge 1 \end{cases}
$$

$$
W = \begin{cases} \operatorname{round}\!\left(255\, e^{-D'/4}\right) & D' \le 24 \\ 0 & D' \ge 25 \end{cases}
$$

`W` is an unsigned 8-bit value. The table runs from 255 at $D' = 0$ to 1 at $D' = 24$.

## How the testbench is built

- **Simulator:** cocotb on Icarus. The top level is `exp_lut` itself, with no clock: the block
  is combinational.
- **Driving:** `check(maximum, score, shift)` sets `D = maximum − score` and `shift`, waits
  1 ns, and compares `W`.
- **Reference:** `expected_weight(D, shift)` evaluates the formula above in Python, with
  `math.exp` and Python's `round`. It returns 0 for $D' \ge 32$; for $D' = 25 \dots 31$ the
  rounded value is already 0, so this agrees with the table.
- **Why (M, S) pairs:** cases are written as (M, S) pairs, because the controller produces
  D that way. The block only sees D.
- **Seed:** `random.Random(29804)`.

The test is named `exp_lut_exhaustive`, but it is **not** exhaustive. It is directed edge cases
plus random spot checks, which is the project's rule for combinational blocks. It makes 13,239
checks in total.

## Test cases

There is one cocotb test, `exp_lut_exhaustive`. Its checks run in this order.

| # | Group | Inputs | Checks |
|---|---|---|---|
| 1 | Every table entry and the cut-off | D = 0 … 32, shift 0 | 33 |
| 2 | D near the maximum, across the score range | maxima: SCORE_MIN + 36, −32768, −257, −32, −1, 0, 1, 31, 32, 255, 256, 32767, 32768, SCORE_MAX (14), plus 200 random maxima; for each, D = 0 … 36 at shift 0 | 7,918 |
| 3 | Large gaps | at M = SCORE_MAX: D = 2,088,960 (the largest possible), $2^{21}-1$, $2^{17}$, 4096, 64, 33, 32, 31, 25, 24; shift 0 | 10 |
| 4 | Rounding ties at every shift | for each shift 0 … 15 and each $D' = 0 \dots 33$: tie $= D' \cdot 2^s + h_s$, and D ∈ {tie − 1, tie, tie + 1} (kept if in range), each at M = SCORE_MAX and at M = SCORE_MIN + D; plus D = 2,088,960 at every shift | 3,278 |
| 5 | Random spot checks | 2,000 triples: S uniform in [SCORE_MIN, SCORE_MAX], M uniform in [S, SCORE_MAX], shift uniform in 0 … 15 | 2,000 |

Groups 2 and 4 repeat the same D values at different maxima. The DUT sees only D, so those
repeats add no new inputs. Group 2 is really 37 distinct D values at shift 0, and group 4 is
1,548 distinct (D, shift) pairs.

## Formal verification

**The function in use was not proven with a property, by design.** The project rule is that
combinational logic gets directed edge cases and spot checks, not a formal proof. What was
done formally for this block (`test/formal/exp_lut/verif/`, run with `test/formal/run_formal.sh exp_lut`):

### 1. EQY equivalence with the golden (REGISTERED = 0, the configuration the chip uses)

`eqy_rtl_r0` proves, for every input:

$$
\forall D \in [0, 2^{22}),\ \forall s \in [0, 15]:\quad W_{\text{candidate}}(D, s) = W_{\text{golden}}(D, s)
$$

with `done = start` in that configuration. This pins a candidate to the golden. The golden's
own function is characterised by the contract's edge/spot item `edge_r0`: 105,418 points per
configuration on Verilator and Icarus 4-state. That item targets these facts, which are
checked, not proven:

- $W > 0 \iff D' \le 24$;
- $D \ge 2^{20} \Rightarrow W = 0$ (this includes $D_{21} = 1$);
- $W(D+1) \le W(D)$ (local monotonicity).

### 2. Property proofs of REGISTERED = 1: these no longer apply

The submitted `exp_lut.v` also had a registered mode (`REGISTERED = 1`, with `clk`, `rst_n`,
`start` and `done`). That mode was sequential, so it was proven with k-induction (depth 4) and
abc pdr, with no assumptions and a free power-up state. **This branch removed that mode**, so
these invariants no longer describe any RTL here. They are recorded for completeness.

The proofs use two references for the weight, both independent of the RTL's shifter:

- $w_A$: compute $D'$ with wide arithmetic, $(D + h_s) \gg s$ on 23 bits, then look it up;
- $w_B$: $D' = \#\{k \in 1..25 : D \ge \theta(s, k)\}$, where $\theta(s, k)$ is the smallest D
  with $D' \ge k$, computed with exact rationals. This form needs no shift and no add.

| Assertion | Invariant (at edge $t+1$, from inputs at edge $t$) |
|---|---|
| `a_step_W` | $W_{t+1} = \lnot rst_t\ ?\ 0 : (start_t\ ?\ w_A(D_t, s_t) : W_t)$ |
| `a_step_done` | $done_{t+1} = rst_t \land start_t$ |
| `a_rst` | $\lnot rst_t \Rightarrow W_{t+1} = 0 \land \lnot done_{t+1}$ |
| `a_load` | $rst_t \land start_t \Rightarrow W_{t+1} = w_A(D_t, s_t) \land done_{t+1}$ |
| `a_hold` | $rst_t \land \lnot start_t \Rightarrow W_{t+1} = W_t \land \lnot done_{t+1}$ |
| `a_seq` | after any reset, $W$ equals $w_B$ of the inputs at the most recent start, or 0 if there was none |

- **Negative controls** (each must fail, and did):
  - `sanity_pu`: W = 0 at power-up;
  - `sanity_trunc`: D' truncated instead of rounded;
  - `sanity_lat0`: zero latency.
- **Covers** (10, all reached): `c_pu_nonzero`, `c_pre_rst_ld`, `c_load_new`, `c_load_zero`,
  `c_hold_diff`, `c_hold3`, `c_rst_start`, `c_b2b`, `c_done_pulse`, `c_w255`.

### Status on this branch: rerun, and proven

`exp_lut.v` has changed since the proven RTL: the parameter and four ports are gone, and some
names were changed. To compare it with the golden, a test-only wrapper
(`exp_lut_shim.v`, not in the repo) adds back the old port list around the new module:

- `clk` and `rst_n` are unused;
- `done = start`, which is the golden's REGISTERED = 0 behaviour;
- D, shift and W are passed straight through.

The contract was then run with `--registered 0`, on 2026-12-09:

- `eqy_rtl`: **proven** (2 partitions). This branch's W is equal to the golden's for every D
  and shift;
- `edge_r0`: pass, 105,418 points on Verilator and Icarus;
- lint: pass with the existing waiver.

The REGISTERED = 1 items do not apply.

## Coverage

Measured with [../coverage/](../coverage/README.md) (Verilator, `--coverage`, the test unchanged).

**Code coverage** of `exp_lut.v`:

- line 27/27 (100%);
- branch 10/10 (100%);
- toggle 206/210 (98.1%);
- no expression points (the file has no multi-term conditions).

The four missed toggles are `D[21]` (rise and fall) and `delta_guard[0]` (rise and fall):

- `delta_guard[0]` is the constant 0 by construction, so it cannot toggle.
- `D[21]` is never set by this test: its random D is below $2^{21}$. In the chip, D is the score
  register S. In pass 1, S holds a raw score, which can be negative, so `D[21]` is set there,
  and it does toggle in the controller and top runs. W is ignored in pass 1, though. W is used
  only in pass 2, where $D = M - q \cdot k \in [0,\ 2{,}088{,}960]$ and $2{,}088{,}960 < 2^{21}$.
  The function for $D \ge 2^{20}$ (W = 0) is checked by the contract's `edge_r0` and pinned by EQY.

**Functional coverage** (bins from `SPEC.md` R1-R4, listed in [../coverage/README.md](../coverage/README.md)):

- base bins: **47/48 (97.9%)**. Every D' from 0 to 24, the zero region, out of range,
  `D[20]`, all 16 shifts, a round-up, a tie, and the carry from D' = 31 to 32. Missing:
  `c_d21`, the same gap as the toggle above;
- shift × D' group cross: **416/416 (100%)**.
