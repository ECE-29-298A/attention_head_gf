# attention_controller: expected behaviour (Agent 2, written before reading `verif/`)

Sources: `snapshot/attention_controller.sv` (SHA-256 `0cb0268f…`), its submodules
(`mac_unit.v`, `max_reg.v`, `exp_lut.v`, `divider.v`, `ripple_add.v`), and `snapshot/project.v`
(`f1b260e4…`, the TT top: `rst_n && ena`). Parameter `OUTPUTS = 8` (shipped), `P = 3`.
Notation: cycle `t` is the interval before rising edge `t+1`. "At an edge" means the rising edge
that ends the cycle. All numbers are for `OUTPUTS = 8` unless written with `OUTPUTS`.

## 1. Interface

Inputs `clk, rst_n, start, last[3:0], score_shift[3:0], cont, spi_io[3:0], out_ready, out_shift`.
Outputs `idle, spi_cs_n, spi_sck, spi_mosi, spi_mosi_oe, out_valid, out_bit`. Parameter `OUTPUTS`
(2, 4, 8; default 8). Pins in the TT top: `uio_out = {11, 00, spi_sck, 0, spi_mosi, spi_cs_n}`,
`uio_oe = {11, 00, 1, 0, spi_mosi_oe, 1}`, `uo_out = {0…, out_valid (DRDY), out_bit (MISO)}`.
`idle` is internal to the chip but gates the config shift chain, so it is behaviour too.

## 2. Reset, power-up, unreset registers

R1 Reset is synchronous, active low, highest priority. One reset edge gives, in the next cycle:
`state = IDLE` (so `idle = 1`, `out_valid = 0`, `spi_mosi_oe = 0`), `flash_open = 0`
(`spi_cs_n = 1`), `spi_sck = 0`, `score_done = 0`; the divider gets the same `rst_n` (`busy = 0`,
`done = 0`, `result = 0`, so `out_bit = 0`). A run in progress is aborted and the flash released.

R2 Unreset state: controller `pos[9:0]`, `nibble[3:0]`, `q[7:0]`, `token[3:0]`, `second_pass`,
`output_index[P-1:0]`; mac `ring`, `S`, `L`; max_reg `M`; divider `quotient`, `remainder_value`,
`step`, `negative`, `invalid_r`. The controller's unreset registers sit in the `else` branch of
the reset, so they **hold** during reset (they do not count). This is not behaviour: nothing
observable depends on it.

R3 Power-up independence. Before the first reset edge, behaviour is unspecified. From the first
reset edge on:
- every **control/timing** output (`idle`, `spi_cs_n`, `spi_sck`, `spi_mosi_oe`, `spi_mosi` while
  `spi_mosi_oe`, `out_valid`) is a function of the input sequence alone, whatever the power-up
  state. No control decision depends on a datapath value (only `div_done`, whose timing is
  fixed, feeds back).
- `out_bit` is a function of the input sequence alone, **except** in runs whose result reads the
  unreset `M` before any pass 1 since power-up has loaded it: a continue run (`cont = 1`) before
  the first fresh run. Header: "cont = 1 before any fresh run reads garbage". Every other unreset
  register is overwritten before it is read: `pos`/`token`/`second_pass` at start, `q` by 8 shifts
  before the first K bit, `nibble` by a rise before the first data bit, `S` by load, `L` and every
  ring slot by the `first` load of token 0, `output_index` at the last V block, divider datapath
  every IDLE cycle.
- `spi_mosi` while `!spi_mosi_oe` is a don't care (the pad driver is off). The golden drives it
  from the free-running `pos`, so it toggles in IDLE.
- `out_bit` outside `out_valid` is **not** a don't care: `uo_out[0]` is always driven. The golden
  gives `result[11]`: 0 after reset; the previous result, shifted only while `out_valid`, between
  components and after the run; the new result's MSB already in the `done` cycle (one cycle
  before `out_valid`).

R4 A candidate must not depend on any power-up value in a way that changes R3's determined
outputs. A hidden power-up flop (an unreset flag that changes behaviour until it is set, and
holds through reset) must be caught by a contract that leaves **every** candidate register free.

## 3. FSM (after reset; `rst_n = 1`)

States `IDLE, RESTART, CMD, SCORE, VALUE, DIV_START, DIV_WAIT, OUTPUT`. `pos` increments every
cycle unless written.

| State | Transition | Side effects at the edge |
|---|---|---|
| IDLE | `start`: `cont ? SCORE : RESTART`. Else stay | `token = 0`, `pos = 0`, `second_pass = cont`; `!cont`: `flash_open = 0`; `cont`: SCK rise (nibble ← `spi_io`) |
| RESTART | → CMD (1 cycle; CS high in this cycle) | `flash_open = 1` |
| CMD | at `pos = 161` → SCORE, `pos = 0` (161 cycles, `pos` 1..161) | SCK rise at `pos ≡ 1 (mod 4)`; the one at 161 takes the first data nibble |
| SCORE | stay; at `pos = 1023` (row end, wraps to 0): `second_pass ? VALUE : SCORE` | next cycle `score_done = 1` |
| VALUE | at `pos = 8·OUTPUTS − 1` (`v_end`), `pos = 0`: `token == last ? DIV_START : SCORE` | `token == last`: `output_index = 0`; else `token += 1` |
| DIV_START | at `pos[P-1:0] == output_index` → DIV_WAIT | divider `start` in that same cycle |
| DIV_WAIT | at `div_done` → OUTPUT | |
| OUTPUT | at `out_ready`: `output_index == OUTPUTS−1 ? IDLE : DIV_START` | `output_index += 1` |

