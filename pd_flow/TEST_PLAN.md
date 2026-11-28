# Test plan: `physical-design` branch

Status as of 2026-11-26, HEAD `b2623b1`, with uncommitted review fixes F1/F2 in the divider
working tree. This file collects in one place what each module contract (`modules/<m>/verif/SPEC.md`, `RTM.md`),
each review (`modules/<m>/review/REVIEW.md`) and the user decisions in `PROGRESS.md` /
`AGENT_CONTEXT.md` define. Where this file and those sources disagree, the sources win.

---

## 1. Governing rules

| Decision | Rule |
|---|---|
| **D9** | No exhaustive testing. Acceptance is formal: SBY (k-induction, abc pdr), EQY, covers, negative controls. X-propagation is to be checked formally. Sampled simulation is allowed only as non-gating smoke. |
| **D9b** (refines D9) | **Combinational logic:** directed edge cases plus fixed-seed random spot checks, run in seconds. No full formal proof is required. **Sequential behaviour:** SBY formal with covers and negative controls. **Candidate vs golden:** EQY equivalence is mandatory. A must-kill mutant may be killed by an edge/spot item or by a formal item. |
| **D6** | Area is the objective. Timing is only a legality constraint (setup and hold WNS >= 0 at every corner, 100 ns clock). |
| **D2** | The baseline slew/cap/fanout violations are an accepted waiver. A change must not increase them. |
| **D7** | No per-module chip harden as an accept/reject gate. Physical acceptance is at cluster and chip level. |
| **D8c** | Packing density is reported. ~90% is a bound, not a target. Stop when density converges. |

---

## 2. Process: who tests what (supplement S1)

Each module runs one at a time, with three agents working in parallel in separate workspaces.

```
                        snapshot/  (immutable golden, SHA256SUMS == baseline/original_rtl)
                            │
       ┌────────────────────┼──────────────────────┐
  Agent 1: verif/      Agent 2: review/        Agent 3: opt/
  builds the contract  writes EXPECTED.md      optimizes copies only;
  (SPEC, RTM,          first, then audits,     cannot read verif/ or review/
  run_all.sh)          reruns and mutation-    until the contract is frozen;
                       tests Agent 1's work    provisional check = EQY + test/
```

1. **Agent 1** writes `SPEC.md` (requirements R1…Rn), `RTM.md` (requirement → item map) and
   `run_all.sh`, and gets the golden to `all_ok = true` at RTL and gate level.
2. **Agent 2**, before reading any of `verif/`, derives `EXPECTED.md` from the golden RTL and its
   instantiation context. It then:
   - reruns the contract from a clean `git archive` and requires identical statuses;
   - mutation-tests the contract at RTL and GF180 gate level;
   - returns APPROVE or CHANGES REQUIRED.
3. The contract is **frozen** once approved, with any blocking fix applied and the golden evidence
   regenerated.
4. **Agent 3**'s candidates are accepted only after they pass the frozen contract:
   `run_all.sh --rtl CAND --out DIR`, or `--gate` for a netlist. The mandatory equivalence gate is
   part of that run.

Resource caps: Agent 1 uses at most 3 jobs, Agent 2 at most 2, Agent 3 at most 1. At most one
LibreLane harden runs machine-wide.

---

## 3. Per-module verification

### 3.1 Item types (shared by all contracts)

