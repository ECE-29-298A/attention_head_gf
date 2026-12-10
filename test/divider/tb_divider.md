# tb_divider.sv and run.py

Block test for `src/divider.v`, the sequential divider that turns an accumulated output O and
a weight sum L into one 12-bit result: INT8 with 4 fractional bits.

Run it with `python test/divider/run.py`. Verilator is required. CI runs it in the
"Run divider block test" step of `.github/workflows/test.yaml`.

## What the block computes

The divider has two operands: S = `sum_in` (signed, 20 bits) and L = `denominator` (unsigned,
12 bits). It rounds $16 \cdot S / L$ to the nearest integer, with ties away from zero:

$$
m = \left\lfloor \frac{32\,\lvert S\rvert + L}{2L} \right\rfloor,\qquad
\text{result} = \operatorname{sign}(S)\cdot m
$$

A request is valid when all of these hold:

- $L \ne 0$;
- $S \ne -2^{19}$;
- $m \le 2047$ for $S \ge 0$, or $m \le 2048$ for $S < 0$.

The timing:

- a request is accepted on a `start` edge while idle;
- the result appears exactly 24 edges later, with a one-cycle `done`;
- `busy` is high for the 24 cycles in between;
- `shift` moves `result` left by one, so the result goes out serially, MSB first.

The testbench instantiates `divider` **without parameters**, so it tests the defaults:
`LATCH_DENOMINATOR = 1` and `CHECK_INVALID = 1`. With those, an invalid request returns 0 and
the denominator is sampled at the accept edge. **The chip uses 0/0**: the denominator is read
live, and invalid requests are never produced. That configuration is covered by the formal
proof and by the controller test.

## How the testbench is built

The test has two parts: a Python generator and a SystemVerilog testbench.

**`run.py` (the generator):**

- Builds the vector list from the cases below. Each expected value comes from
  `divide_round()` in `python/src/attention_model.py`, the model the chip must match. Invalid
  requests are listed by hand with expected value 0.
- Writes one line per vector, "numerator denominator expected", to a temporary file.
- Computes the vector count and a 32-bit hash: $h \leftarrow (h \cdot 31 + x) \bmod 2^{32}$ over
  every field.
- Builds `tb_divider` with Verilator (`--binary --timing --assert`) and passes the file, the
  count and the hash as plusargs.

**`tb_divider.sv` (the testbench):**

- 10 ns clock. Inputs change at falling edges.
- Reads the vectors with `$fscanf` and recomputes the count and the hash. At the end it requires
  `$feof`, the same count and the same hash. This proves that every generated vector was read
  in full and none was misread. `$fscanf`'s end-of-file return value is not used, because
  Verilator versions disagree on it.
- A 1 s simulated-time watchdog stops a hung run.

**`check(value, divisor, expected, disturb)`**, run once per vector:

1. Asserts the divider is not busy, then sets `sum_in`, `denominator` and `start = 1` for one
   edge.
2. After that edge, requires `busy = 1` and `done = 0`.
3. For the next 24 edges, overwrites the inputs with junk (`sum_in = 0x01234`,
   `denominator = 3`). This checks that the operands were latched.
4. After edges 1–23, requires `busy = 1`, `done = 0`, and `result` unchanged from before the
   request.
5. After edge 24, requires `busy = 0`, `done = 1`, and `result == expected`.

With `disturb = 1` (every 97th vector), step 3 also raises `start` at edges 3, 23 and 24 (busy
starts must be ignored) and `shift` at edge 24 (the completion must win over the shift).

## Test cases

### A. Reset and abort (24 cases, before any vector)

For each delay d = 0 … 23:

1. Start a division of −522,240 / 4080.
2. Wait d cycles, then reset for 2 cycles. The reset must leave `busy = 0`, `done = 0` and
   `result = 0`.
3. Watch 26 more cycles. There must be no stale `done` and `result` must stay 0.
4. Run `check(−1, 2, −8)`: −1/2 = −0.5, which is −8 sixteenths.

This aborts the division at every stage, including the rounding stage.

### B. Vectors (1,099,545 in total)

| # | Group | Vectors | Count |
|---|---|---|---|
| 1 | Every denominator | for every L = 1 … 4095, the numerators −128·L, 127·L, 0, −1, 1, ⌊L/2⌋, ⌊L/2⌋+1, −⌊L/2⌋, −(⌊L/2⌋+1) (duplicates removed). These are the INT8 ratio limits, zero, near zero, and the rounding threshold. | 36,847 |
| 2 | Every numerator at the largest L | for L = 4080 (16 tokens × 255), every numerator from −128·4080 to 127·4080 | 1,040,401 |
| 3 | Every output rounding tie | for L = 32 the result is round(S/2), so every odd S is a tie. Magnitudes 2k+1 and 2k+1 ± 1 for k = 0 … 2048, both signs, keeping only valid requests | 12,287 |
| 4 | Random | L uniform in 1 … 4080, S uniform in [−128·L, 127·L] (seed 298) | 10,000 |
| 5 | Invalid, expected 0 | (0, 0), (123, 0), (−123, 0): L = 0. (−524288, 4095): S = −2^19. (524287, 1), (−524287, 1), (256, 2), (−259, 2): out of range. (4095, 32) and (−4097, 32): they round to 2048 and −2049, one step outside 12 bits. | 10 |