Pass 1 bookkeeping, at every `score_done && !second_pass` cycle (the cycle after a pass-1 row
end): max_reg takes `S` (`first = token == 0`), `token = token == last ? 0 : token + 1`,
`second_pass = token == last`. `start` is ignored outside IDLE; `out_ready`, `out_shift` outside
OUTPUT.

Latencies (start edge = cycle 0, `N = last + 1`, `B = 8·OUTPUTS` = 64):
- fresh: RESTART cycle 1, CMD cycles 2..162, data cycles 163 .. 162 + (2048 + B)·N, first
  DIV_START at cycle 163 + 2112·N.
- continue: data cycles 1 .. (1024 + B)·N, first DIV_START at cycle 1 + 1088·N.
- (PHASE0_AUDIT §6 quotes "162 + 2064·N" and "1040·N"; those are the `OUTPUTS = 2` numbers,
  B = 16. For 8 they are 2112·N and 1088·N.)
- each component: DIV_START waits 0..OUTPUTS−1 cycles for its ring phase (0 for component 0),
  then DIV_WAIT 25 cycles (accept edge + 24 edges to completion, then the `done` cycle), then
  OUTPUT until `out_ready`. After the last `out_ready`, IDLE in the next cycle.

## 4. SPI flash protocol (mode 0, IO0 out, IO3..IO0 in)

S1 CS: `spi_cs_n = !flash_open`. A fresh start drives CS high for exactly one cycle (RESTART),
then low from the first CMD cycle; it stays low between runs and across continue runs. Reset
releases it. A continue start leaves it as it is (closed after reset: garbage read).

S2 SCK: `spi_sck` is a registered one-cycle pulse; every high cycle is followed by at least 3 low
cycles. Command phase: high at cycle `4i + 3` after the start edge, `i = 0..39` (40 clocks:
8 command, 24 address, 8 dummy), i.e. CMD `pos = 4i + 2`. Data phase: high at the first data
cycle and then every 4 cycles, **without a gap** at row/block boundaries, across both passes. No
rise after the last nibble of a run; a continue start rises immediately (the flash has held the
next nibble since the last falling edge).

S3 MOSI: `spi_mosi_oe = 1` exactly in the first 127 CMD cycles (`pos` 1..127, command + address).
Bit `i` (`pos[6:2] = i`) is driven during `pos` 4i..4i+3 (IO0 changes in the cycle after an SCK
high, phase 0), stable across its SCK high: `0x6B` MSB first (`0,1,1,0,1,0,1,1`), then 24 zero
address bits. Released (`oe = 0`) for the 8 dummy clocks and in every other state.

S4 Sampling: at each SCK rise edge the controller captures `spi_io` (= IO3..IO0) into `nibble`
(same edge as `spi_sck` goes high). The tape bit of the cycle is `nibble[3]`: IO3 in the rise's
first cycle, then IO2, IO1, IO0 (high nibble first, MSB first within the byte).

Tape consumption per run: fresh 40 SCK rises + 528·N data nibbles (pass 1 256·N, pass 2 272·N),
the 41st rise taking the first data nibble; continue 272·N nibbles, the first taken by the start
rise. (With `OUTPUTS`: pass 2 is `(256 + 2·OUTPUTS)·N`.)

## 5. Datapath control per state (one tape bit per cycle in SCORE/VALUE)

SCORE row (1024 cycles): `pos = {dim[5:0], is_k, bit[2:0]}`.
- `!is_k` (Q bits): `q ← {q[6:0], tapebit}`; `pos[9:3] == 0` (the first 8 cycles): `load`
  (`S ← second_pass ? M : 0`).
- `is_k` (K bits): `score_en`, `qi = q` (the full Q byte of this dim), `ki = {8{tapebit}}`,
  `bit_sel = 7 − bit` (MSB first; bit 7 is the negative weight; `subtract = second_pass`).
- So pass 1 ends a row with `S = Σ_d Q_d·K_d` and pass 2 with `S = M − Σ_d Q_d·K_d = D`.
- `accum_mode = 0` (ring bypass, ring keeps its sums), `accum_en = 0`.