| Item kind | Tools | Result label | Gating? |
|---|---|---|---|
| Golden-model self-test (`selftest`, `gen`) | Python, exact integers / `Fraction` / `Decimal`; a second independent formulation; hand-derived known-answer tests (KATs); agreement with `python/src/attention_model.py` | `pass-static` | yes |
| Reference check (`refcheck`, divider) | Icarus: the formal reference vs the exact-integer model on every edge point | `pass-static` | yes |
| Edge cases + spot checks (`edge_*`) | Icarus 4-state (`!==`); exp_lut also uses Verilator | `pass-sampled` | yes |
| SBY property proofs (`fv_prove_*`, `fv_proto_*`, `fv_result_*`) | smtbmc/Z3 k-induction | `proven` | yes |
| SBY independent engine (`fv_pdr_*`) | abc pdr (IC3) | `proven` | yes |
| Covers (`fv_cover_*`) | SBY `mode cover` | `bounded-pass` | yes |
| Negative controls (`fv_sanity_*`) | SBY `mode bmc`; **must be refuted** | `failed` (expected) | yes |
| EQY vs golden (`eqy_rtl*`) | EQY, strategy `sat`, depth 1, state matched by name | `proven` | yes (divider: as part of `equiv_*`) |
| Sequential equivalence (`seq_eq_*`, divider A-1) | SBY miter, BMC 30 + k-induction 30 | `proven` | as part of `equiv_*` |
| Structure / interface / lint (`lint_*`) | Yosys `check -assert`, `scc`, forbidden cell types; `check_interface.py`; Verilator `-Wall` | `pass-static` | yes |
| Smoke (`smoke_*`) | Short Verilator/Icarus runs | `pass-sampled` | **no** (`smoke_all_ok` only) |

`all_ok` is the conjunction of `ok` over the gating items. These outcomes all give `ok = false`:
- `not-proven`: k-induction did not close, which is not a proof;
- `inconclusive`: a tool error or a derived clock;
- `timed-out`: 900 s for formal, 600 s for simulation.

So every unexpected path fails closed.

### 3.2 SBY formal harness rules (every sequential module)

- **No assumptions.** No `assume`, `restrict`, `anyconst` or `anyseq` appears in the harness or the
  `.sby`. All inputs are free at every step. Caller guarantees *condition* an assertion; they are
  never assumed. Example: the divider's 00 `a_comp` applies only when `spec_p` says A1–A4 held.
- **Free power-up state.** After `proc` and before `flatten`, the `.sby` runs
  `select -assert-none a:init <harness>/* %d`, so the DUT cannot carry an initial value. Only the
  harness observers (`seen`, `pv`, `loaded`, `ppl`, …) are initialised, and they never drive the
  DUT.
- **Asserted from the first reset.** Properties are gated on `seen`, which goes high after a reset
  edge. Every proof therefore holds for every power-up state. max_reg has no reset, so its
  properties are gated on `loaded` instead.
- **Independent reference.** The harness carries its own model, written from the SPEC rather than
  from the RTL. Examples: a cycle counter `cnt`, `ref_divider_seq.v`, the offset-binary compare in
  max_reg, and two table formulations wA/wB in exp_lut.
- **Single-clock guards.** After `flatten; opt_clean`, which collapses non-inverting CTS buffers,
  the `.sby` rejects:
  - `$adff*`, `$dffsr*`, latches, `$mem*`, negative-edge and `$_SR_*` cells;
  - a clock that is still derived (inverted or gated). SBY refuses it, giving `inconclusive`.

  This is why SBY without `multiclock` is sound. It is also why **clock gating is blocked** until
  the reviewed extension in max_reg SPEC §7 exists.
- **Assertion-count check.** `count_props.py` / `run_all.sh` check the number of assert and cover
  cells per task, so a property that silently drops out fails.
- **Two unbounded engines.** k-induction (depth > one transaction) and abc pdr must agree.
- **Covers.** Each property group's interesting preconditions must be reachable. This rules out
  vacuous passes.
- **Negative controls.** A deliberately wrong reference must be refuted with a trace, which shows
  that the checker can fail.

### 3.3 Gate-level runs (every module)

`gate/extract_cells.py` builds two views of an unchanged netlist:
- **Simulation view:** the netlist, the PDK Verilog models with `FUNCTIONAL` defined, and the flop
  UDP. Used by Icarus and Verilator.
- **Yosys view:** the same combinational models, with flops from the liberty `ff` group. Used by
  lint, SBY and EQY.

Flop behaviour therefore comes from two independent PDK views, and both must pass. Golden
netlists are made with `gate/synth_gf180.sh` (the `synth_area.py` recipe). A CTS clock-buffer
variant must also pass; for the divider this is `divider_00_clkbuf_gf180.v`.

### 3.4 ripple_add (combinational, N = 22 and 12): frozen, APPROVED

