# test_mac_unit.py

Block test for `src/mac_unit.v`: the shared bit-serial MAC, the score register S, the weight
sum L, and the ring of output accumulators. It also exercises `src/ripple_add.v`, which
mac_unit instantiates twice (22 bits for the shared adder, 12 bits for L). `ripple_add` has no
testbench of its own, so its formal proof is described here as well.

To run it:

- `cd test/blocks && make mac_unit` (ring depth `OUTPUTS = 8`, as on the chip);
- `OUTPUTS=4 make mac_unit` or `OUTPUTS=2 make mac_unit` for the other legal depths.

CI runs it in the "Run block tests" step of `.github/workflows/test.yaml`, at `OUTPUTS = 8` only.

## What the block does

Write $P$ for `OUTPUTS` and $b$ for `bit_sel`. The weight of bit $b$ of a two's-complement byte
is:

$$
w(b) = \begin{cases} 2^b & b < 7 \\ -128 & b = 7 \end{cases}
$$

- **Score mode** (`accum_mode = 0`):
  - `load` sets $S \leftarrow 0$ in pass 1 (`subtract = 0`) or $S \leftarrow M$ in pass 2 (`subtract = 1`);
  - each `score_en` cycle adds (pass 1) or subtracts (pass 2) $q_i \cdot k_i[b] \cdot w(b)$;
  - over a 64-dimension row, fed MSB first, pass 1 ends with $S = q \cdot k$ and pass 2 with $S = M - q \cdot k$.
- **Accumulate mode** (`accum_mode = 1`):
  - the ring head $O_0$ takes $W \cdot v[b] \cdot w(b)$ and the ring rotates by one slot every clock;
  - at the first token's bit 7, the slot is loaded instead of added to;
  - L adds W once per token, at `sel = 0` and `bit_sel = 0`.
- **The ring in score mode:** it keeps rotating but bypasses the adder, so the output sums survive the score rows.

## How the testbench is built

- **Simulator:** cocotb on Icarus. The top level is `mac_unit`, built with
  `-Pmac_unit.OUTPUTS=$(OUTPUTS)`. The same value is exported to Python as `OUTPUTS`.
- **Clock and timing:** 10 ns. Each `cycle()` drives every input at a falling edge. It updates
  the Python model, then checks after the rising edge (+1 ns):
  - `S` against `model["score"]`, read as signed;
  - the ring head `O0` against `model["ring"][0]`, read as signed;
  - `L` against `model["weight_sum"]`.
- **Reference model:** a dictionary holding S, L, the P-slot ring and the ring phase. None of
  the DUT's registers has a reset, so every model value starts as `None` (X). A value is
  compared only once the model has loaded it.
- **Model update rules:**
  - S takes the wrapped 22-bit sum or difference;
  - the ring head takes the wrapped 20-bit sum;
  - the head is replaced by 0 before the add when `accum_en ∧ first ∧ bit_sel = 7`;
  - the ring rotates left by one every cycle;
  - L is set or added at phase 0, bit 0;
  - `sel` is always driven with the model's phase, so the head is component `sel`, as in the controller.
- **Every slot gets checked:** only `O0` is a port, but the ring rotates, so every slot passes
  the head and is checked within P cycles.
- **Helpers:**
  - `score_pass(q, k, subtract, M)` does one load cycle, then 8 cycles per component, bit 0 to bit 7.
  - `accumulate_token(W, values, first)` waits for phase 0, then feeds bit planes 7 down to 0,
    with P components per plane.
  - `idle(n)` gives n accumulate-mode cycles with random W, v and `bit_sel`, but `accum_en = 0`.
- **Seed:** `random.Random(29801)`.

## Test cases

There is one cocotb test, `mac_unit_directed_and_random`, which runs four groups in order.

### 1. Directed score cycles (10 cycles)

1. `load = 1`, `subtract = 0`, `score_en = 0`, with qi = ki = −128 and `bit_sel = 7`: S = 0.
2. `score_en = 0`, with qi = ki = 127: S holds.
3. Eight cycles with qi = ki = −128, bits 0 to 7: S = (−128)·(−128) = 16,384. Bit 7 checks the
   −128 weight.

The source comment says "load wins over enable". Every load cycle in this test has
`score_en = 0`, though, so that priority is not exercised here. The formal proof covers it
(R3, cover `c_load_prio`).

### 2. Full 64-dimension scores (64 cases, each with pass 1 and pass 2)

