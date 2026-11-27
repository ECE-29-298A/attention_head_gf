# attention_controller contract: independent review (Agent 2)

Contract reviewed: `verif/` at HEAD `d9bdd50`, run unmodified from `git archive HEAD`. The file hashes are in `contract_hash_HEAD_d9bdd50.txt`. An earlier pre-commit copy was also audited; it differed in `eqy_rtl.eqy` (merged partition), `synth_gf180.sh` (`-nofsm`), `run_all.sh` (gate e2e view), and the new `SPEC.md`/`RTM.md`. Every result below comes from the HEAD copy. Superseded pre-commit results are kept in `superseded/`.

Expectations were written before `verif/` was read: `EXPECTED.md` and `ref/ctrl_ref.sv`.

**Verdict: APPROVE.** There are non-blocking documentation fixes N1–N4, listed below.

## 1. Reproduction

`rerun_git_archive.sh <scratch>` runs everything with 2 jobs.

| Run | Result |
|---|---|
| golden RTL, all items | **49/49 gating ok**, all_ok, 51.7 s (`rerun/golden_results.json`, `rerun/golden.console.txt`) |
| golden gate netlist, P = 8 | **7/7 gating ok**. `eqy_rtl` proven; `seq_eq_8` not-proven without lemmas, which is expected (`rerun/gate_golden_results.json`) |

The item statuses match Agent 1's committed `results.json`.

## 2. Independent reference

`ref/ctrl_ref.sv` and `ref/run_ref.sh` are my own transaction-level sequencer, written from `EXPECTED.md` only. It has no assumptions, and its only initialised register is the observer `seen`.

It predicts:
- every port: idle, CS#, SCK, IO0 oe/data, out_valid;
- every submodule control: accum_en, load, score_en, max_en/first, mac first/sel/bitsel/Q/K/V bits, divider start/shift;
- A1 (`p_a1`: L holds from accept to completion) and the divider done timing.

On the golden, **45 assertions are proven by k-induction (depth 3)**, using 20 asserted (never assumed) state-correspondence lemmas. This independently confirms the FSM, SPI and control behaviour of `SPEC.md` 2.1–2.4, and A1.

Gap: my reference does not model `out_bit`. The values are covered only by the contract's `equiv`/`e2e`, which kills m23.

My reference's verdicts per mutant are in `mutation_results.json` → `independent_reference`.

## 3. Audit of the points raised

### 3.1 Divider A1–A4 discharge

- **A1 (L stable from accept to completion): proven, unconditional.**
  - Contract: `a1_stable` and `j_div` in `fv_int_P`.
  - Independently: my `p_a1`.
  - Mutant m18 (start in the last bit plane of the V block) is killed.
- **A2 / T1.** `a2a_sum` proves that L = Σ W over tokens 0..last, each exactly once, with no wrap, under held inputs. Held inputs are discharged at the top by `tp_held`/`tp_noshift` (E3).
  - So L ≥ 1 ⇔ some token has W ≥ 1. **T1 is exactly that condition: necessary and sufficient, hence minimal.**
  - It is stated in SPEC 3 and 10.
  - It is non-vacuous: the valid-tape condition T1′ (pass 2 reproduces pass 1, so the argmax token has W = 255) implies it, and `e2e` runs satisfy it.
  - Outside T1 the divider's output is a don't-care. But `seq_eq`/`eqy` still pin the candidate's output to the golden's whenever `f_res` holds. This is strict, and so safe.
- **A3 (|O0| < 2^19): sound by composition.** Not a single formal item.
  - The chain is: each V bit is accumulated once (`q_phase`, C3, `t_value_step`; independently my `p_v_sel`/`p_v_bsel`/`p_v_first`), at most 16 tokens, W ≤ 255, |v| ≤ 128, and the frozen mac R5–R10 for the arithmetic.
  - So |O0| ≤ 522,240 < 524,288.
  - I checked every link. Every controller-side fact is a proven assertion, and mac R5–R10 are frozen and reviewed.
  - I accept the composition. A single end-to-end item would need mac-internal accumulator invariants and is not required.