| Item | What |
|---|---|
| Formal | `a_sum: s == (a+b+cin) mod 2^N`, `a_sub: ripple_add(a, ~x, 1) == a − x`. Depth 1 with no state, so the proof is complete per N. Run for N = 1–5, 7, 8, 12, 16, 22, 32, 64, with abc pdr for N = 12 and 22. |
| Covers | 16 covers: wrap, full carry chain, subtract borrow, MSB set by carry only, … Run for N = 1, 4, 8, 12, 22 and 32. |
| Negative control | A reference that ignores `cin` must be refuted (N = 12, 22). |
| Vectors | Directed corners plus 200k seeded random vectors on Verilator (N = 12–64) and Icarus (N = 12, 22). |
| Structure | Zero state cells, an empty `scc` on the unoptimised netlist, and the Verilator `UNOPTFLAT` loop check. The `c[N]` UNUSEDSIGNAL warning is waived. |
| **Legacy (pre-D9)** | Exhaustive Verilator for N = 1..12 (2^25 vectors at N = 12), plus 50M/10M-vector random runs. D9 says to drop these through a reviewed amendment the next time the contract is touched. That has **not been done yet**. |
| Review | APPROVE. 22 of 22 non-equivalent mutants killed; 3 equivalent mutants survive. |

### 3.5 max_reg (22-bit signed running max, no reset): frozen, APPROVED

| Item | What |
|---|---|
| `prove_step` / `pdr_step` | `a_step`: M equals the reference next state, using an offset-binary compare that differs from the RTL's `>`. Decomposed into `a_hold`, `a_first`, `a_gt` and `a_le`. M is free. |
| `prove_seq` / `pdr_seq` | A shadow running-max `mx`, using a second compare (the sign of the 23-bit difference). `a_seq: loaded → M == mx`; `a_mono`: M never decreases between loads; `a_src`: M only takes values seen on `S_in`. |
| `prove_pu` / `pdr_pu` | **Power-up independence:** two DUT copies on the same inputs, each with its own free power-up M. `a_pu: loaded → M == M2`. |
| Covers | 23 covers at depth 10: one-step regions, signed corners (MINNEG/MAXPOS, −1 vs 0), sequences, and the two copies differing until a load. |
| Negative controls | `sanity_unsigned` (an unsigned compare) and `sanity_pu` (no load guard). Both must be refuted. |
| Gate | `eqy_rtl` against the golden: PASS on the mapped golden and on a `>=` variant, FAIL on an unsigned-compare netlist. |
| **Legacy (pre-D9)** | These pre-D9 items are still in the frozen contract and are due for removal under D9:<br>• `sim_onestep 6 6`: 268M checks, exhaustive over a subspace;<br>• `sim_ctrl` and `sim_free`: 100M cycles each;<br>• a 558k-cycle vector set;<br>• `sim_powerup 64`. |
| Review | APPROVE. 35 of 35 must-kill mutants killed; 3 survivors are EQY-proven equivalent. Non-blocking N1 (clock-buffer flatten) and N2 (labels) were applied; N3 (clock gating) is recorded as future work in SPEC §7. |

### 3.6 exp_lut (score → softmax weight; REGISTERED = 0 shipped, 1 for block test): frozen after B1

| Item | What |
|---|---|
| Combinational (r0) | `edge_r0`, 105,418 points. For every shift 0..15:<br>• D' boundaries 0/1/24/25 ±1;<br>• every output transition ±1;<br>• rounding half-way points;<br>• the D[21] and D[20] masking classes;<br>• fixed extremes;<br>• **100,000 fixed-seed spot checks** (seed 7).<br>Runs on Verilator and Icarus 4-state, with targeted R3/R4 checks and a monotonicity check `W(D+1) <= W(D)` at every point. About 2 s. |
| EQY | `eqy_rtl_r0` (no state, so a full combinational equivalence), `eqy_rtl_r1` (state matched by name), and gate-mode `eqy_rtl` (`proc -norom` on both sides). |
| Sequential (r1) | `fv_prove_r1` (k-induction, depth 4) and `fv_pdr_r1`:<br>• `a_step_W`, `a_step_done`;<br>• the decomposed `a_rst`, `a_load`, `a_hold`;<br>• `a_seq`: a shadow register loaded with the independent formulation wB.<br>`a_load` holds for every D and shift, so the r1 load function is proven as a by-product. |
| Covers / controls | 10 covers. Negative controls `sanity_pu`, `sanity_trunc` and `sanity_lat0` must be refuted. |
| Smoke (non-gating) | 5M random cycles, 64 power-up states, and 206k vector cycles. |
| Review | CHANGES REQUIRED → fixed. B1 was a fail-open default-parameter check caught by mutant m34; the one-line fix was applied in `131308c`. 52 of 53 must-kill mutants were killed before the fix and 53 of 53 after; 10 survivors are EQY-proven. |
| Agent 3 | Original retained. 11 EQY-proven families, none of which shrinks the in-context cone. |