VALUE block (`8·OUTPUTS` cycles): `pos = {bit[2:0], comp[P-1:0]}`.
- `accum_mode = 1`, `accum_en = 1`, `sel = comp` (= the ring head's component), `v = {8{tapebit}}`,
  `bit_sel = 7 − bit`, `W = exp_lut(S, score_shift)`, `first = token == 0`.
- Ring phase invariant: from the first V bit of a run to its last accept, `pos[P-1:0]` is the
  component at the ring head (all `pos` resets in that window are at multiples of OUTPUTS).
- L updates once per block (`sel == 0 && bit_sel == 0`): `L ← (first ? 0 : L) + W`.
- After the last block, for every component `i`: `O_i = Σ_t W_t·V_t[i]`, `L = Σ_t W_t`,
  `W_t = exp_lut(M − S_t, score_shift)`.

max_reg: `en = score_done && !second_pass`, `first = token == 0`: after pass 1, `M = max_t S_t`.
exp_lut combinational (`REGISTERED = 0`), `D = S`, `shift = score_shift`.

## 6. Division and output serialisation

- divider `#(LATCH_DENOMINATOR = 0, CHECK_INVALID = 0)`: `start = DIV_START && pos[P-1:0] ==
  output_index`, `sum_in = O0` (the ring head = `O_{output_index}` at the accept edge),
  `denominator = L` (live), `shift = out_shift && out_valid`.
- `out_valid = (state == OUTPUT)`, `out_bit = result[11]`. Component order 0..OUTPUTS−1.
- In OUTPUT: `out_bit` shows the MSB of `round(16·O_i/L)` (12-bit signed); each `out_shift`
  moves the next bit up, zeros after bit 0; `out_ready` ends the component (`out_shift` and
  `out_ready` in the same cycle both act).

## 7. Environment (inputs held, discharged by `project.v`)

E1 `last`, `score_shift`, `cont` must be held from the start edge until IDLE. project.v: the
config chain shifts only on `sck_rise && cs_low && core_idle`; `start = cs_rise` needs CS high, so
no shift on the start edge, and none while not idle.
E2 `start` and `out_ready` are the same signal in project.v (`cs_rise`), `out_shift =
sck_fall && cs_low`. A contract proved for free inputs covers this; one that assumes E1 at the
controller level must say so and discharge it at the top.
E3 Control timing (S1–S3, §3) holds for **any** `last`, `cont` and tape. Only result values
depend on the tape and on E1.

## 8. Divider caller assumptions A1–A4 (divider/verif/SPEC.md §2)

| # | Holds by the controller alone? | Why |
|---|---|---|
| A1 denominator stable accept..completion | **Yes**, for all inputs and tape, from the first reset on | `L` changes only when `accum_en` (state VALUE). The divider is accepted only in DIV_START and the controller stays in DIV_WAIT until `done`; after the first reset, `busy ⇒ state == DIV_WAIT`. A reset aborts both. |
| A3 `O0 ≠ −524288` at accept | **Yes** (any tape contents; W is 8-bit ≤ 255, V is any INT8) | Each ring slot is reloaded at token 0's bit 7 of every run and accumulates ≤ 16 tokens: partial sums within a token stay in `[−128·W, 127·W]`, so `|O| ≤ 16·255·128 = 522,240 < 2^19`. Needs the ring-phase invariant (§5). Even if `last` changed mid-run, a token wrap to 0 reloads, so ≤ 16 tokens still holds. |
| A2 `L ≥ 1` | **No: needs the tape** | `L = Σ W_t`, zero iff every token's weight is 0. Minimal condition: some `t ≤ last` with `exp_lut(M − S_t, score_shift) ≠ 0` (`S_t` the pass-2 score). Sufficient tape condition: the pass-2 score rows reproduce the pass-1 rows that set `M` (same fresh run, or the fresh run a continue run follows); then the argmax has `D = 0`, `W = 255` for any shift, `L ≥ 255`, and `L ≤ 16·255 = 4080` fits 12 bits. |
| A4 rounded value in range | **Given A2 and E1** | `O` and `L` sum the same `W_t` over the same tokens (W is constant within a block when `score_shift` is held, E1), so `16·O/L ∈ [−2048, 2032]`. |

So the contract's **tape assumption should be exactly A2** (or a stated sufficient form), and it
must not be vacuous: it must leave runs reachable (cover: a full run with 8 results), and a
negative control without it must show a run with `L = 0`.

## 9. Expected contract shape and what each mutant class needs

- Control/timing outputs: equal to the golden for every input sequence from the first reset, with
  every candidate register free at power-up (R3, R4). EQY/seq-equivalence against the golden, or
  black-box properties strong enough to fix the full port trace.
- `out_bit`: equal everywhere, except the garbage domain of R3, which must be stated.
- A1–A4: A1 and A3 discharged without tape assumptions; A2/A4 under the stated tape assumption.
- Must kill: any FSM transition change, SPI timing/command change, pass or token bookkeeping
  error, wrong `first`, divider start/index error, reset error, A1 violation, extra power-up
  state, a formal-only assume in the candidate.
- Expected survivors (behaviour-equivalent at the pins): `!div_busy` for `div_done` in
  DIV_WAIT; shifting 0 instead of `spi_io[0]` into `nibble` (the shifted-in bits never reach
  `nibble[3]`); mac `first` qualified by `second_pass` (only read in VALUE); `pos == 161` for the
  CMD exit; `spi_mosi` gated by `spi_mosi_oe` (only if the contract treats MOSI as don't care
  when `!oe`; killing it is conservative, not a gap).