Each case runs a pass-1 row and checks $S = q \cdot k$. Then it picks M uniform in
$[q \cdot k,\ \text{SCORE\_MAX}]$, runs a pass-2 row, and checks $S = M - q \cdot k$. Every
intermediate cycle is checked too.

| Case | q | k | Score |
|---|---|---|---|
| 1 | all −128 | all −128 | 1,048,576, the largest score |
| 2 | all −128 | all 127 | −1,040,384, the smallest score |
| 3 | all 127 | all 127 | 1,032,256 |
| 4 | all 0 | (−128, −1, 1, 127) × 16 | 0 |
| 5–64 | 60 random INT8 vectors | 60 random INT8 vectors | random |

After those, one pass-2 row with q all −128, k all 127 and M = SCORE_MAX gives the largest
possible gap, D = 2,088,960.

### 3. Weighted sums (155 token lists)

Before each list there are 0–5 idle cycles, so it starts at an arbitrary phase over stale ring
values. Then for each token:

1. With probability 1/3, a short score pass runs first: 1–3 random components, random
   `subtract`, random M. This shows that the ring keeps its sums while the shared adder serves
   the score.
2. `accumulate_token` runs, with `first` on token 0 only.
3. Then 0–2 idle cycles.

At the end, there are at least P idle cycles, so every slot passes the head. Then two checks:

- $L = \sum W$;
- for each component c, $O_c = \sum_{\text{tokens}} W \cdot v_c$ (read through the phase).

| List | Tokens | Expected per component |
|---|---|---|
| 1 | 16 × (W = 255, v = −128 everywhere) | −522,240, the most negative O |
| 2 | 16 × (W = 255, v = 127 everywhere) | 518,160, the most positive O |
| 3 | 16 × (W = 0, v = 127, −128 alternating) | 0, and L = 0 |
| 4 | (255, (−128, 127) alternating), then (255, (127, −128) alternating) | −255 |
| 5 | (255, (−1, 1) alternating), then (255, (1, −1) alternating) | 0 |
| 6–155 | 150 random lists: 1–16 tokens, W uniform 0–255, v random INT8 | the weighted sums |

## Formal verification: mac_unit

`mac_unit` is sequential, so it was proven with SymbiYosys. The files are
`pd_flow/modules/mac_unit/verif/formal/mac_props.sv`, `ref_mac_next.v`, `mac.sby`,
`mac_miter.sv` and `seq_eq.sby`, on branch `physical-design`. The logic of `mac_unit.v` is
unchanged since the proven RTL (the diff only adds comments and removes one unused-signal wire).
**The contract was rerun on this branch's file on 2026-12-09, and every item passes**; see
"Status on this branch" below.

### Setup

- **Black box.** The harness uses ports only, so the same harness checks the golden RTL, a
  candidate and a gate netlist.
- **No assumptions.** Every input is free at every step.
- **Free power-up state.** The DUT has no initial value (the `.sby` rejects any `init` on the
  DUT), so S, L and the whole ring start arbitrary. **Every property therefore holds from any
  start state.**
- **Independent reference.** The expected next state comes from `ref_mac_next.v`, written from
  the equations below. It uses signed bit weights and small products. It has no shared adder
  and no `~x + 1` trick.
- **Configurations and engine:** proven at P = 8, 4 and 2 with k-induction (smtbmc/Z3), at
  depth P + 3.

### Invariants proven

Notation:

- $\operatorname{sx}_{20}(x)$ reads x as a 20-bit signed number;
- all results wrap: S mod $2^{22}$, L mod $2^{12}$, ring slots mod $2^{20}$;
- primes are values after the edge, computed from values before it.

Accumulate term and head (R5, R6):

$$
\tau = \begin{cases} W \cdot v[b] \cdot w(b) & accum\_en \\ 0 & \text{otherwise} \end{cases}
\qquad
h = \begin{cases} 0 & accum\_en \land first \land b = 7 \\ \operatorname{sx}_{20}(O_0) & \text{otherwise} \end{cases}
$$

Score register (R1 to R4 and R11), assertion `a_S`, $S_{t+1} = S^{n}_t$:

$$
S' = \begin{cases}
subtract\ ?\ M : 0 & load \\
S + q_i\, k_i[b]\, w(b) \bmod 2^{22} & \lnot load \land score\_en \land \lnot accum\_mode \land \lnot subtract \\
S - q_i\, k_i[b]\, w(b) \bmod 2^{22} & \lnot load \land score\_en \land \lnot accum\_mode \land subtract \\
h + \tau \bmod 2^{22} & \lnot load \land score\_en \land accum\_mode \\
S & \text{otherwise}
\end{cases}
$$