### 3.7 divider (24-cycle restoring divider; config 00 shipped, 11 defaults): approved, amendment A-1 pending fixes

**Function under test:** `result = round(16·S/L)`, nearest, with ties away from zero; 12-bit
signed; latency 24; `shift` as a serial output. At 00 the value is specified only under the
caller guarantees A1–A4. Those guarantees are **not yet discharged**: the controller-level
contract must prove them.

| Item | What |
|---|---|
| `selftest` | Checks the model four ways:<br>• 31 KATs;<br>• 78,665 points against a `Fraction` formulation;<br>• 1,758 exact ties;<br>• 30,732 points against `divide_round()` (R19). |
| `refcheck` | `ref_divider_seq.v`, which shifts the divisor (a different algorithm from the RTL), against the model on all 7,353 edge points. |
| `edge_00` / `edge_11` | 7,353 points for each of 14 L values: small ±S, exact ties and their neighbours, the m = 2046..2049 boundaries, ±127L/−128L, S extremes, L = 0, and 4,000 fixed-seed spots.<br>While each point runs, the testbench also exercises:<br>• random `sum_in` while busy;<br>• starts while busy (5,223);<br>• shifts while busy (14,088);<br>• shift on the completion edge (1,011);<br>• back-to-back starts (2,629);<br>• aborts (210);<br>• bit-by-bit serial shift-outs (606).<br>Outputs are checked after both clock edges. About 2 s at RTL, 30 s at gate level. |
| `fv_proto_00/11` | k-induction, depth 28 (more than one 25-edge division). Black box, so it is **valid for any DUT, including gate netlists**. Assertions: `a_busy`, `a_done`, `a_rst`, `a_hold`, `a_shift`, `a_cnt`. |
| `fv_pdr_proto_00/11` | The same properties on abc pdr. |
| `fv_result_00/11` | `a_comp`: the result equals the reference at every completion. White-box lemmas `l_*` on the golden's `quotient`/`remainder`/`step`/… make it 1-inductive (depth 3, about 2 s). The lemmas are **asserted, not assumed**. A DUT without the golden's register names reports `unsupported` (non-gating), and its result correctness then follows by transitivity: `equiv_*` plus the golden's `fv_result_*`. |
| Covers | 14 at 00, 15 at 11, depth 30. Examples: busy and nonzero at power-up, 2047 and −2048, a negative tie, an ignored start, shift and done together, back-to-back starts, abort, invalid and L = 0 completions, and `c_unspec` (shows `spec_p` can be false). |
| Negative controls | Each must be refuted:<br>• `sanity_pu_00`: power-up state equals the reset state;<br>• `sanity_lat_11`: latency 23;<br>• `sanity_round_00/11`: truncation instead of rounding;<br>• `sanity_stab_00`: ignores A1;<br>• `sanity_seq_00/11`. |
| `eqy_rtl_00/11`, gate `eqy_rtl` | Strict EQY with registers matched by name and the golden's combinational wire names excluded. Uses **one merged partition**, because separate partitions treat `busy` as a free input. |
| `seq_eq_00/11` (A-1) | Miter of the golden and the DUT, with both reset structurally in cycle 0 (`rst_n = rst_n_in && !first`) and free inputs afterwards. `a_eq` checks that `busy`, `done` and `result` are equal on every cycle. Optional lemmas supplied by the candidate (`--lemmas`) are **asserted and proven together with `a_eq`**, and the lemma file's SHA-256 is recorded. abc pdr is not used: its counterexamples could not be replayed. |
| **`equiv_00/11`** (gating) | `eqy_rtl` **OR** `seq_eq`. Any `not-proven`, `inconclusive` or `timed-out` result counts as fail. |
| `lemma_lint` | Restricts lemma files to `[label:] assert property (expr);`. |
| `lint_00/11` | Structure, interface and Verilator checks. `lint_11` elaborates without parameters and requires the defaults 1/1. |