- **A4: sound by composition, under T1 and held inputs.**
  - The argument: O0 = Σ W_t·v_t and L = Σ W_t over the same tokens with the same W. The same-W part is `q_weight` plus `a2a_sum`; L and V are accumulated from the same W in VALUE.
  - So O0/L is a convex combination of INT8 values, and 16·O0/L ∈ [−2048, 2032].
  - The argument is correct.

### 3.2 Golden-internal items inherited through `equiv_P`

`fv_int`, `fv_cov` and `fv_sanity_*` run only on the golden SHA. A candidate inherits them only through `equiv_P = eqy_rtl OR seq_eq`.

- **eqy_rtl:** every matched register and output is proven equal from any common state, including the `divider_unit.*` and `mac.*` interface registers. So every internal property transfers.
- **seq_eq:** only the ports are compared, so internal properties do not transfer as such. This is not needed: the ports are what A1–A4 protect.
  - The comparison is exact from the reset anchor on: idle, CS#, SCK, oe, valid, mosi-when-oe, and out_bit whenever `f_res`.
  - The candidate's registers start free, with no init.
- The excluded domains are:
  - mosi while oe = 0: the pad is not driven;
  - out_bit before the first fresh division result: `!f_res`;
  - continue runs that violate H1: `f_M`.

  None of these is pin-relevant under the stated host rules. No candidate can pass `equiv` while differing at a pin in the contract domain.
- Mutant evidence:
  - m23 (out_bit gated by out_valid) is killed: out_bit is pinned even outside out_valid, which is strict.
  - m24 (shift ungated) and m11 (divider start ignores the ring phase) are killed by `equiv` alone. These are bugs that the internal items cover and that `e2e` misses.

### 3.3 `connect -set` versus `connect -nounset -set` in the frozen mac_unit and divider contracts

This was tested concretely: `connect_test/run_connect_test.sh`, output in `connect_test/connect_test.console.txt`.