Group 2 sweeps every value of one numerator slice, about 1.04 M vectors.

### C. Extra checks on some vectors

| Which vectors | Extra check |
|---|---|
| every 97th | busy starts at edges 3, 23 and 24, and a shift at the completion edge (see `disturb` above) |
| every 101st | 4 idle cycles after `done`: `result` holds, `busy = 0`, and `done` was only a 1-cycle pulse |
| every 103rd | 13 single shifts: after shift k, `result == expected << k` (12 bits), so the 12 result bits go out MSB first and then zeros come in |

All other vectors start immediately in the `done` cycle. That tests back-to-back requests.

## Formal verification

The divider is sequential, so it was proven with SymbiYosys. The files are
`test/formal/divider/verif/formal/divider_props.sv`, `ref_divider_seq.v`, `divider.sby`,
`divider_miter.sv` and `seq_eq.sby` (run with `test/formal/run_formal.sh divider`). `src/divider.v` has not
changed since the submission (`ca67175f`), and the contract was rerun on it on 2026-12-09.

**Which proof covers which file.** The contract's golden is an earlier divider. The
submitted `src/divider.v` is an optimised version of it, with renamed and merged registers. So
the proofs split in two:

- **On the current file:**
  - the protocol (`proto_00/11` by k-induction, `pdr_proto_00/11` by abc pdr);
  - every negative control;
  - the covers;
  - sequential equivalence with the golden (`seq_eq_00/11`, so `equiv_00/11`).
- **On the golden only:**
  - the result proof `a_comp` (`result_00/11`). Its white-box loop lemmas name the golden's
    registers (`state`, `quotient`, ...), which the current file does not have, so on the
    current file this item reports "unsupported";
  - EQY (`eqy_rtl_00/11`) cannot match the renamed registers, and fails on the current file.
    Both items are non-gating, and the final-assembly run of the submission gives exactly the
    same result.

The result of the current file is therefore proven in two steps: the golden satisfies `a_comp`,
and the current file is cycle-for-cycle equivalent to the golden (`seq_eq`).

### Setup

- **Two configurations:**
  - **00** is `LATCH_DENOMINATOR = 0, CHECK_INVALID = 0`, the configuration the chip uses;
  - **11** is the defaults, the configuration this testbench uses.
- **No assumptions.** `clk`, `rst_n`, `start`, `sum_in`, `denominator` and `shift` are free at
  every step.
- **Free power-up state.** The DUT has no initial value. Everything is asserted from the first
  reset edge on (`seen`), whatever the power-up state was.
- **The caller's guarantees are conditions, not assumptions.** At 00, a completion's value is
  specified only when the request satisfies A1–A4: L is stable for the 25 edges, $L \ge 1$,
  $S \ne -2^{19}$, and the result is in range. The assertion is conditioned on these, so
  everything else is still proven for all inputs. The controller proof discharges A1–A4 (see
  [../controller/tb_controller.md](../controller/tb_controller.md)).

### Invariants proven

The harness keeps a counter `cnt` of edges since the accept edge (0 when idle):

$$
cnt' = \begin{cases} 0 & \lnot rst\_n \\ start & cnt = 0 \\ 0 & cnt = 24 \\ cnt + 1 & \text{otherwise} \end{cases}
$$

$$
accept = rst\_n \land cnt = 0 \land start, \qquad complete = rst\_n \land cnt = 24
$$

The protocol, proven for any data (tasks `proto_00` and `proto_11` with k-induction at depth 28,
and `pdr_proto_00` and `pdr_proto_11` with abc pdr):

| Assertion | Invariant | Requirement |
|---|---|---|
| `a_cnt` | $cnt \le 24$ | harness consistency |
| `a_busy` | $busy \iff cnt \ne 0$ | R4–R6: latency 24, busy for 24 cycles, busy starts ignored |
| `a_done` | $done_{t+1} = complete_t$ | R4–R5: a one-cycle `done` exactly 24 edges after accept |
| `a_rst` | $\lnot rst\_n_t \Rightarrow result_{t+1} = 0 \land \lnot done_{t+1} \land \lnot busy_{t+1}$ | R11: reset, and abort |
| `a_shift` | $rst\_n_t \land \lnot complete_t \land shift_t \Rightarrow result_{t+1} = \{result_t[10:0], 0\}$ | R9: serial shift |
| `a_hold` | $rst\_n_t \land \lnot complete_t \land \lnot shift_t \Rightarrow result_{t+1} = result_t$ | R8: hold |

The result, against an independent sequential reference `ref_divider_seq.v` (tasks
`result_00` and `result_11`, k-induction):

$$
rst\_n_t \land complete_t \land spec_t \Rightarrow result_{t+1} = \begin{cases} \operatorname{sign}(S)\cdot m & \text{valid} \\ 0 & \text{invalid (config 11 only)} \end{cases}
\qquad \text{(a\_comp: R1, R2, R3, R10, R12)}
$$