Weight sum (R10), assertion `a_L`, $L_{t+1} = L^{n}_t$:

$$
L' = \begin{cases} \big((first\ ?\ 0 : L) + W\big) \bmod 2^{12} & accum\_en \land sel = 0 \land b = 0 \\ L & \text{otherwise} \end{cases}
$$

Ring (R7 to R9), assertion `a_O0`. The ring turns every clock, so what enters the tail reaches
the head exactly P edges later:

$$
\text{tail}_t = \begin{cases} (h + \tau) \bmod 2^{20} & accum\_mode \\ O_{0,t} & \lnot accum\_mode \end{cases}
\qquad
O_{0,\,t+P} = \text{tail}_t
$$

So in score mode the ring holds its sums whatever `accum_en`, `first`, `W` and `v` are. In
accumulate mode with `accum_en = 0` it also holds, because the tail is just the head.

Over a whole row, these give the pass results (R2, checked in the contract's model self-test):

$$
\text{pass 1: } S = \sum_{i=0}^{63} q_i k_i, \qquad \text{pass 2: } S = M - \sum_{i=0}^{63} q_i k_i
$$

**Equivalence with the golden (R16), `seq_eq`.** The golden and the candidate both start in
free, independent states and get the same inputs. Observers track which golden outputs have
become functions of the inputs alone:

- `fresh_s` is set by `load`;
- `fresh_l` is set by an L update with `first`;
- `fresh_ring[j]` follows a slot that was written from a fresh head or by a first-token load.

The assertion is:

$$
(fresh_s \Rightarrow S^c = S^g) \land (fresh_l \Rightarrow L^c = L^g) \land (fresh_{ring}[0] \Rightarrow O_0^c = O_0^g)
\qquad \text{(a\_eq)}
$$

`equiv_P` passes if either `eqy_rtl_P` (EQY, names matched) or `seq_eq_P` is proven.

### Negative controls (each must fail, and does)

| Task | Wrong claim |
|---|---|
| `sanity_sign_8` | the reference gives bit 7 the weight +128 |
| `sanity_lsel_8` | the L update ignores the `sel = 0` condition |
| `sanity_delay_8` | O0 is checked P − 1 edges after the tail instead of P |
| `fv_sanity_seq_P` | the miter claims the candidate's S is the golden's S + 1 |

### Covers (18, all reached, depth P + 3)

- **Score side:**
  - `c_load0`, `c_loadM_min`: the two load forms;
  - `c_load_prio`: load wins over `score_en`;
  - `c_sc_b7_add`, `c_sc_b7_sub`, `c_sc_b0_neg`: the bit-7 and bit-0 signs;
  - `c_sc_wrap`: S wraps;
  - `c_sc_hold`: S holds;
  - `c_sc_in_acc`: `score_en` in accumulate mode.
- **Accumulate side:**
  - `c_acc_load`: a first-token load followed to the head, value −255·128;
  - `c_acc_add`: an add followed to the head;
  - `c_acc_neg`: a negative head;
  - `c_hold_score`: the ring holds while scoring.
- **L:**
  - `c_L_first`, `c_L_add`, `c_L_wrap`: L is loaded, added to, and wraps;
  - `c_L_sel_hold`, `c_L_bit_hold`: L holds when `sel ≠ 0` or `bit_sel ≠ 0`.

### Not covered formally

- Formal is 2-state, so X is checked only in simulation.
- `fv_spec` constrains $O_0(t)$ only for $t \ge P$.

## Formal verification: ripple_add

`ripple_add` is combinational. It was proven before the project's "edge cases for
combinational logic" rule, and the proof is kept. The harness is
`pd_flow/modules/ripple_add/verif/formal/ripple_add_props.sv`, on branch `physical-design`.

### Setup

- **No assumptions.** All inputs are free.
- **Behavioural reference:** the $(N+1)$-bit sum. The RTL's full-adder chain is not used.
- **Engines:** proven with smtbmc/Z3 for $N \in \{1, 2, 3, 4, 5, 7, 8, 12, 16, 22, 32, 64\}$, and
  also with abc pdr for N = 12 and N = 22. The chip uses N = 22 and N = 12.

### Invariants proven

$$
\forall a, b \in [0, 2^N),\ c_{in} \in \{0,1\}:\quad s = (a + b + c_{in}) \bmod 2^N
\qquad \text{(a\_sum, R1/R2: the carry out is dropped)}
$$

$$
\forall a, x \in [0, 2^N):\quad \operatorname{ripple\_add}(a,\ \lnot x,\ 1) = (a - x) \bmod 2^N
\qquad \text{(a\_sub, R4: how mac\_unit subtracts)}
$$

### Negative control and covers

- **Negative control:** `sanity_n12` and `sanity_n22` assert `s == a + b`, ignoring
  $c_{in}$. Both must fail, and do.
- **Covers** (16 per N, all reached, run at N = 1, 4, 8, 12, 22 and 32):
  - carries: `c_overflow_wrap`, `c_no_overflow`, `c_full_propagate`, `c_propagate_nocin`,
    `c_cin_a_ones`, `c_max_inputs`, `c_msb_generate`;
  - inputs: `c_all_zero`, `c_cin_only`;
  - subtraction: `c_sub_borrow`, `c_sub_zero`;
  - the output itself: `c_s_zero_wrap`, `c_s_ones_wrap`, `c_s_msb_by_carry`, `c_s_chain_n`,
    `c_s_sub_minus1`.

### Status on this branch: rerun, and proven

Both contracts were rerun on this branch's files on 2026-12-09:

- `ripple_add`: 68 items, all ok;
- `mac_unit`: 30 items, all ok. That is `fv_spec` at P = 2, 4 and 8, all 18 covers reached,
  every negative control failing as it must, and `eqy_rtl` and `seq_eq` against the golden
  proven at each P. The same 30 items also pass with this branch's `ripple_add.v` linked in
  place of the golden one.

## Coverage

Measured with [../coverage/](../coverage/README.md) (Verilator, `--coverage`, the test unchanged,
OUTPUTS = 8).

**Code coverage:**

| File | Line | Branch | Expression | Toggle |
|---|---|---|---|---|
| `mac_unit.v` | 2/2 | 20/20 | 10/10 | 902/902 |
| `ripple_add.v` (both instances) | none | none | none | 264/276 (95.7%) |
| total | 100% | 100% | 100% | 1166/1178 (99.0%) |

All 12 missed toggles are in the 12-bit L adder (`l_adder`). Its `b[11:8]` is the zero
extension of the 8-bit W, its `cin` is tied to 0, and so `c[0]` is too. None of these can
toggle in any use of `mac_unit`.

**Functional coverage** (the contract's covers as bins; full list in
[../coverage/README.md](../coverage/README.md)):

- `mac_unit`: **12/18 (66.7%)**. Hit: `c_load0`, the score bit-7 add and subtract, `c_sc_b0_neg`,
  `c_sc_hold`, `c_acc_load`, `c_acc_add`, `c_acc_neg`, `c_L_first`, `c_L_add`, `c_L_sel_hold`,
  `c_L_bit_hold`. Not hit:
  - `c_load_prio` (load and `score_en` together), `c_sc_in_acc` (`score_en` in accumulate
    mode) and `c_hold_score` (`accum_en` in score mode). These are control combinations the
    controller never drives, and the test drives only the controller's sequences;
  - `c_loadM_min` ($M = -2^{21}$) and `c_sc_wrap` (S overflows). These are outside the INT8
    range: the largest |score| is $64 \cdot 128^2 = 2^{20}$;
  - `c_L_wrap` (L passes 4095). This cannot be reached in the test or in the chip. A list has
    at most 16 tokens, each with $W \le 255$, so $L \le 4080$.
- `ripple_add`, 22-bit S adder: **11/16 (68.8%)**. Not hit: `c_cin_a_ones`, `c_cin_only`,
  `c_max_inputs`, `c_msb_generate`, `c_propagate_nocin`. These need particular operand pairs
  (for example a = all ones with b = 0 and a carry in) that these tests do not produce.
- `ripple_add`, 12-bit L adder: **6/16 (37.5%)**. Most bins need `b[11:8] ≠ 0` or `cin = 1`,
  and both are tied off (see the toggle note above).

Formally, all 18 `mac_unit` covers and all 16 `ripple_add` covers are reached with free inputs.
The function is proven for all inputs (`fv_spec`, `a_sum`, `a_sub`), so the gaps above are in
simulation only.