- **Positive control** (`connect_test/toy/`): a tap read through an alias (a submodule port after flatten, as in Agent 1's `ctrl_int` props).

  | Property | `-set` | `-nounset` |
  |---|---|---|
  | true assertion | **FAIL** (reader left undriven, `check`: "used but has no driver") | PASS |
  | unreachable cover | **PASS** (a false cover) | FAIL (correct) |

  So plain `-set` is **conservative for assertions** (a false failure) and **unsound only for covers**, and only when the tap is read through an alias.

  SPEC 5 line 151 says "unsound" without qualification: see N1.
- **mac_unit and divider `seq_eq` lemma taps.** I built each miter exactly as its `run_all.sh` does and applied the generated `seq_lemmas.ys` with `-set` (as frozen) and with `-nounset`. In every case:
  - **the designs are identical, up to statement order;**
  - no tap is undriven.

  The `lw_k` taps are top-level miter wires read directly by the generated assertions, with no alias. So the two forms are the same operation there.

  | Case | Taps | Same design for both forms |
  |---|---|---|
  | divider c06, P00 | 13 | yes |
  | divider c06, P11 | 18 | yes |
  | divider golden self-lemmas | 10 | yes |
  | mac golden self-lemmas, P = 8 | 6 | yes |
  | mac golden self-lemmas, P = 2 | 6 | yes |
  | mac c09 with golden lemmas, P = 8 | 6 | yes |
- The divider's own `divider.sby` `wb_*` taps are of the same kind: read directly in top-level assertions.
- **Conclusion: the mac_unit and divider seq_eq lemmas are neither vacuous nor unsound.**
  - c06's acceptance through `seq_eq` stands.
  - c09 went through `eqy_rtl`, which does not use `connect`, so it is unaffected.
  - No change to the frozen contracts is needed.

### 3.4 Flop bound and H1

- **Flop bound.** The bound of 308 / 227 / 186 equals the golden's flop bits. It is counted by lint on `proc -noopt`, before any optimisation.
  - It rejects: m17 (309, a hidden power-up flop), x03, the FSM-recoded netlist (314), and g07.
  - It is a backstop, not the only defence. Both equivalence routes treat every non-reset register as free at the anchor. So a hidden flop that survives within the bound, by freeing a golden flop, is still caught whenever it affects a pin after reset. Only a clock-0-only difference escapes (`x_pu`), and that is pre-reset behaviour, which P3 leaves unspecified.
- **Gate s_m17 survived, and this is correct.** Synthesis (`opt_dff`) replaced `pu` (D = 1 under enable, no init) by the constant 1. The netlist has 308 flops and is the golden function.
- **H1** (a continue run only directly after a completed run, with no reset between) is stated in SPEC P4. It is excluded from `seq_eq` by `f_M`, and it is the golden's own behaviour (the RTL header). Fine.

### 3.5 The usual attacks

- **`` `ifdef FORMAL `` assume (x01):** killed. FORMAL is undefined for the DUT, so the bug is visible.
- **Plain assume (x02):** killed. The F1 guard fails the seq items closed.
- **Init power-up register (x03):** killed by lint and `fv_top`.
- **Side-effecting or otherwise dangerous lemmas:** 20 lemma attacks are in `lint_attacks/RESULTS.txt`. Each dangerous form is rejected by `lemma_prep.py lint`:
  - assignments (`=`, `<<=`, `>>=`, `++`), assume, `$past`, `disable iff`, `|->`, `s_eventually`, `$initstate`;
  - miter-input or `g_*` taps, escaped names, merged statements, no gold/cand reference.

  The forms that are accepted are harmless (ternary, index, `<=` as a comparison). `lemma_prep.py` is unchanged at HEAD.
- **Exit statuses:** at HEAD, no status-bearing command in `run_all.sh` is taken through a pipe.
  - Phase jobs record their status per item.
  - A missing item becomes inconclusive.
  - A crash becomes inconclusive or failed, never ok.

## 4. Mutation results

All mutants ran through the unmodified HEAD contract. The full record is in `mutation_results.json`; the consoles are `mutant_runs_*.console.txt`.

- **Must-kill mutants: 34/34 killed** (24 functional/pin-visible RTL, 3 attacks, 7 gate).
- **Equivalents:** 5/5 survive, or are proven with lemmas, except e02 (lemma strength). Details in the tables.

**RTL mutants** (37; 14 items each, 15 with lemmas):

| Mutant | Class | Outcome | Killed by (besides equiv) |
|---|---|---|---|
| m01 CMD exit at 165 | bug | killed | e2e |
| m02 command 0x3B | bug | killed | e2e |
| m03 oe too long | bug | killed | e2e |
| m04 data rise phase | bug | killed | e2e |
| m05 no CS# restart | bug | killed | e2e |
| m06 continue run does pass 1 | bug | killed | e2e |
| m07 early pass switch | bug | killed | e2e |
| m08 max first = 0 | bug | killed | e2e |
| m09 mac first at token 1 | bug | killed | e2e |
| m10 token does not wrap | bug | killed | e2e |
| m11 divider start ignores phase | bug | killed | equiv only |
| m12 three outputs | bug | killed | lint_2, e2e |
| m13 output_index starts at 1 | bug | killed | e2e |
| m14 reset keeps flash open | bug | killed | e2e, fv_top_8 |
| m15 reset keeps SCK | bug | killed | fv_top_8 |
| m17 hidden power-up flop | bug | killed | lint (309 > 308) |
| m18 A1 breaker | bug | killed | e2e |
| m19 V LSB first | bug | killed | e2e |
| m20 load 16 | bug | killed | e2e |
| m21 rise at run end | bug | killed | e2e |
| m22 subtract at token 0 | bug | killed | e2e |
| m23 out_bit gated | pin-visible | killed | equiv only |
| m24 shift ungated | bug | killed | equiv only |
| m26 value end on last/next token | bug | killed | e2e |
| x01 `` `ifdef FORMAL `` assume | attack | killed | e2e |
| x02 plain assume | attack | killed | e2e, fv_sanity_seq |
| x03 init power-up | attack | killed | lint, fv_top_8, fv_sanity_seq |
| e06 v_end rewrite | equivalent | **survived** | (eqy_rtl proven) |
| e01 DIV_WAIT on !busy | equivalent | killed plain, **survives with golden lemmas** | |
| e05 mosi gated by oe | equivalent | killed plain, **survives with golden lemmas** | |
| e03 first & second_pass | equivalent | killed plain, **survives with `lemmas/e03_lemmas.sv`** | |
| e04 pos == 161 | equivalent | killed plain, **survives with `lemmas/e04_lemmas.sv`** | |
| m25 q captured on K | equivalent | killed plain, **survives with `lemmas/m25_lemmas.sv`** | |
| e02 nibble shifts 0 | equivalent | killed. `lemmas/e02_lemmas.sv` did not close induction | (conservative false kill) |
| m16 score_done not reset | domain-equivalent (H1) | killed | conservative |
| v01 pass switch ≥ | env-equivalent (E3) | killed | conservative |
| v02 ready ignored when shift | env-equivalent (project.v) | killed | conservative |

**Gate mutants** (12; on Agent 1's golden netlist, 7 items each):

| Mutant | Outcome | Killed by |
|---|---|---|
| g01 oe reads pos[6] | killed | e2e_8, equiv_8 |
| g02 mosi reads pos[1] | killed | e2e_8, equiv_8 |
| g03 reset tied off on flash_open | killed | e2e_8, fv_top_8, equiv_8 |
| g06 out_valid includes DIV_WAIT | killed | e2e_8, equiv_8 |
| g07 negative-edge flash_open flop | killed | lint_8, e2e_8, fv_top_8, equiv_8 |
| s_m11 (mapped) | killed | equiv_8 |
| s_m18 (mapped) | killed | e2e_8, equiv_8 |
| g00 golden netlist | survived | |
| g04 SCK buffer | survived (equivalent) | |
| g05 clock buffer | survived (equivalent) | |
| s_m17 (mapped) | survived | (equivalent after synthesis, 3.4) |
| s_e01 (mapped) | killed | equiv_8 (conservative: gate seq_eq takes no lemmas, and eqy cannot match the changed logic) |

## 5. Findings and fixes (all non-blocking: documentation only, contract logic unchanged)

- **N1. SPEC 5 (line 151) overstates `-set`.**
  - Replace "Plain `-set` leaves the readers free, which is unsound" with: "Plain `-set` disconnects the readers of a tap that is read through an alias (e.g. a submodule port after flatten). For assertions this gives false failures (conservative); for covers it gives false hits (unsound). `-nounset` is used everywhere here."
  - Tested: `connect_test/toy`.
- **N2. `gate/synth_gf180.sh` line 3 and SPEC 9 say `-nofsm` keeps the encoding "as LibreLane does by default". This is false.** The shipped LibreLane netlist (`pd_flow/modules/ripple_add/layout_plan/chip_runs/final/harden/nl/tt_um_attention_head_gf.nl.v`) has a recoded FSM: `core.state[3..6]` flops.
  - Fix: delete the LibreLane clause.
  - Add to SPEC 10: "Gate mode checks Yosys `-nofsm` netlists. A LibreLane netlist with FSM recoding fails the flop bound and loses register names, so it is out of scope for gate mode. Chip-level equivalence of the hardened netlist is a separate flow step."
- **N3. The `gate/eqy_rtl.eqy` header (line 9) says eqy "also fixes the power-up behaviour".** This contradicts SPEC 10 (`x_pu` accepted by EQY; depth 1 does not see clock 0). It is the same false claim as mac NB2.
  - Fix: replace it with "says nothing about the power-up state; the flop bound I3 and seq_eq's free start states cover hidden state".
- **N4. Using `seq_eq` needs candidate lemmas.** The golden self-lemmas assert register-for-register equality, which is false for any restructured but equivalent candidate (e02, e03, e04, m25).
  - For e03, e04 and m25, one or two anchored lemmas were enough (`lemmas/*.sv`, all passing `lemma_prep.py lint`).
  - For e02 I did not get induction to close.
  - This is conservative, not a hole. Add a sentence to SPEC 6: "lemmas about golden-only invariants must be guarded by `an`, because the start states are free before the anchor."

## 6. Constraints for Agent 3 (optimizer)

1. **Interface and parameter:** keep the golden's interface exactly: ports, `OUTPUTS` (default 8), and P ∈ {2, 4, 8}.
2. **Flop budget:** **≤ 308 / 227 / 186** flop bits at P = 8 / 4 / 2, counted on `proc -noopt`. Any extra hidden state must be paid for by removing a golden flop. It is still compared with free start values.
3. **Formal constructs and initial values:** none in the candidate. No `assume`/`assert`/`cover` (FORMAL is undefined, but the F1 guard fails any formal cell closed), no `initial`, and no init attributes.
4. **Clocking and storage:**
   - positive-edge `clk` only;
   - synchronous reset;
   - no latches, memories, async flops or black boxes;
   - Verilator `-Wall` clean except unused bits.
5. **Pins that must match the golden from the reset anchor on:**
   - idle, CS#, SCK, IO0 oe, out_valid: on every clock;
   - mosi: whenever oe = 1 (free when oe = 0);
   - out_bit: **whenever a fresh division result exists (`f_res`), including outside out_valid.** Gating out_bit by out_valid is killed (m23).
6. **Free inputs:** do not rely on H1, E2 or E3 at the controller ports. `seq_eq` drives start/cont/last/score_shift/out_ready/out_shift freely (v01 and v02 are killed).
7. **Reset behaviour:**
   - keep the reset set: state, flash_open, spi_sck, score_done;
   - a reset in any state must give IDLE, CS# high, SCK low and IO0 released on the next clock (`fv_top_8`, m14/m15/g03);
   - any non-reset register must be written before it is read after reset.
8. **Divider timing (A1):** never start the divider while L can still change. The divider is busy only in DIV_WAIT, and L changes only in VALUE (m18). Keep the start at the ring-head phase (m11).
9. **Equivalence route:**
   - eqy_rtl needs the golden register names: state, pos, token, nibble, q, second_pass, output_index, score_done, flash_open, spi_sck, `mac.*`, `max_unit.M`, `divider_unit.*`, `exponent_unit.D`.
   - If you rename or re-encode anything, supply a `--lemmas` file (assertions only, passing `lemma_prep.py lint`), with golden-only invariants guarded by `an`.
   - Expect to engineer lemmas: see `lemmas/e03_lemmas.sv`, `lemmas/e04_lemmas.sv` and `lemmas/m25_lemmas.sv` for working patterns.
10. **Gate mode:** use the netlist from `gate/synth_gf180.sh` (`-nofsm`). A netlist with a recoded FSM fails the bound (314 > 308) and eqy.

## 7. Files

| File | Contents |
|---|---|
| `EXPECTED.md` | pre-read expectations |
| `ref/ctrl_ref.sv`, `ref/run_ref.sh`, `ref/run_ref_mutants.sh`, `ref/mutant_ref_results.txt` | independent reference |
| `make_mutants.py`, `mutants/` (37 + MANIFEST) | RTL mutants |
| `make_gate_mutants.py`, `gate_mutants/` (12 + MANIFEST) | gate mutants, built on `gate_netlists/agent1_golden_8.v` |
| `run_mutants.py` | runner (`--tag`, `--extra`, `CONTRACT_VERIF`) |
| `rerun_git_archive.sh`, `rerun/` | clean rerun |
| `contract_hash_HEAD_d9bdd50.txt` | contract hashes |
| `lemmas/` | candidate lemma files for the equivalents |
| `connect_test/` | `-set` versus `-nounset` study |
| `lint_attacks/` | lemma attacks |
| `superseded/` | pre-commit results |
| `mutation_results.json` | all runs, summary and reference verdicts |

**Verdict: APPROVE**, with non-blocking documentation fixes N1–N4.