Here $spec_t$ is always true at 11. At 00 it means the request satisfies A1–A4. S is
`sum_in` at the accept edge. L is `denominator` at the accept edge (11), or the stable value
(00). The assertion applies whatever `shift` is, so it also proves that a completion overrides
a shift.

**The loop invariant of the restoring division** (white-box lemmas, proven together with
`a_comp`; they make it inductive). Let $c = cnt \in [1, 24]$, $sh = 24 - c$, and let $Z$ be
the dividend aligned for the division. Let $rs$ and $qs$ be the reference's partial remainder
and quotient. Then:

$$
\text{quotient} = \big((Z \ll (c-1)) \mid (qs \gg sh)\big)[22:0],\qquad
\text{remainder} = rs \gg sh,\qquad
(rs \gg sh) < L
$$

The reference's own state also satisfies:

- $qs \land (2^{sh}-1) = 0$ (no quotient bit is set early);
- $(rs \oplus Z) \land (2^{sh}-1) = 0$ (the bits not yet processed are untouched);
- $qs_{23} = 0$.

The control registers follow the counter:

- `state` is idle at $c = 0$, dividing at $1 \le c \le 23$, and rounding at $c = 24$;
- $\text{step} = c - 1$;
- `negative` equals the sign of S;
- at 11 only, `divisor` equals L and `invalid` equals $L = 0 \lor S = -2^{19}$.

**Equivalence with the golden (`seq_eq`).** The golden and the candidate are anchored at the
first reset edge. They are compared with a 30-cycle base case plus k-induction, using lemmas
that are asserted, never assumed. `equiv_00` and `equiv_11` pass if either EQY or `seq_eq`
is proven.

### Negative controls (each must fail, and does)

| Task | Wrong claim |
|---|---|
| `sanity_pu_00` | the power-up state is the reset state (result 0, not busy) |
| `sanity_lat_11` | `done` comes at latency 23 |
| `sanity_round_00`, `sanity_round_11` | the result is truncated instead of rounded |
| `sanity_stab_00` | at 00, the result is right even if the denominator moved during the division (this shows A1 is needed) |
| `fv_sanity_seq_00/11` | the miter's own negative control |

### Covers (all reached, depth 30)

- **Power-up:** `c_pu_busy` and `c_pu_result` (the state really is free).
- **Results:**
  - `c_done_pos`, `c_done_neg`: a positive and a negative result;
  - `c_max`, `c_min`: the results 2047 and −2048;
  - `c_tie_neg`: −x.5 rounds away from zero.
- **Protocol:**
  - `c_start_busy`: a start while busy;
  - `c_shift_busy`: a shift while busy;
  - `c_shift_done`: a shift at the completion edge;
  - `c_b2b`: a start in the `done` cycle;
  - `c_abort`: a reset while busy;
  - `c_hold`: a nonzero result held.
- **Configuration 11 only:** `c_invalid` (an overflow or $S = -2^{19}$ completes) and
  `c_lzero` (L = 0 completes).
- **Configuration 00 only:** `c_unspec`, a completion outside A1–A4. This shows the condition
  on `a_comp` is not vacuously true.

### Also in the contract (not formal)

- Edge/spot simulation: `edge_00` with 6,066 points and `edge_11` with 7,353.
- A check of the reference against the exact-integer model: `refcheck`.
- Lint and structure checks.

## Coverage

Measured with [../coverage/](../coverage/README.md): the same `run.py` vectors (1,099,545) and
reset/abort cases, on Verilator with `--coverage`; the test passes.

**Code coverage** of `divider.v` (configuration 11):

- line 5/5 (100%);
- branch 24/26 (92.3%);
- expression 16/16 (100%);
- toggle 444/444 (100%).

The two missed branches are the `else` arms of the `CHECK_INVALID ? ... : ...` selections at
lines 45 and 69. `CHECK_INVALID` is a parameter, fixed at 1 here, so those arms cannot be
reached in this configuration. Configuration 00 is the one the chip uses, and it is measured
by the controller and top tests.

**Functional coverage: 12/13 bins (92.3%).** The bins are the contract's covers for
configuration 11, less the two power-up covers. Hit:

- results: `c_done_pos`, `c_done_neg`, `c_max`, `c_min`, `c_tie_neg`;
- protocol: `c_start_busy`, `c_shift_done`, `c_b2b`, `c_abort`, `c_hold`;
- invalid requests: `c_invalid`, `c_lzero`.

Not hit: `c_shift_busy`, a shift in the middle of a division that moves the held result. The
testbench raises `shift` in only two places: at the completion edge (`tb_divider.sv` line 32,
which is `c_shift_done`) and after `done` for the serial read-out (line 83). It never raises it
mid-division. The protocol proof `a_shift` covers this case for all inputs, and `fv_cover_11`
reaches the cover.

In configuration 00, inside the chip, 6/11 bins are hit; see
[../controller/tb_controller.md](../controller/tb_controller.md).