**Gate mode** runs `cells_prep`, `selftest`, `gen`, `lint`, `refcheck`, `edge`, `fv_proto`, `fv_pdr_proto`,
the sanity controls, `eqy_rtl`, `seq_eq` and `equiv`. It skips `fv_result` (no white-box names in a
netlist) and the covers (423 s, already shown on RTL). A netlist's arithmetic therefore rests on
`equiv` (a proof) and `edge` (sampled).

**Review status:**
- Contract `be7df42`: **APPROVE**.
  - All 33 must-kill mutants killed (23 RTL, 10 gate), 31 of them by a formal item.
  - 8 of 11 equivalent mutants pass.
  - The other 3 (e01, e05, m18) are conservative false kills by strict EQY.
- Amendment A-1 (`b2623b1`): **CHANGES REQUIRED.** Two soundness holes, H1 and H2, each let a buggy
  renamed candidate reach `all_ok = True`:
  - **H1:** an `` `ifdef FORMAL `` assume inside the candidate constrained the miter.
    **Fix F1:** `seq_eq.sby` rejects every formal cell other than an assertion.
  - **H2:** a lemma with a side effect (`seen >>= 1`) made `a_eq` vacuous. **Fix F2:**
    `lemma_prep.py` checks tokens against a whitelist.
  - F1 and F2 are **in the working tree, uncommitted**. Agent 2 validated them on a copy: the golden
    scores 25/25, the attacks are rejected, and none of the 81 in-scope must-kill runs is proven.
  - Until F1 and F2 are committed and the golden evidence regenerated, a candidate that passes
    `equiv` only through `seq_eq` must not be trusted.
- Recommended, non-blocking: add the F1 guard to `divider.sby` as well.

### 3.8 Contract summary

| Module | Kind | Gating evidence | Golden `all_ok` | Review | Legacy exhaustive items |
|---|---|---|---|---|---|
| ripple_add | comb | formal (complete per N), vectors, lint | true | APPROVE | yes (to drop) |
| max_reg | seq | SBY step/seq/pu × 2 engines, covers, controls, EQY (gate) | true | APPROVE | yes (to drop) |
| exp_lut | comb + seq | edge/spot, EQY, SBY r1 × 2 engines | true | APPROVE after B1 | no |
| divider | seq + arith | edge/spot, SBY proto/result, covers, controls, `equiv` = EQY ∨ seq_eq | true | APPROVE; A-1 pending F1/F2 | no |
| mac_unit, attention_controller, top | — | **no contract yet** | — | — | — |

---

## 4. X (4-state) behaviour

| Check | Semantics | Catches an X on the outputs? |
|---|---|---|
| SBY | 2-state; undriven nets become free values | Sometimes, as a counterexample. Not guaranteed. |
| EQY | An X constant is treated as a free value | Not reliably |
| Verilator | 2-state (`--x-initial unique`) | No |
| **Icarus** (`edge_*`, vectors) | 4-state, `!==` on every checked output | **Yes, at the simulated points only** |

The actual X check is therefore the Icarus part of the edge/spot items, every cycle after the first
reset. It is directed and sampled. Evidence that it works: the exp_lut smoke mutant `m_xdef` passes
Verilator and fails Icarus with 15,675 X mismatches.

**Gap against D9:** no contract runs a formal X-propagation check (`xprop`,
`sat -enable_undef` or an SBY X harness). Closing it would need a reviewed amendment per module.

---

## 5. Existing regression suite (provisional check, non-contract)

`pd_flow/scripts/regress.sh <logdir>` runs these suites in parallel:
- `python/test_attention_model.py` (pytest);
- `test/divider/run.py`, `test/controller/run.py` and `test/top/run.py`;
- `test/blocks`: cocotb tests for mac_unit, max_reg and exp_lut;
- the TT `test/` make flow.

Agent 3 uses it, together with EQY, as a provisional check before a contract is frozen. It is also
the system-level check for modules that have no contract yet.

---

## 6. Physical-design acceptance

A placement, tetris or flow-config experiment is accepted only if **all** of these hold:

| Check | Requirement | Source |
|---|---|---|
| Netlist equivalence | Synthesized netlist unchanged (bit-identical), or the changed module passes its frozen contract in gate mode | contracts, F1 |
| Area (objective, G3) | Std-cell area below the reference (h2 or x0) after repair and CTS. Measured in a dry run first, then a signoff harden. Attributed by cell class and per-master census. | D6, D10 |
| Setup | WNS >= 0 at every corner (100 ns clock) | D6 |
| Hold | Met at every corner. The current x0 margin is only +0.007 ns at ff −40 °C, so x0 vs x3 is decided at chip assembly. | D6, F2 |
| Slew / cap / fanout | No increase beyond the D2 baseline waiver band | D2 |
| Signoff | DRC, LVS and antenna all 0, after global and detailed routing with the placement fixed (routing is automatic, D4) | D4, D6 |
| **TT precheck** | `pd_flow/scripts/tt_precheck.sh <run_dir> <evidence_dir>` passes all 12 gf180mcuD checks of the real `tt/precheck/precheck.py`. These include the KLayout GF180MCU DRC (PDK e8daeda7 deck, `all,-density,-antenna`), the KLayout antenna deck, zero area, pin label, pin, boundary, power pin, layer, cell name and Verilog syntax checks. About 1 minute. A negative control (planted M1.2a violation) is shown to fail. In-flow DRC remains Magic only. | user request (AGENT_CONTEXT "TT precheck gate") |
| Routability | Shown by actual routing. A density that doesn't route is not a result. | D8 |
| Packing | Reported. Stop when it converges; ~90% is a bound. | D8c |
| Tetris method | PLAN.md documents method steps 1–12 and gates G0, G1 (row/site/pin legality), G2 (DRC-clean fixed-placement route), G2.5 (LVS of streamed-out layout), G3 (area) and G4 (abutment) | D10 |
| SPICE | Post-layout characterization with ngspice where a custom block is signed off (done for the ripple_add block) | D1 |
| Review artifact | `review_artifacts/<experiment>.html`: placement from DEF, metrics against the baseline, verification status, decision, evidence paths; also published privately | user request |

Not used as a gate: a per-module chip harden (D7). Power and energy are diagnostics only (D10).

---

## 7. Known gaps and open items

0. **TT precheck coverage:** the precheck now runs locally on x0 and `xpk20_s1` (both 12/12 pass). Earlier signoff runs (baseline, h2, the max_reg and ripple_add blocks) were not rerun with it. The final assembled chip must pass it before submission. Local KLayout is 0.30.7, while TT pins 0.30.4; the deck and the PDK version match.

1. **Divider A-1 fixes F1/F2 are uncommitted.** They need to be committed, the golden evidence
   regenerated, and the F1 guard added to `divider.sby` (recommended).
2. **Formal X-propagation is missing** in every contract (§4).
3. **Legacy exhaustive and long-random items** remain in the frozen ripple_add and max_reg
   contracts. They are due to be dropped by amendment under D9.
4. **Divider A1–A4** are assumptions of the module contract and are not yet discharged. The
   controller contract must prove them.
5. **EQY and `seq_eq` are strict.** A 00 candidate that exploits the A1–A4 don't-cares fails both
   and would need a reviewed domain-restricted proof.
6. **Clock gating** is rejected by every contract (single-clock guards). It needs the max_reg §7
   extension: a gated-clock model plus equivalence to the ungated golden.
7. **Covers run on RTL only**, not on gate netlists.
8. **No contract yet** for mac_unit, attention_controller or top.
9. **Library trust:** combinational cells use the PDK Verilog model everywhere. Flops are checked
   against two PDK views (the UDP and the liberty model).
